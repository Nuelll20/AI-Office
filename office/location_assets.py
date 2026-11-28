"""Render otomatis semua latar lokasi (location:*) dari storyboard v3 via ComfyUI.

Setiap lokasi unik di cerita hanya dirender sekali dan disimpan di
output/<video_id>/locations/ beserta cache hash & pemulihan job .job.json.
Jika lokasi sudah pernah dirender di asset-proof terbaru, file itu dipakai ulang.
"""
import argparse
import json
import re
from pathlib import Path

from . import db, events
from .asset_cutout import latest_proof
from .asset_prompts import prepare_asset
from .asset_proof import (
    digest,
    image_details,
    resume_image,
    sample_negative,
    sample_prompt,
    write_json,
)
from .comfyui import ComfyUI, workflow
from .config import OUTPUT_DIR, env
from .story_worker import worker_lock


def _board_locations(board):
    source = board.get("assets")
    if isinstance(source, dict):
        assets = [dict(value, id=key) for key, value in source.items()]
    elif isinstance(source, list):
        assets = source
    else:
        return []
    return [a for a in assets if a.get("kind") == "location"]


def _existing_proof_locations(video_id, video):
    found = {}
    try:
        proof_folder, proof = latest_proof(video_id, video)
    except ValueError:
        return found
    for item in proof.get("assets", []):
        if item.get("kind") == "location":
            p = proof_folder / item["file"]
            if p.exists():
                found[item["asset_id"]] = p
    return found


def ensure_locations(video_id, *, seed=43, emit_events=True):
    """Pastikan semua lokasi storyboard sudah memiliki PNG ComfyUI.

    Mengembalikan dict {asset_id: Path}.
    """
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError("ID pekerjaan tidak valid.")
    video = db.get_video(video_id)
    if not video:
        raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
    board = video.get("scenes")
    if not isinstance(board, dict) or board.get("schema_version") != 3:
        raise ValueError("Pekerjaan belum memiliki storyboard Bayu versi 3.")

    locations = _board_locations(board)
    if not locations:
        return {}

    folder = OUTPUT_DIR / video_id / "locations"
    folder.mkdir(parents=True, exist_ok=True)
    reusable = _existing_proof_locations(video_id, video)

    # Cek apakah ada lokasi yang benar-benar butuh ComfyUI
    need_comfy = []
    resolved = {}
    manifest_assets = []

    for loc in locations:
        aid = loc["id"]
        if aid in reusable:
            src = reusable[aid]
            resolved[aid] = src
            manifest_assets.append({
                "asset_id": aid,
                "name": loc.get("name", aid),
                "source": "asset_proof",
                "file": str(src),
                "image": image_details(src),
            })
        else:
            need_comfy.append(loc)

    if need_comfy:
        client = ComfyUI()
        checkpoint = env("COMFYUI_CHECKPOINT")
        if not checkpoint or checkpoint not in client.checkpoints():
            raise RuntimeError(
                "ComfyUI belum siap atau COMFYUI_CHECKPOINT tidak cocok. "
                "Nyalakan ComfyUI lalu cek dengan: python -m office.comfyui check"
            )

        if emit_events:
            events.emit(
                "bayu",
                "say",
                f"Menyiapkan {len(need_comfy)} latar lokasi baru via ComfyUI untuk {video_id}.",
                video_id=video_id,
            )

        for idx, loc in enumerate(need_comfy, start=1):
            aid = loc["id"]
            name = loc.get("name", aid)
            print(f"[Lokasi {idx}/{len(need_comfy)}] Menyiapkan prompt: {aid}", flush=True)
            prepared = prepare_asset(video_id, video, loc)
            prompt = sample_prompt(prepared)
            negative = sample_negative(prepared)
            loc_seed = int(digest([video_id, aid, seed])[:16], 16)
            graph = workflow(checkpoint, prompt, loc_seed, negative_prompt=negative)

            slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", aid.split(":", 1)[-1]).strip("_") or "loc"
            out_png = folder / f"{slug}-{digest(aid)[:10]}.png"
            meta_file = out_png.with_suffix(".loc.json")

            saved = None
            if meta_file.exists():
                try:
                    saved = json.loads(meta_file.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    saved = None

            if (
                out_png.exists()
                and saved is not None
                and saved.get("asset_id") == aid
                and saved.get("workflow") == graph
                and saved.get("server") == client.url
                and saved.get("image") == image_details(out_png)
            ):
                details = saved["image"]
                print(f"  Pakai latar tersimpan: {aid}", flush=True)
            elif out_png.with_suffix(".job.json").exists():
                details = resume_image(client, out_png, graph)
                print(f"  Job latar dipulihkan: {aid}", flush=True)
            else:
                if emit_events:
                    events.emit(
                        "bayu",
                        "say",
                        f"Merender latar {name} ({idx}/{len(need_comfy)}) di ComfyUI...",
                        video_id=video_id,
                    )
                print(f"  Merender ComfyUI: {aid}...", flush=True)
                client.generate(prompt, out_png, seed=loc_seed, negative_prompt=negative)
                details = image_details(out_png)

            write_json(meta_file, {
                "video_id": video_id,
                "asset_id": aid,
                "name": name,
                "seed": loc_seed,
                "server": client.url,
                "workflow": graph,
                "image": details,
            })
            resolved[aid] = out_png
            manifest_assets.append({
                "asset_id": aid,
                "name": name,
                "source": "locations",
                "file": out_png.name,
                "image": details,
            })

    write_json(folder / "manifest.json", {
        "purpose": "story_locations",
        "video_id": video_id,
        "bible_revision": video.get("bible_revision"),
        "script_revision": (video.get("script") or {}).get("script_revision"),
        "assets": manifest_assets,
    })
    return resolved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID pekerjaan (misal 2026-w47-03)")
    parser.add_argument("--seed", type=int, default=43)
    args = parser.parse_args()
    try:
        with worker_lock("location-assets.lock", "Bayu latar lokasi"):
            result = ensure_locations(args.id, seed=args.seed)
        print(f"LATAR SIAP ({len(result)} lokasi): {list(result.keys())}")
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"GAGAL: {exc}\n")


if __name__ == "__main__":
    main()
