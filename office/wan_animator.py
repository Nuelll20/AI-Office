"""Animator video AI nyata berbasis ComfyUI Wan 2.2 TI2V 5B (Image-to-Video).

Menghidupkan setiap keyframe PNG dari `storybook_keyframes.py` menjadi klip MP4 bergerak nyata
(tokoh berkedip, berbicara, menggambar, berjalan, pencahayaan & kamera sinematik hidup)
sehingga hasil akhir terasa seperti film animasi 3D — bukan slide PPT statis.

Universal untuk cerita apa pun dari Telegram (manusia, anak/keluarga, hewan/ikan, fantasi).
"""
import argparse
import json
import re
import time
import uuid
from pathlib import Path
from urllib import parse

from . import db, events
from .asset_cutout import upload_png
from .asset_proof import digest, image_details, write_json
from .comfyui import ComfyUI
from .config import OUTPUT_DIR, env
from .story_worker import worker_lock

WAN_WIDTH = 512
WAN_HEIGHT = 896
WAN_LENGTH = 73  # 1 + 4*18 = 73 frame @ 24fps (~3.04 dtk gerak mulus, aman di RTX 4060 8GB)
WAN_FPS = 24.0
WAN_STEPS = 20
WAN_CFG = 5.0
WAN_SHIFT = 8.0

WAN_NEGATIVE = (
    "static image, frozen frame, slideshow, blurry, distorted hands, extra fingers, extra arms, "
    "fused limbs, warped face, morphing face, face changing, flickering, jitter, text, subtitles, "
    "watermark, logo, low quality, sudden scene cut, camera glitch"
)


def _combo_options(nodes, class_type, input_name):
    info = nodes.get(class_type)
    if not isinstance(info, dict):
        return []
    for bucket in ("required", "optional"):
        spec = info.get("input", {}).get(bucket, {}).get(input_name)
        if isinstance(spec, list) and spec:
            first = spec[0]
            if isinstance(first, list):
                return [str(v) for v in first]
            if isinstance(first, dict) and isinstance(first.get("options"), list):
                return [str(v) for v in first["options"]]
    return []


def choose_wan22_models(nodes):
    """Deteksi otomatis model Wan 2.2 TI2V 5B + UMT5 + Wan2.2 VAE yang terpasang di ComfyUI."""
    required_nodes = (
        "UNETLoader",
        "CLIPLoader",
        "VAELoader",
        "ModelSamplingSD3",
        "Wan22ImageToVideoLatent",
        "CreateVideo",
        "SaveVideo",
    )
    missing = [n for n in required_nodes if n not in nodes]
    if missing:
        raise ValueError(f"Node ComfyUI Wan 2.2 belum lengkap: {', '.join(missing)}")

    unets = _combo_options(nodes, "UNETLoader", "unet_name")
    clips = _combo_options(nodes, "CLIPLoader", "clip_name")
    vaes = _combo_options(nodes, "VAELoader", "vae_name")

    selected_unet = env("COMFYUI_WAN_UNET") or next(
        (m for m in unets if "wan2.2" in m.lower() and "ti2v" in m.lower()),
        next((m for m in unets if "wan" in m.lower() and "5b" in m.lower()), None),
    )
    if not selected_unet or selected_unet not in unets:
        raise ValueError("Model UNET Wan 2.2 TI2V 5B (wan2.2_ti2v_5B_fp16.safetensors) tidak ditemukan.")

    selected_clip = env("COMFYUI_WAN_CLIP") or next(
        (m for m in clips if "umt5" in m.lower()),
        None,
    )
    if not selected_clip or selected_clip not in clips:
        raise ValueError("Text encoder UMT5 (umt5_xxl_fp8_e4m3fn_scaled.safetensors) tidak ditemukan.")

    selected_vae = env("COMFYUI_WAN_VAE") or next(
        (m for m in vaes if "wan2.2" in m.lower() or "wan_2.2" in m.lower()),
        next((m for m in vaes if "wan" in m.lower()), None),
    )
    if not selected_vae or selected_vae not in vaes:
        raise ValueError("VAE Wan 2.2 (wan2.2_vae.safetensors) tidak ditemukan.")

    return {
        "unet": selected_unet,
        "clip": selected_clip,
        "vae": selected_vae,
    }


def wan22_ti2v_graph(
    *,
    unet_name,
    clip_name,
    vae_name,
    start_image,
    prompt,
    negative_prompt=WAN_NEGATIVE,
    seed=43,
    width=WAN_WIDTH,
    height=WAN_HEIGHT,
    length=WAN_LENGTH,
    fps=WAN_FPS,
    steps=WAN_STEPS,
    cfg=WAN_CFG,
    shift=WAN_SHIFT,
    filename_prefix="AI-Office/wan22",
):
    """Susun graph API ComfyUI untuk animasi Wan 2.2 TI2V 5B dari start_image keyframe."""
    def node(kind, **inputs):
        return {"class_type": kind, "inputs": inputs}

    # Pastikan width/height kelipatan 32 dan length berpola 4*k + 1
    w = max(256, (int(width) // 32) * 32)
    h = max(256, (int(height) // 32) * 32)
    ln = max(17, ((int(length) - 1) // 4) * 4 + 1)

    return {
        "1": node("UNETLoader", unet_name=unet_name, weight_dtype="default"),
        "2": node("CLIPLoader", clip_name=clip_name, type="wan", device="default"),
        "3": node("VAELoader", vae_name=vae_name),
        "4": node("ModelSamplingSD3", model=["1", 0], shift=float(shift)),
        "5": node("LoadImage", image=start_image),
        "6": node("CLIPTextEncode", clip=["2", 0], text=prompt),
        "7": node("CLIPTextEncode", clip=["2", 0], text=negative_prompt),
        "8": node(
            "Wan22ImageToVideoLatent",
            vae=["3", 0],
            width=w,
            height=h,
            length=ln,
            batch_size=1,
            start_image=["5", 0],
        ),
        "9": node(
            "KSampler",
            model=["4", 0],
            positive=["6", 0],
            negative=["7", 0],
            latent_image=["8", 0],
            seed=int(seed),
            steps=int(steps),
            cfg=float(cfg),
            sampler_name="uni_pc",
            scheduler="simple",
            denoise=1.0,
        ),
        "10": node("VAEDecode", samples=["9", 0], vae=["3", 0]),
        "11": node("CreateVideo", images=["10", 0], fps=float(fps)),
        "12": node(
            "SaveVideo",
            video=["11", 0],
            filename_prefix=filename_prefix,
            format="mp4",
        ),
    }


def _extract_video_artifact(job_outputs, save_node="12"):
    node_out = job_outputs.get(save_node) or {}
    for key in ("videos", "images", "gifs"):
        items = node_out.get(key)
        if isinstance(items, list) and items:
            return items[0]
    for node_val in job_outputs.values():
        if not isinstance(node_val, dict):
            continue
        for key in ("videos", "images", "gifs"):
            items = node_val.get(key)
            if isinstance(items, list) and items:
                return items[0]
    return None


def run_video_graph(client, graph, output_mp4, save_node="12", timeout=None):
    """Kirim graph Wan 2.2 ke ComfyUI, tunggu selesai, unduh MP4 secara atomik."""
    output_mp4 = Path(output_mp4).resolve()
    if output_mp4.suffix.lower() != ".mp4":
        raise ValueError("Output animasi harus menggunakan ekstensi .mp4.")
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    wait_sec = float(timeout or env("COMFYUI_WAN_TIMEOUT", "1800"))
    result = client.call(
        "/prompt",
        {"prompt": graph, "client_id": str(uuid.uuid4())},
        timeout=60,
    )
    if result.get("error") or result.get("node_errors"):
        raise RuntimeError(f"Workflow Wan 2.2 ditolak: {result}")
    prompt_id = result.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"Respons ComfyUI tanpa prompt_id: {result}")

    write_json(
        output_mp4.with_suffix(".wan.job.json"),
        {"prompt_id": prompt_id, "server": client.url, "workflow": graph},
    )

    deadline = time.monotonic() + wait_sec
    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        history = client.call(
            "/history/" + parse.quote(prompt_id, safe=""),
            timeout=max(0.5, min(30, remaining)),
        )
        job = history.get(prompt_id, {})
        status = job.get("status", {})
        if status.get("status_str") == "error":
            raise RuntimeError(f"Render Wan 2.2 gagal: {status.get('messages', [])}")
        if status.get("completed"):
            item = _extract_video_artifact(job.get("outputs", {}), save_node=save_node)
            if not item:
                raise RuntimeError("Job Wan 2.2 selesai, tetapi tidak ada berkas video pada output.")
            query = parse.urlencode({
                "filename": item["filename"],
                "subfolder": item.get("subfolder", ""),
                "type": item.get("type", "output"),
            })
            data = client.call("/view?" + query, raw=True, timeout=120)
            if len(data) < 1024 or (b"ftyp" not in data[:64]):
                raise RuntimeError("Hasil unduhan Wan 2.2 bukan berkas MP4 yang valid.")
            tmp = output_mp4.with_suffix(".mp4.part")
            tmp.write_bytes(data)
            tmp.replace(output_mp4)
            return output_mp4
        time.sleep(min(3.0, max(0.2, deadline - time.monotonic())))

    raise TimeoutError(f"Batas tunggu Wan 2.2 habis untuk prompt_id {prompt_id}.")


def compose_motion_prompt(scene, shot):
    """Susun prompt gerakan bahasa Inggris halus & natural untuk Wan 2.2 TI2V (universal)."""
    action_low = str(scene.get("action") or "").lower()
    spoken_low = str(shot.get("spoken_text") or "").lower()
    combined = f"{action_low} {spoken_low}"
    shot_kind = shot.get("shot_kind", "single")
    cam = shot.get("camera_preset", "slow_push_in")

    cam_desc = {
        "slow_push_in": "smooth gentle cinematic camera push-in",
        "slow_pull_out": "smooth gentle cinematic camera pull-out",
        "pan_right": "smooth cinematic tracking camera moving along with the subject",
        "pan_left": "smooth gentle camera pan",
        "gentle_drift": "subtle handheld cinematic camera breathing",
    }.get(cam, "smooth subtle cinematic camera motion")

    if any(k in combined for k in ("tertidur", "tidur lelap", "kepala bersandar")):
        motion = (
            "the character sleeps peacefully with gentle steady breathing, warm oil lamp flame softly flickering, "
            "subtle dust motes drifting in the cozy lamplight"
        )
    elif any(k in combined for k in ("berenang", "terumbu", "karang", "ikan", "laut")):
        motion = (
            "the animated sea character swims gracefully forward with flowing fin movement, "
            "gentle shimmering water caustics and tiny bubbles rising smoothly"
        )
    elif any(k in combined for k in ("menggambar", "gedung tinggi", "sketsa")):
        if shot_kind == "closeup":
            motion = (
                "the character looks up from the paper sketchbook with bright hopeful determined eyes, "
                "natural eye blinking, subtle hopeful smile and gentle breathing, warm sunlight drifting softly"
            )
        else:
            motion = (
                "the character gently moves a pencil sketching tall buildings on the open paper sketchbook, "
                "natural eye blinking, subtle head tilt and breathing, warm sunbeams softly moving across the room"
            )
    elif any(k in combined for k in ("menulis", "menorehkan", "ujian", "soal")):
        motion = (
            "the character writes steadily on paper with a pencil, focused natural eye blinks and subtle shoulder movement, "
            "soft ambient classroom lighting"
        )
    elif any(k in combined for k in ("berjalan", "menyusuri", "melangkah")):
        if any(k in spoken_low for k in ("ejekan", "mengejek")) and shot.get("shot_index") == 1:
            motion = (
                "the boy walks steadily forward down the sunny village lane carrying his blue backpack, "
                "children in the background whisper and glance while he keeps walking confidently without stopping, "
                "soft breeze moving hair and clothes"
            )
        else:
            motion = (
                "the character walks purposefully forward with natural steady stride, backpack gently swaying, "
                "hair and clothes lightly moving in the warm breeze"
            )
    elif any(k in combined for k in ("memeluk", "peluk", "menangis haru")):
        motion = (
            "both characters share a warm heartfelt emotional moment with gentle swaying, soft happy smiles, "
            "natural blinking and subtle tears of joy shimmering in warm golden light"
        )
    elif shot_kind == "ots_two_shot":
        motion = (
            "the speaking character smiles warmly and talks expressively to the person facing them, "
            "natural lip movement, gentle reassuring head nod, eye blinks, subtle movement of the foreground shoulder, "
            "warm cinematic lighting"
        )
    elif shot_kind == "two_shot":
        motion = (
            "both characters interact naturally in warm conversation, the speaker talks gently with expressive eyes "
            "and subtle head nod while the listener looks on attentively and blinks naturally, soft warm light"
        )
    else:
        motion = (
            "the character speaks and reacts naturally with expressive eyes, gentle eye blinks, "
            "subtle natural head movement and breathing, soft cinematic atmosphere"
        )

    return (
        f"Pixar Disney 3D animated movie clip, preserve exact character faces, clothes, and setting from start frame, "
        f"{motion}, {cam_desc}, fluid natural 3D animation, stable anatomy"
    )


def animate_storybook_shots(
    video_id,
    *,
    scenes_limit=None,
    seed=43,
    width=WAN_WIDTH,
    height=WAN_HEIGHT,
    length=WAN_LENGTH,
    fps=WAN_FPS,
    steps=WAN_STEPS,
    cfg=WAN_CFG,
    emit_events=True,
):
    """Animasikan setiap keyframe pada manifest.json menjadi klip MP4 bergerak nyata via Wan 2.2."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError("ID pekerjaan tidak valid.")
    video = db.get_video(video_id)
    if not video:
        raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
    board = video.get("scenes")
    if not isinstance(board, dict) or board.get("schema_version") != 3:
        raise ValueError("Pekerjaan belum memiliki storyboard Bayu versi 3.")

    folder = OUTPUT_DIR / video_id / "keyframes"
    manifest_path = folder / "manifest.json"
    if not manifest_path.exists():
        raise ValueError(
            f"Manifest keyframe belum ada: {manifest_path}. "
            f"Jalankan dulu: python -m office.storybook_keyframes --id {video_id}"
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    scene_by_id = {int(s["id"]): s for s in (board.get("scenes") or [])}

    client = ComfyUI()
    nodes = client.call("/object_info")
    wan_cfg = choose_wan22_models(nodes)
    print(
        f"Wan 2.2 TI2V aktif: {wan_cfg['unet']} + {wan_cfg['clip']} + {wan_cfg['vae']} "
        f"({width}x{height}, {length} frame @ {fps:.0f}fps)",
        flush=True,
    )

    target_scenes = manifest.get("scenes") or []
    if scenes_limit:
        target_scenes = target_scenes[: int(scenes_limit)]

    total_shots = sum(len(sc.get("shots") or []) for sc in target_scenes)
    if emit_events:
        events.emit(
            "bayu",
            "say",
            f"Menghidupkan {total_shots} shot keyframe menjadi animasi bergerak nyata (Wan 2.2 TI2V) untuk {video_id}...",
            video_id=video_id,
        )

    done = 0
    animated_count = 0
    for sc_entry in target_scenes:
        sc_id = int(sc_entry["scene_id"])
        scene_obj = scene_by_id.get(sc_id, {})
        for sh in sc_entry.get("shots") or []:
            done += 1
            shot_id = sh["shot_id"]
            src_png = folder / sh["file"]
            if not src_png.exists():
                continue

            motion_prompt = sh.get("motion_prompt") or compose_motion_prompt(scene_obj, sh)
            img_sha = image_details(src_png)["sha256"]
            shot_seed = int(digest([video_id, "wan22_v1", shot_id, seed])[:16], 16)
            cache_sig = digest({
                "v": 1,
                "img_sha": img_sha,
                "motion_prompt": motion_prompt,
                "unet": wan_cfg["unet"],
                "w": width,
                "h": height,
                "length": length,
                "steps": steps,
                "cfg": cfg,
                "seed": shot_seed,
            })[:12]
            out_mp4 = folder / f"{shot_id}-{cache_sig}.mp4"

            if out_mp4.exists() and out_mp4.stat().st_size > 10_000:
                print(f"[{done}/{total_shots}] Pakai animasi Wan 2.2 tersimpan: {out_mp4.name}", flush=True)
            else:
                if emit_events:
                    events.emit(
                        "bayu",
                        "say",
                        f"Menganimasikan {shot_id} ({done}/{total_shots}) via Wan 2.2 TI2V...",
                        video_id=video_id,
                    )
                print(
                    f"[{done}/{total_shots}] Menganimasikan Wan 2.2 ({width}x{height}, {length}f): {shot_id}...",
                    flush=True,
                )
                uploaded = upload_png(client, src_png)
                graph = wan22_ti2v_graph(
                    unet_name=wan_cfg["unet"],
                    clip_name=wan_cfg["clip"],
                    vae_name=wan_cfg["vae"],
                    start_image=uploaded,
                    prompt=motion_prompt,
                    seed=shot_seed,
                    width=width,
                    height=height,
                    length=length,
                    fps=fps,
                    steps=steps,
                    cfg=cfg,
                    filename_prefix=f"AI-Office/{video_id}/{shot_id}",
                )
                run_video_graph(client, graph, out_mp4)
                write_json(out_mp4.with_suffix(".wan.meta.json"), {
                    "video_id": video_id,
                    "scene_id": sc_id,
                    "shot_id": shot_id,
                    "source_image": src_png.name,
                    "motion_prompt": motion_prompt,
                    "seed": shot_seed,
                    "width": width,
                    "height": height,
                    "length": length,
                    "fps": fps,
                    "size_bytes": out_mp4.stat().st_size,
                })

            sh["motion_prompt"] = motion_prompt
            sh["video_file"] = out_mp4.name
            animated_count += 1

    manifest["animated_with"] = wan_cfg["unet"]
    write_json(manifest_path, manifest)
    return manifest_path, animated_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID pekerjaan (misal 2026-w47-03)")
    parser.add_argument("--scenes", type=int, help="Batasi jumlah scene (misal 3 untuk uji cepat)")
    parser.add_argument("--seed", type=int, default=43)
    parser.add_argument("--width", type=int, default=WAN_WIDTH)
    parser.add_argument("--height", type=int, default=WAN_HEIGHT)
    parser.add_argument("--length", type=int, default=WAN_LENGTH, help="Jumlah frame Wan 2.2 (pola 4k+1, default 73)")
    parser.add_argument("--steps", type=int, default=WAN_STEPS)
    parser.add_argument("--cfg", type=float, default=WAN_CFG)
    args = parser.parse_args()

    try:
        with worker_lock("wan-animator.lock", "Bayu animator Wan 2.2"):
            path, count = animate_storybook_shots(
                args.id,
                scenes_limit=args.scenes,
                seed=args.seed,
                width=args.width,
                height=args.height,
                length=args.length,
                steps=args.steps,
                cfg=args.cfg,
            )
        print(f"ANIMASI WAN 2.2 SELESAI ({count} shot MP4): {path}")
    except Exception as exc:
        raise SystemExit(f"Animasi Wan 2.2 gagal: {exc}") from None


if __name__ == "__main__":
    main()
