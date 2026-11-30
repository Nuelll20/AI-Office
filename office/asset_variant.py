"""Uji konsistensi varian tokoh memakai IPAdapter Plus SDXL di ComfyUI."""
import argparse
import html
import json
import re
from pathlib import Path

from PIL import Image

from . import db
from .asset_cutout import latest_proof, run_graph, upload_png
from .asset_prompts import prepare_asset
from .asset_proof import (
    digest,
    image_details,
    sample_negative,
    sample_prompt,
    write_json,
)
from .comfyui import ComfyUI
from .config import env
from .story_worker import worker_lock


def _combo_options(nodes, node_name, field_name):
    spec = (
        nodes.get(node_name, {})
        .get("input", {})
        .get("required", {})
        .get(field_name, [])
    )
    if spec and isinstance(spec[0], list):
        return spec[0]
    if len(spec) > 1 and spec[0] == "COMBO":
        return spec[1].get("options", [])
    return []


def choose_ipadapter_models(nodes):
    required = {
        "CheckpointLoaderSimple": {"ckpt_name"},
        "LoadImage": {"image"},
        "IPAdapterModelLoader": {"ipadapter_file"},
        "CLIPVisionLoader": {"clip_name"},
        "IPAdapterAdvanced": {
            "model",
            "ipadapter",
            "image",
            "weight",
            "weight_type",
            "combine_embeds",
            "start_at",
            "end_at",
            "embeds_scaling",
            "clip_vision",
        },
        "CLIPTextEncode": {"clip", "text"},
        "EmptyLatentImage": {"width", "height", "batch_size"},
        "KSampler": {
            "model",
            "positive",
            "negative",
            "latent_image",
            "seed",
            "steps",
            "cfg",
            "sampler_name",
            "scheduler",
            "denoise",
        },
        "VAEDecode": {"samples", "vae"},
        "SaveImage": {"images", "filename_prefix"},
    }
    for name, fields in required.items():
        inputs = nodes.get(name, {}).get("input", {})
        available = set(inputs.get("required", {})) | set(inputs.get("optional", {}))
        if name not in nodes or not fields <= available:
            raise ValueError(f"Node/input ComfyUI belum sesuai: {name}")

    ip_models = _combo_options(nodes, "IPAdapterModelLoader", "ipadapter_file")
    clip_models = _combo_options(nodes, "CLIPVisionLoader", "clip_name")
    if not ip_models:
        raise ValueError("Model IPAdapter belum tersedia di ComfyUI.")
    if not clip_models:
        raise ValueError("Model CLIP Vision belum tersedia di ComfyUI.")

    selected_ip = env("COMFYUI_IPADAPTER_MODEL")
    if selected_ip:
        if selected_ip not in ip_models:
            raise ValueError("COMFYUI_IPADAPTER_MODEL tidak ditemukan di ComfyUI.")
    else:
        selected_ip = next(
            (m for m in ip_models if "plus" in m.lower() and "sdxl" in m.lower()),
            next((m for m in ip_models if "sdxl" in m.lower()), ip_models[0]),
        )

    selected_clip = env("COMFYUI_CLIP_VISION_MODEL")
    if selected_clip:
        if selected_clip not in clip_models:
            raise ValueError("COMFYUI_CLIP_VISION_MODEL tidak ditemukan di ComfyUI.")
    else:
        selected_clip = next(
            (m for m in clip_models if "vit-h" in m.lower()),
            clip_models[0],
        )

    return selected_ip, selected_clip, ip_models, clip_models


def latest_single_manifest(proof_folder, proof, video_id):
    candidates = []
    for path in proof_folder.glob("cutouts-*/single-v1/manifest.json"):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (
            value.get("purpose") == "single_sprite_proof"
            and value.get("source_proof_id") == proof["proof_id"]
            and value.get("video_id") == video_id
        ):
            candidates.append((path.stat().st_mtime_ns, path.parent, value))
    if not candidates:
        raise ValueError("Jalankan office.asset_single untuk uji aset terbaru dahulu.")
    _, folder, manifest = max(candidates, key=lambda item: item[0])
    return folder, manifest


def board_assets(board):
    source = board.get("assets")
    if isinstance(source, dict):
        return [dict(value, id=key) for key, value in source.items()]
    if isinstance(source, list):
        return source
    raise ValueError("Storyboard tidak memiliki daftar assets yang valid.")


def select_variant(board, single_manifest, requested_asset_id=None):
    available_refs = {
        item["asset_id"]: item
        for item in single_manifest.get("assets", [])
        if item.get("kind") == "character"
    }
    if not available_refs:
        raise ValueError("Tidak ada sprite tokoh tunggal pada single-v1.")

    variants = [
        asset
        for asset in board_assets(board)
        if asset.get("kind") == "character"
        and asset.get("reference_asset_id") in available_refs
    ]
    if not variants:
        raise ValueError(
            "Tidak ditemukan varian tokoh yang merujuk pada sprite tunggal yang tersedia."
        )

    if requested_asset_id:
        selected = next((a for a in variants if a["id"] == requested_asset_id), None)
        if selected is None:
            ids = ", ".join(a["id"] for a in variants)
            raise ValueError(f"Varian {requested_asset_id} tidak ditemukan. Pilihan: {ids}")
    else:
        selected = variants[0]

    return selected, available_refs[selected["reference_asset_id"]]


def prepare_reference_rgb(source_png, output_png, crop_mode="head"):
    """Tempelkan sprite RGBA ke kanvas persegi putih RGB agar aman untuk CLIP Vision.

    crop_mode='head' mengambil ~42% bagian atas (wajah/kepala/gaya) supaya
    IPAdapter tidak ikut menyalin pakaian lama ke varian pakaian baru.
    crop_mode='full' memakai seluruh tubuh (cocok untuk tokoh non-pakaian/hewan).
    """
    with Image.open(source_png) as original:
        sprite = original.convert("RGBA")
    if crop_mode == "head":
        bbox = sprite.getchannel("A").getbbox()
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            head_bottom = y0 + max(32, int((y1 - y0) * 0.42))
            sprite = sprite.crop((x0, y0, x1, min(y1, head_bottom)))
            trimmed = sprite.getchannel("A").getbbox()
            if trimmed is not None:
                sprite = sprite.crop(trimmed)
    side = max(sprite.width, sprite.height)
    margin = max(24, int(side * 0.12))
    canvas_size = side + margin * 2
    canvas = Image.new("RGB", (canvas_size, canvas_size), (255, 255, 255))
    offset = (
        (canvas_size - sprite.width) // 2,
        (canvas_size - sprite.height) // 2,
    )
    canvas.paste(sprite, offset, sprite.getchannel("A"))
    temporary = output_png.with_suffix(".tmp")
    canvas.save(temporary, format="PNG")
    temporary.replace(output_png)
    return output_png


def variant_graph(
    checkpoint,
    ipadapter_model,
    clip_vision_model,
    reference_image,
    prompt,
    negative_prompt,
    seed,
    weight,
    start_at=0.15,
    end_at=0.85,
    weight_type="linear",
    width=576,
    height=1024,
    steps=28,
    cfg=6.5,
):
    def node(kind, **inputs):
        return {"class_type": kind, "inputs": inputs}

    return {
        "1": node("CheckpointLoaderSimple", ckpt_name=checkpoint),
        "2": node("CLIPTextEncode", clip=["1", 1], text=prompt),
        "3": node("CLIPTextEncode", clip=["1", 1], text=negative_prompt),
        "4": node("EmptyLatentImage", width=int(width), height=int(height), batch_size=1),
        "8": node("LoadImage", image=reference_image),
        "9": node("IPAdapterModelLoader", ipadapter_file=ipadapter_model),
        "10": node("CLIPVisionLoader", clip_name=clip_vision_model),
        "11": node(
            "IPAdapterAdvanced",
            model=["1", 0],
            ipadapter=["9", 0],
            clip_vision=["10", 0],
            image=["8", 0],
            weight=weight,
            weight_type=weight_type,
            combine_embeds="concat",
            start_at=start_at,
            end_at=end_at,
            embeds_scaling="K+V",
        ),
        "5": node(
            "KSampler",
            model=["11", 0],
            positive=["2", 0],
            negative=["3", 0],
            latent_image=["4", 0],
            seed=seed,
            steps=int(steps),
            cfg=float(cfg),
            sampler_name="dpmpp_2m",
            scheduler="karras",
            denoise=1.0,
        ),
        "6": node("VAEDecode", samples=["5", 0], vae=["1", 2]),
        "7": node("SaveImage", images=["6", 0], filename_prefix="AI-Office/variant"),
    }


def dual_character_variant_graph(
    checkpoint,
    ipadapter_model,
    clip_vision_model,
    left_reference_image,
    right_reference_image,
    left_mask_image,
    right_mask_image,
    prompt,
    negative_prompt,
    seed,
    weight=0.46,
    start_at=0.0,
    end_at=0.75,
    weight_type="ease in-out",
    width=768,
    height=1344,
    steps=28,
    cfg=6.5,
):
    """Workflow SDXL + 2x IPAdapter regional (kiri & kanan) agar wajah kedua tokoh tetap konsisten."""
    def node(kind, **inputs):
        return {"class_type": kind, "inputs": inputs}

    return {
        "1": node("CheckpointLoaderSimple", ckpt_name=checkpoint),
        "2": node("CLIPTextEncode", clip=["1", 1], text=prompt),
        "3": node("CLIPTextEncode", clip=["1", 1], text=negative_prompt),
        "4": node("EmptyLatentImage", width=int(width), height=int(height), batch_size=1),
        "8": node("LoadImage", image=left_reference_image),
        "12": node("LoadImage", image=right_reference_image),
        "13": node("LoadImage", image=left_mask_image),
        "14": node("LoadImage", image=right_mask_image),
        "15": node("ImageToMask", image=["13", 0], channel="red"),
        "16": node("ImageToMask", image=["14", 0], channel="red"),
        "9": node("IPAdapterModelLoader", ipadapter_file=ipadapter_model),
        "10": node("CLIPVisionLoader", clip_name=clip_vision_model),
        "11": node(
            "IPAdapterAdvanced",
            model=["1", 0],
            ipadapter=["9", 0],
            clip_vision=["10", 0],
            image=["8", 0],
            attn_mask=["15", 0],
            weight=float(weight),
            weight_type=weight_type,
            combine_embeds="concat",
            start_at=float(start_at),
            end_at=float(end_at),
            embeds_scaling="K+V",
        ),
        "17": node(
            "IPAdapterAdvanced",
            model=["11", 0],
            ipadapter=["9", 0],
            clip_vision=["10", 0],
            image=["12", 0],
            attn_mask=["16", 0],
            weight=float(weight),
            weight_type=weight_type,
            combine_embeds="concat",
            start_at=float(start_at),
            end_at=float(end_at),
            embeds_scaling="K+V",
        ),
        "5": node(
            "KSampler",
            model=["17", 0],
            positive=["2", 0],
            negative=["3", 0],
            latent_image=["4", 0],
            seed=seed,
            steps=int(steps),
            cfg=float(cfg),
            sampler_name="dpmpp_2m",
            scheduler="karras",
            denoise=1.0,
        ),
        "6": node("VAEDecode", samples=["5", 0], vae=["1", 2]),
        "7": node("SaveImage", images=["6", 0], filename_prefix="AI-Office/variant_dual"),
    }


def write_preview(folder, board, ref_record, variant_record, weight, ref_crop, end_at):
    title = html.escape(str(board.get("title", "Uji varian tokoh")))
    document = (
        '<!doctype html><html lang="id"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Uji varian tokoh (IPAdapter)</title><style>'
        'body{font:16px system-ui;background:#f7eddc;color:#40332d;margin:24px}'
        'main{display:flex;flex-wrap:wrap;gap:24px}'
        'article{background:white;padding:16px;border-radius:12px;width:320px}'
        'h2{font-size:18px;margin-top:0}p{font-size:14px;overflow-wrap:anywhere}'
        'img{width:100%;height:auto;border:1px solid #e6dccb;border-radius:8px}'
        '</style><h1>' + title + ' — Uji Varian IPAdapter</h1>'
        f'<p>Mode referensi: <strong>{html.escape(ref_crop)}</strong> | '
        f'Weight: <strong>{weight}</strong> | end_at: <strong>{end_at}</strong>. '
        'Periksa apakah wajah/identitas tetap sama sementara pakaian berubah sesuai state.</p>'
        '<main>'
        '<article><h2>Referensi (RGB putih)</h2>'
        '<p>' + html.escape(ref_record["asset_id"]) + '</p>'
        '<img src="' + html.escape(ref_record["file"], quote=True) + '" alt="Referensi"></article>'
        '<article><h2>Hasil Varian</h2>'
        '<p>' + html.escape(variant_record["asset_id"]) + '</p>'
        '<img src="' + html.escape(variant_record["file"], quote=True) + '" alt="Varian"></article>'
        '</main></html>'
    )
    path = folder / "index.html"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(document, encoding="utf-8")
    temporary.replace(path)
    return path


def generate_variant(
    video_id,
    asset_id=None,
    seed=43,
    weight=0.55,
    ref_crop="head",
    start_at=0.15,
    end_at=0.85,
    weight_type="linear",
):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError("ID pekerjaan tidak valid.")
    if not 0 <= seed < 2**64:
        raise ValueError("Seed harus antara 0 dan 2**64 - 1.")
    if not 0.0 < weight <= 1.5:
        raise ValueError("Weight IPAdapter harus di antara 0.0 dan 1.5.")
    if ref_crop not in ("head", "full"):
        raise ValueError("ref_crop harus 'head' atau 'full'.")
    if not 0.0 <= start_at < end_at <= 1.0:
        raise ValueError("start_at dan end_at harus memenuhi 0.0 <= start_at < end_at <= 1.0.")

    video = db.get_video(video_id)
    if not video:
        raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
    board = video.get("scenes")
    if not isinstance(board, dict) or board.get("schema_version") != 3:
        raise ValueError("Pekerjaan belum memiliki storyboard Bayu versi 3.")
    if video.get("status") != "storyboard_ready":
        raise ValueError("Uji ini membutuhkan status storyboard_ready.")

    proof_folder, proof = latest_proof(video_id, video)
    single_folder, single_manifest = latest_single_manifest(proof_folder, proof, video_id)
    variant_raw, ref_item = select_variant(board, single_manifest, asset_id)

    ref_sprite = (single_folder / ref_item["file"]).resolve()
    if ref_sprite.parent != single_folder.resolve():
        raise ValueError("Path sprite referensi keluar dari folder single-v1.")
    if image_details(ref_sprite) != ref_item["image"]:
        raise ValueError(f"Sprite referensi berubah: {ref_sprite}")

    client = ComfyUI()
    checkpoint = env("COMFYUI_CHECKPOINT")
    if not checkpoint or checkpoint not in client.checkpoints():
        raise ValueError("Checkpoint tidak tersedia. Jalankan python -m office.comfyui check.")
    nodes = client.call("/object_info")
    ipadapter_model, clip_vision_model, _, _ = choose_ipadapter_models(nodes)

    print(f"Menyiapkan spesifikasi varian: {variant_raw['id']}", flush=True)
    prepared = prepare_asset(video_id, video, variant_raw)
    prompt = sample_prompt(prepared)
    negative = (
        sample_negative(prepared)
        + ", crossed eyes, misaligned eyes, asymmetrical eyes, lazy eye, "
        "half-body, portrait crop, cut off legs"
    )
    asset_seed = int(digest([video_id, prepared["id"], seed])[:16], 16)

    run_id = digest({
        "ref_sha256": ref_item["image"]["sha256"],
        "ref_crop": ref_crop,
        "asset_id": prepared["id"],
        "prompt": prompt,
        "negative": negative,
        "seed": asset_seed,
        "weight": weight,
        "start_at": start_at,
        "end_at": end_at,
        "weight_type": weight_type,
        "checkpoint": checkpoint,
        "ipadapter": ipadapter_model,
        "clip_vision": clip_vision_model,
    })[:16]
    folder = single_folder / f"variant-{run_id}"
    folder.mkdir(parents=True, exist_ok=True)

    ref_rgb = folder / f"reference-{ref_crop}-rgb.png"
    prepare_reference_rgb(ref_sprite, ref_rgb, crop_mode=ref_crop)
    uploaded_ref = upload_png(client, ref_rgb)

    graph = variant_graph(
        checkpoint=checkpoint,
        ipadapter_model=ipadapter_model,
        clip_vision_model=clip_vision_model,
        reference_image=uploaded_ref,
        prompt=prompt,
        negative_prompt=negative,
        seed=asset_seed,
        weight=weight,
        start_at=start_at,
        end_at=end_at,
        weight_type=weight_type,
    )
    output = folder / ("variant-" + digest(prepared["id"])[:16] + ".png")
    print(
        f"Merender varian {prepared['id']} "
        f"(crop={ref_crop}, weight={weight}, start={start_at}, end={end_at})...",
        flush=True,
    )
    run_graph(client, graph, output)

    ref_record = {
        "asset_id": ref_item["asset_id"],
        "file": ref_rgb.name,
        "crop_mode": ref_crop,
        "source_sprite_sha256": ref_item["image"]["sha256"],
        "image": image_details(ref_rgb),
    }
    variant_record = {
        "asset_id": prepared["id"],
        "name": prepared.get("name", prepared["id"]),
        "state_id": prepared.get("state_id"),
        "reference_asset_id": prepared.get("reference_asset_id"),
        "file": output.name,
        "prompt": prompt,
        "negative_prompt": negative,
        "seed": asset_seed,
        "weight": weight,
        "start_at": start_at,
        "end_at": end_at,
        "weight_type": weight_type,
        "image": image_details(output),
    }
    write_json(folder / "manifest.json", {
        "purpose": "variant_proof",
        "video_id": video_id,
        "source_proof_id": proof["proof_id"],
        "checkpoint": checkpoint,
        "ipadapter_model": ipadapter_model,
        "clip_vision_model": clip_vision_model,
        "reference": ref_record,
        "variant": variant_record,
    })
    return write_preview(folder, board, ref_record, variant_record, weight, ref_crop, end_at)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", help="ID pekerjaan (misal 2026-w47-03)")
    parser.add_argument("--asset", help="ID aset varian spesifik (opsional)")
    parser.add_argument("--seed", type=int, default=43)
    parser.add_argument("--weight", type=float, default=0.55)
    parser.add_argument("--ref-crop", choices=("head", "full"), default="head")
    parser.add_argument("--start-at", type=float, default=0.15)
    parser.add_argument("--end-at", type=float, default=0.85)
    parser.add_argument("--weight-type", default="linear")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.id and not args.check:
        parser.error("Gunakan --id ID atau --check.")
    try:
        if args.check:
            nodes = ComfyUI().call("/object_info")
            ip_sel, clip_sel, ip_all, clip_all = choose_ipadapter_models(nodes)
            print(json.dumps({
                "selected_ipadapter": ip_sel,
                "selected_clip_vision": clip_sel,
                "available_ipadapter": ip_all,
                "available_clip_vision": clip_all,
            }, indent=2))
        else:
            with worker_lock("asset-variant.lock", "Bayu varian IPAdapter"):
                result = generate_variant(
                    args.id,
                    asset_id=args.asset,
                    seed=args.seed,
                    weight=args.weight,
                    ref_crop=args.ref_crop,
                    start_at=args.start_at,
                    end_at=args.end_at,
                    weight_type=args.weight_type,
                )
            print(f"PRATINJAU VARIAN: {result}")
    except (RuntimeError, ValueError, KeyError, OSError, TypeError) as exc:
        parser.exit(1, f"GAGAL: {exc}\n")

if __name__ == "__main__":
    main()