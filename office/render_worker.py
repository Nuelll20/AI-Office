"""Worker produksi video end-to-end (Bayu latar ComfyUI -> Sari render & QC -> Telegram).

Mengambil pekerjaan berstatus storyboard_ready:
1. Bayu merender semua latar lokasi unik melalui ComfyUI (cached per lokasi).
2. Sari merender seluruh scene (1..N) memakai scene_render (Multi-POV + aktor HD + TTS).
3. Sari menggabungkan semua klip scene menjadi output/<id>/final.mp4.
4. Sari menjalankan QC teknis (resolusi, stream video+audio, durasi, batas ukuran 50 MB).
5. Sari mengirim video final ke Telegram Bos -> status awaiting_approval.
"""
import argparse
import json
import math
import re
import subprocess
import time
from contextlib import closing
from pathlib import Path

from . import db, events, progress_notify, telegram
from .config import OUTPUT_DIR
from .location_assets import ensure_locations
from .remotion_bridge import remotion_available, render_with_remotion
from .scene_render import HEIGHT, WIDTH, render_scene_clip
from .story_worker import worker_lock
from .storybook_keyframes import ensure_storybook_keyframes

TELEGRAM_SAFE_BYTES = 48 * 1024 * 1024


def _run(args, timeout=600):
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout)[-2000:])
    return result.stdout


def probe_video(path):
    """Periksa metadata teknis MP4 lewat ffprobe untuk QC Sari."""
    raw = _run([
        "ffprobe",
        "-v", "error",
        "-show_entries", "stream=codec_type,width,height:format=duration,size",
        "-of", "json",
        str(path),
    ], timeout=30)
    data = json.loads(raw)
    streams = data.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format") or {}
    dur = float(fmt.get("duration", "nan"))
    size = int(fmt.get("size", 0))
    return {
        "has_video": v_stream is not None,
        "has_audio": a_stream is not None,
        "width": int(v_stream["width"]) if v_stream and "width" in v_stream else 0,
        "height": int(v_stream["height"]) if v_stream and "height" in v_stream else 0,
        "duration_sec": dur,
        "size_bytes": size,
    }


def concat_clips(clip_paths, output_mp4, *, crf=20):
    """Gabungkan semua klip scene menjadi satu MP4 final yang konsisten."""
    if not clip_paths:
        raise ValueError("Tidak ada klip scene untuk digabungkan.")

    output_mp4 = Path(output_mp4)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    temp_out = output_mp4.with_suffix(".part.mp4")

    cmd = ["ffmpeg", "-y"]
    filter_inputs = []
    for idx, clip in enumerate(clip_paths):
        cmd.extend(["-i", str(clip)])
        filter_inputs.append(f"[{idx}:v:0][{idx}:a:0]")

    n = len(clip_paths)
    filter_complex = f"{''.join(filter_inputs)}concat=n={n}:v=1:a=1[v][a]"
    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-map", "[a]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "160k",
        "-ar", "48000",
        "-ac", "2",
        "-movflags", "+faststart",
        str(temp_out),
    ])
    _run(cmd, timeout=900)
    temp_out.replace(output_mp4)
    return output_mp4


def qc_final_video(video_path):
    """QC teknis oleh Sari sebelum dikirim ke Telegram."""
    path = Path(video_path)
    if not path.exists():
        raise RuntimeError(f"QC Sari gagal: file tidak ditemukan ({path}).")
    info = probe_video(path)
    issues = []
    if not info["has_video"]:
        issues.append("Stream video tidak ditemukan.")
    if not info["has_audio"]:
        issues.append("Stream audio tidak ditemukan.")
    if info["width"] != WIDTH or info["height"] != HEIGHT:
        issues.append(f"Resolusi {info['width']}x{info['height']} tidak sesuai {WIDTH}x{HEIGHT}.")
    if not math.isfinite(info["duration_sec"]) or info["duration_sec"] <= 1.0:
        issues.append(f"Durasi tidak valid: {info['duration_sec']}.")
    if info["size_bytes"] <= 0:
        issues.append("Ukuran berkas 0 byte.")
    if issues:
        raise RuntimeError("QC Sari gagal: " + " ".join(issues))
    return info


def recover_stale_renders():
    """Pulihkan pekerjaan yang terhenti di status rendering ke storyboard_ready."""
    with closing(db._conn()) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT id FROM videos WHERE status='rendering'"
            ).fetchall()
            for row in rows:
                conn.execute(
                    "UPDATE videos SET status='storyboard_ready', updated_at=? WHERE id=?",
                    (time.time(), row["id"]),
                )
            return [r["id"] for r in rows]


def _claim_job(video_id=None, source="telegram"):
    with closing(db._conn()) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if video_id:
                row = conn.execute(
                    "SELECT id,status,brief FROM videos WHERE id=?",
                    (video_id,),
                ).fetchone()
                if not row:
                    raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
                if row["status"] not in ("storyboard_ready", "render_failed", "revision_requested"):
                    raise ValueError(
                        f"Pekerjaan {video_id} berstatus {row['status']}; "
                        "butuh storyboard_ready (atau render_failed)."
                    )
                chosen = row["id"]
            else:
                rows = conn.execute(
                    "SELECT id,brief FROM videos WHERE status='storyboard_ready' "
                    "ORDER BY created_at ASC, id ASC"
                ).fetchall()
                chosen = None
                for row in rows:
                    if source == "all":
                        chosen = row["id"]
                        break
                    brief = json.loads(row["brief"]) if row["brief"] else {}
                    if brief.get("source") == source:
                        chosen = row["id"]
                        break
                if not chosen:
                    return None

            conn.execute(
                "UPDATE videos SET status='rendering', updated_at=? WHERE id=?",
                (time.time(), chosen),
            )
            return chosen


def produce_video(
    video_id,
    *,
    use_comfyui=True,
    send_to_telegram=True,
    engine="auto",
    visual_mode="auto",
):
    """Jalankan seluruh tahap produksi video untuk satu video_id yang sudah diklaim."""
    video = db.get_video(video_id)
    if not video:
        raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
    board = video.get("scenes")
    if not isinstance(board, dict) or board.get("schema_version") != 3:
        raise ValueError("Pekerjaan belum memiliki storyboard Bayu versi 3.")

    bible = video.get("story_bible") or {}
    title = bible.get("title") or video.get("idea") or video_id
    scenes = board.get("scenes") or []
    if not scenes:
        raise ValueError("Storyboard tidak memiliki scene.")

    chosen_engine = (
        ("remotion" if remotion_available() else "pillow")
        if engine == "auto"
        else engine
    )
    chosen_visual = (
        ("toon3d" if chosen_engine == "remotion" else "rig")
        if visual_mode == "auto"
        else visual_mode
    )

    try:
        # 1. Mode toon3d langsung merender dunia 3D Diorama di Remotion (super cepat tanpa antre ComfyUI!).
        #    Mode storybook / rig tetap bisa menggunakan ComfyUI bila dipilih secara eksplisit.
        location_map = {}
        keyframes_rendered = 0
        if use_comfyui and chosen_visual != "toon3d":
            if chosen_visual == "storybook":
                events.emit(
                    "bayu",
                    "say",
                    f"Memulai render keyframe 3D Clay Storybook {video_id} ({title}).",
                    video_id=video_id,
                )
                if send_to_telegram:
                    progress_notify.notify_stage(
                        video_id,
                        "🎨 Bayu mulai merender ilustrasi 3D Clay (Opsi 1) di ComfyUI...",
                        f"{len(scenes)} scene akan dirender dengan IPAdapter untuk menjaga konsistensi tokoh.",
                        video=video,
                    )
                _, kf_scenes = ensure_storybook_keyframes(video_id, emit_events=True)
                keyframes_rendered = sum(len(sc.get("shots", [])) for sc in kf_scenes)
                events.emit(
                    "bayu",
                    "walk_to",
                    f"{keyframes_rendered} keyframe 3D Clay {video_id} selesai, diserahkan ke Sari.",
                    target="sari",
                    video_id=video_id,
                )
                events.emit("bayu", "back", "Kembali ke meja visual.", video_id=video_id)
                if send_to_telegram:
                    progress_notify.notify_stage(
                        video_id,
                        f"🖼️ Bayu selesai merender {keyframes_rendered} keyframe 3D Clay!",
                        "Lanjut ke Sari untuk mixing suara (BGM + SFX) dan render MP4 via Remotion.",
                        video=video,
                    )
            else:
                events.emit("bayu", "say", f"Memulai render latar lokasi {video_id} ({title}).", video_id=video_id)
                location_map = ensure_locations(video_id, emit_events=True)
                events.emit("bayu", "walk_to", f"Latar lokasi {video_id} selesai, diserahkan ke Sari.", target="sari", video_id=video_id)
                events.emit("bayu", "back", "Kembali ke meja visual.", video_id=video_id)

        final_mp4 = OUTPUT_DIR / video_id / "final.mp4"

        if chosen_engine == "remotion":
            # 2-3. Sari merender seluruh video langsung via Remotion (Toon 3D Diorama / Storybook / Rig + BGM + SFX)
            events.emit(
                "sari",
                "say",
                f"Merender {len(scenes)} scene via Remotion ({chosen_visual}) untuk {video_id}: {title}...",
                video_id=video_id,
            )
            render_with_remotion(video_id, final_mp4, crf=20, visual_mode=chosen_visual)
            if final_mp4.stat().st_size > TELEGRAM_SAFE_BYTES:
                print("Ukuran > 48 MB; merender ulang dengan CRF 26 agar muat Telegram...", flush=True)
                render_with_remotion(video_id, final_mp4, crf=26, visual_mode=chosen_visual)
            rendered_count = len(scenes)
        else:
            # Fallback jalur Pillow lama per scene + concat FFmpeg
            events.emit("sari", "say", f"Memulai produksi {len(scenes)} scene untuk {video_id}: {title}.", video_id=video_id)
            clip_paths = []
            for idx, sc in enumerate(scenes, start=1):
                sc_num = int(sc.get("id", idx))
                events.emit("sari", "say", f"Merender scene {idx}/{len(scenes)} ({video_id})...", video_id=video_id)
                print(f"\n=== [{video_id}] Render Scene {idx}/{len(scenes)} (id={sc_num}) ===", flush=True)
                mp4_path, _ = render_scene_clip(video_id, scene_number=sc_num)
                clip_paths.append(mp4_path)

            events.emit("sari", "say", f"Menggabungkan {len(clip_paths)} klip menjadi video final...", video_id=video_id)
            print(f"\n=== [{video_id}] Menggabungkan {len(clip_paths)} klip -> {final_mp4} ===", flush=True)
            concat_clips(clip_paths, final_mp4, crf=20)

            if final_mp4.stat().st_size > TELEGRAM_SAFE_BYTES:
                print("Ukuran > 48 MB; mengompresi ulang agar muat dikirim ke Telegram...", flush=True)
                concat_clips(clip_paths, final_mp4, crf=26)
            rendered_count = len(clip_paths)

        # 4. QC teknis Sari
        events.emit("sari", "say", f"Melakukan QC teknis pada video final {video_id}...", video_id=video_id)
        qc_info = qc_final_video(final_mp4)
        print(
            f"QC SARI LOLOS: {qc_info['width']}x{qc_info['height']}, "
            f"{qc_info['duration_sec']:.1f} dtk, {qc_info['size_bytes'] / (1024 * 1024):.1f} MB",
            flush=True,
        )

        # 5. Kirim ke Telegram (jika aktif)
        delivered = False
        if send_to_telegram and telegram.configured():
            brief = video.get("brief") or {}
            tg_meta = brief.get("telegram") or {}
            chat_id = tg_meta.get("chat_id")
            caption = (
                f"🎬 {title}\n"
                f"ID: {video_id} | {len(scenes)} scene | {qc_info['duration_sec']:.1f} dtk\n\n"
                f"Balas untuk keputusan:\n"
                f"/approve {video_id}\n"
                f"/revisi {video_id} catatan Anda\n"
                f"/tolak {video_id}"
            )
            events.emit("sari", "walk_to", f"Mengirim video {video_id} ke Telegram Bos...", target="telegram", video_id=video_id)
            print(f"Mengirim {final_mp4.name} ke Telegram...", flush=True)
            telegram.send_video(final_mp4, caption=caption, chat_id=chat_id)
            delivered = True
            new_status = "awaiting_approval"
            events.emit("sari", "say", f"Video {video_id} terkirim ke Telegram! Menunggu persetujuan Bos.", video_id=video_id)
            events.emit("sari", "back", "Kembali ke meja QC.", video_id=video_id)
        else:
            new_status = "video_ready"
            events.emit("sari", "walk_to", f"Video {video_id} selesai (tanpa kirim Telegram).", target="outbox", video_id=video_id)
            events.emit("sari", "back", "Kembali ke meja QC.", video_id=video_id)

        report = {
            "video_id": video_id,
            "title": title,
            "engine": chosen_engine,
            "visual_mode": chosen_visual,
            "status": new_status,
            "final_mp4": str(final_mp4),
            "scene_count": rendered_count,
            "keyframes_rendered": keyframes_rendered,
            "locations_rendered": {k: str(v) for k, v in location_map.items()},
            "qc": qc_info,
            "telegram_sent": delivered,
            "completed_at": time.time(),
        }
        (OUTPUT_DIR / video_id / "production_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        db.update_video(video_id, status=new_status)
        return report

    except Exception as exc:
        db.update_video(video_id, status="render_failed")
        events.emit("sari", "say", f"Produksi {video_id} gagal: {str(exc)[:140]}", video_id=video_id)
        if send_to_telegram:
            progress_notify.notify_stage(
                video_id,
                "⚠️ Produksi video terhenti (render_failed).",
                str(exc)[:180],
                video=video,
            )
        raise


def process_next(
    *,
    video_id=None,
    source="telegram",
    use_comfyui=True,
    send_to_telegram=True,
    engine="auto",
    visual_mode="auto",
):
    chosen = _claim_job(video_id=video_id, source=source)
    if not chosen:
        return None
    return produce_video(
        chosen,
        use_comfyui=use_comfyui,
        send_to_telegram=send_to_telegram,
        engine=engine,
        visual_mode=visual_mode,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", help="Render satu pekerjaan spesifik (misal 2026-w47-03)")
    parser.add_argument("--once", action="store_true", help="Ambil satu pekerjaan lalu berhenti")
    parser.add_argument("--source", choices=("telegram", "cli", "all"), default="telegram")
    parser.add_argument("--engine", choices=("auto", "remotion", "pillow"), default="auto")
    parser.add_argument("--visual-mode", choices=("auto", "toon3d", "storybook", "rig"), default="auto")
    parser.add_argument("--skip-comfyui", action="store_true", help="Lewati render ComfyUI")
    parser.add_argument("--no-telegram", action="store_true", help="Jangan kirim video/notif ke Telegram")
    parser.add_argument("--interval", type=float, default=4.0, help="Jeda polling (detik)")
    args = parser.parse_args()

    db.init()
    try:
        with worker_lock("render-worker.lock", "Sari produksi video"):
            recovered = recover_stale_renders()
            if recovered:
                print(f"Memulihkan pekerjaan terhenti: {', '.join(recovered)}", flush=True)

            if args.id or args.once:
                report = process_next(
                    video_id=args.id,
                    source=args.source,
                    use_comfyui=not args.skip_comfyui,
                    send_to_telegram=not args.no_telegram,
                    engine=args.engine,
                    visual_mode=args.visual_mode,
                )
                if report is None:
                    print("Belum ada pekerjaan berstatus storyboard_ready.")
                else:
                    print(
                        f"SELESAI {report['video_id']} ({report['status']}, "
                        f"engine={report['engine']}, mode={report['visual_mode']}): "
                        f"{report['final_mp4']} ({report['qc']['duration_sec']:.1f} dtk)"
                    )
                return

            print(
                f"Worker produksi Sari aktif (source={args.source}, engine={args.engine}, "
                f"mode={args.visual_mode}, ComfyUI={'YA' if not args.skip_comfyui else 'TIDAK'}). "
                "Menunggu pekerjaan storyboard_ready... (Ctrl+C berhenti)",
                flush=True,
            )
            while True:
                try:
                    report = process_next(
                        source=args.source,
                        use_comfyui=not args.skip_comfyui,
                        send_to_telegram=not args.no_telegram,
                        engine=args.engine,
                        visual_mode=args.visual_mode,
                    )
                    if report:
                        print(
                            f"SELESAI {report['video_id']} ({report['status']}, "
                            f"engine={report['engine']}, mode={report['visual_mode']}): "
                            f"{report['final_mp4']} ({report['qc']['duration_sec']:.1f} dtk)",
                            flush=True,
                        )
                    else:
                        time.sleep(max(1.0, args.interval))
                except Exception as exc:
                    print(f"ERROR produksi: {exc}", flush=True)
                    time.sleep(max(3.0, args.interval))
    except KeyboardInterrupt:
        print("\nWorker produksi berhenti.")
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"GAGAL: {exc}\n")


if __name__ == "__main__":
    main()
