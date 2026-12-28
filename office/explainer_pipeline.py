"""Orkestrator Sekuensial 5-Tahap 3D Isometric Explainer (100% Gratis & Ramah 6GB VRAM).

Setiap tahap yang memakai GPU dijalankan sebagai SUBPROCESS TERPISAH agar VRAM
dibersihkan 100% oleh OS sebelum lanjut ke tahap berikutnya:

  [1] Riset & Naskah (Agus -> Rina -> Bayu)         --> Cloud LLM API (0 GB VRAM)
  [2] Generate Voiceover (F5-TTS Indo + Trim Jeda)  --> Subprocess (~3.0 GB VRAM) -> EXIT
  [3] Ekstrak Word Timestamps (faster-whisper int8) --> Subprocess (~1.5 GB VRAM) -> EXIT
  [4] Quality Check Otomatis (Agent Sari)           --> CPU Only -> Validasi JSON
  [5] Render 3D + Callout + Subtitle + SFX (Remotion)--> Subprocess (~2.5 GB VRAM) -> FINAL MP4
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import db, events, llm, telegram
from .agents import agus, bayu, rina, sari
from .config import OUTPUT_DIR, ROOT, env, load_json

REMOTION_DIR = ROOT / "renderer_remotion"
REMOTION_PUBLIC_JOBS = REMOTION_DIR / "public" / "jobs"


def _pause():
    configured = env("STEP_DELAY")
    seconds = float(configured) if configured else (0.5 if llm.is_mock() else 0.0)
    if seconds > 0:
        time.sleep(seconds)


def _dump_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _run_python_stage(module_name: str, extra_args: list[str], *, label: str):
    """Jalankan tahap Python (F5-TTS / faster-whisper / QC) dalam subprocess terisolasi."""
    cmd = [sys.executable, "-m", module_name, *extra_args]
    print(f"  -> Menjalankan subprocess terisolasi [{label}]: {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode != 0:
        raise RuntimeError(f"Tahap '{label}' ({module_name}) gagal dengan exit code {result.returncode}.")


def stage1_prepare_scripts(video):
    """Tahap 1 (0 GB VRAM): Agus (style_pack) -> Rina (script.json) -> Bayu (scene_timeline.json)."""
    vid = video["id"]
    idea = video["idea"]
    out = OUTPUT_DIR / vid
    out.mkdir(parents=True, exist_ok=True)

    pack_path = out / "style_pack.json"
    if pack_path.exists():
        pack = json.loads(pack_path.read_text(encoding="utf-8"))
    else:
        events.emit("adit", "walk_to", "Ide siap diproduksi (3D Isometric).", target="agus", video_id=vid)
        _pause()
        events.emit("agus", "work", "Mengunci preset 3D Isometric Explainer & palet UI...", video_id=vid)
        pack = agus.make_style_pack(idea, mode="isometric")
        _dump_json(pack_path, pack)
        db.update_video(vid, style_pack=pack, status="style_ready")
        events.emit("agus", "say", "Preset 3D Isometric & palet UI dikunci.", video_id=vid)
        events.emit("adit", "back", video_id=vid)

    script_path = out / "script.json"
    if script_path.exists():
        script = json.loads(script_path.read_text(encoding="utf-8"))
        if not isinstance(script.get("beats"), list):
            script = None
    else:
        script = None

    if not script:
        events.emit("agus", "walk_to", "Lanjut tulis naskah pola Hook-Tapi-Jadi-CTA.", target="rina", video_id=vid)
        _pause()
        events.emit("rina", "work", "Menulis script.json kasual ritme cepat (2.4 WPS)...", video_id=vid)
        script = rina.write_script(idea, pack)
        _dump_json(script_path, script)
        db.update_video(vid, script=script, status="script_ready")
        events.emit("rina", "say", f"Naskah selesai: {script['title']} ({len(script['beats'])} beat).", video_id=vid)
        events.emit("agus", "back", video_id=vid)

    timeline_path = out / "scene_timeline.json"
    if timeline_path.exists():
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    else:
        events.emit("rina", "walk_to", "Naskah siap jadi timeline 3D.", target="bayu", video_id=vid)
        _pause()
        events.emit("bayu", "work", "Menyusun base_world & beat_actions 3D isometrik...", video_id=vid)
        timeline = bayu.build_scene_timeline(vid, pack, script)
        _dump_json(timeline_path, timeline)
        db.update_video(vid, scenes=timeline, status="scenes_ready")
        events.emit("bayu", "say", "scene_timeline.json tersimpan.", video_id=vid)
        events.emit("rina", "back", video_id=vid)

    info = (
        f"{script['title']}\n\n"
        f"{script.get('description', '')}\n\n"
        f"{' '.join(script.get('hashtags', []))}\n"
    )
    (out / "upload_info.txt").write_text(info, encoding="utf-8")
    return pack, script, timeline


def stage2_generate_voiceover(vid: str, *, backend: str | None = None, isolated: bool = True):
    """Tahap 2 (~3.0 GB VRAM -> EXIT): F5-TTS Indo + FFmpeg silenceremove."""
    db.update_video(vid, status="audio_processing")
    if isolated:
        args = ["--id", vid]
        if backend:
            args.extend(["--backend", backend])
        _run_python_stage("office.audio.tts_f5", args, label="F5-TTS Voiceover")
    else:
        from .audio import tts_f5

        tts_f5.generate_voiceover(vid, backend=backend)
    db.update_video(vid, status="audio_ready")


def stage3_align_timestamps(vid: str, *, align_backend: str = "auto", isolated: bool = True):
    """Tahap 3 (~1.5 GB VRAM atau CPU -> EXIT): faster-whisper int8 word timestamps."""
    if isolated:
        args = ["--id", vid, "--backend", align_backend]
        _run_python_stage("office.audio.aligner", args, label="faster-whisper Aligner")
    else:
        from .audio import aligner

        aligner.align_video(vid, backend=align_backend)
    db.update_video(vid, status="aligned")


def stage4_quality_check(vid: str, *, lenient_wps: bool = False, isolated: bool = True):
    """Tahap 4 (CPU Only): Validasi otomatis Agent Sari (WPS, Struktur, SFX, Safe Zone)."""
    if isolated:
        args = ["--id", vid]
        if lenient_wps:
            args.append("--lenient-wps")
        _run_python_stage("office.agents.sari", args, label="Agent Sari QC")
        report_path = OUTPUT_DIR / vid / "qc_report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
    else:
        report = sari.run_qc(vid, strict_wps=not lenient_wps)
        if not report["passed"]:
            raise RuntimeError("QC Sari gagal: " + "; ".join(report["errors"]))
    db.update_video(vid, status="qc_passed")
    return report


def export_remotion_explainer_bundle(vid: str):
    """Kemas script.json, scene_timeline.json, timestamps.json, & aset media untuk renderer_remotion/."""
    out = OUTPUT_DIR / vid
    pack = json.loads((out / "style_pack.json").read_text(encoding="utf-8"))
    script = json.loads((out / "script.json").read_text(encoding="utf-8"))
    timeline = json.loads((out / "scene_timeline.json").read_text(encoding="utf-8"))
    timestamps = json.loads((out / "timestamps.json").read_text(encoding="utf-8"))
    sfx_map = load_json("sfx_map.json")
    models_manifest_path = ROOT / "assets" / "models_3d" / "manifest.json"
    models_manifest = (
        json.loads(models_manifest_path.read_text(encoding="utf-8"))
        if models_manifest_path.exists()
        else {"prefabs": {}}
    )

    public_dir = REMOTION_PUBLIC_JOBS / vid
    public_dir.mkdir(parents=True, exist_ok=True)
    rel_prefix = f"jobs/{vid}"

    # 1. Salin voiceover.wav
    vo_src = out / "audio" / "voiceover.wav"
    vo_rel = None
    if vo_src.exists():
        shutil.copy2(vo_src, public_dir / "voiceover.wav")
        vo_rel = f"{rel_prefix}/voiceover.wav"

    # 2. Salin SFX yang dipakai oleh beats
    sfx_files = {}
    cues_cfg = sfx_map.get("cues") or {}
    used_cues = {b.get("sfx_cue") for b in script.get("beats") or [] if b.get("sfx_cue")}
    for cue in sorted(used_cues):
        entry = cues_cfg.get(cue) or {}
        rel_path = entry.get("file") or f"assets/sfx/{cue}.wav"
        src = ROOT / rel_path
        if src.exists() and src.stat().st_size > 100:
            dst_name = f"sfx_{cue}{src.suffix}"
            shutil.copy2(src, public_dir / dst_name)
            sfx_files[cue] = {
                "file": f"{rel_prefix}/{dst_name}",
                "volume_db": float(entry.get("volume_db", sfx_map.get("default_volume_db", -6.0))),
            }

    # 3. Salin BGM bila tersedia
    bgm_rel = None
    bgm_cfg = pack.get("music") or {}
    bgm_candidates = [
        ROOT / str(bgm_cfg.get("file") or "assets/bgm/lofi_daylight.wav"),
        ROOT / "assets" / "bgm" / "lofi_daylight.wav",
        ROOT / "assets" / "bgm" / "clean_explainer.wav",
    ]
    for cand in bgm_candidates:
        if cand.exists() and cand.stat().st_size > 100:
            dst_name = f"bgm_{cand.name}"
            shutil.copy2(cand, public_dir / dst_name)
            bgm_rel = f"{rel_prefix}/{dst_name}"
            break

    # 4. Salin prefab .glb CC0 yang benar-benar ada di assets/models_3d/
    model_files = {}
    prefabs_cfg = models_manifest.get("prefabs") or {}
    for obj in (timeline.get("base_world") or {}).get("objects") or []:
        otype = obj.get("type")
        p_info = prefabs_cfg.get(otype)
        if p_info and p_info.get("file"):
            src = ROOT / p_info["file"]
            if src.exists() and src.stat().st_size > 100:
                dst_name = f"model_{src.name}"
                shutil.copy2(src, public_dir / dst_name)
                model_files[otype] = f"{rel_prefix}/{dst_name}"

    fps = int(pack.get("fps") or 30)
    duration_sec = max(3.0, float(timestamps.get("duration_sec") or 0.0) + 0.6)
    duration_frames = max(90, int(math.ceil(duration_sec * fps)))

    bundle = {
        "schema": "explainer_bundle_v1",
        "video_id": vid,
        "title": script.get("title") or vid,
        "fps": fps,
        "width": int((pack.get("resolution") or [1080, 1920])[0]),
        "height": int((pack.get("resolution") or [1080, 1920])[1]),
        "duration_sec": round(duration_sec, 3),
        "duration_frames": duration_frames,
        "ui_palette": pack.get("ui_palette") or {},
        "safe_zone": pack.get("safe_zone") or {},
        "audio_levels_db": pack.get("audio_levels_db") or {"voiceover": 0.0, "sfx": -6.0, "bgm": -22.0},
        "audio": {
            "voiceover_file": vo_rel,
            "bgm_file": bgm_rel,
            "sfx_files": sfx_files,
        },
        "models_3d": model_files,
        "script": script,
        "scene_timeline": timeline,
        "timestamps": timestamps,
    }

    bundle_path = out / "explainer_bundle.json"
    _dump_json(bundle_path, bundle)
    _dump_json(public_dir / "explainer_bundle.json", bundle)
    _dump_json(REMOTION_DIR / "public" / "latest_explainer_bundle.json", bundle)
    return bundle_path, bundle


def stage5_render_remotion(vid: str, *, output_mp4: Path | None = None, skip_render: bool = False):
    """Tahap 5 (~2.5 GB VRAM -> FINAL MP4): Ekspor bundle dan render dengan renderer_remotion."""
    bundle_path, bundle = export_remotion_explainer_bundle(vid)
    out_mp4 = Path(output_mp4 or (OUTPUT_DIR / vid / "final.mp4")).resolve()

    if skip_render:
        print(f"  -> [SKIP RENDER] Bundle Remotion siap di: {bundle_path}", flush=True)
        return bundle_path

    if not (REMOTION_DIR / "node_modules").exists():
        raise RuntimeError(
            f"Dependensi renderer_remotion belum terpasang di {REMOTION_DIR}. "
            "Jalankan: cd renderer_remotion && npm install"
        )

    npx = shutil.which("npx.cmd") or shutil.which("npx") or "npx"
    concurrency = str(max(1, int(env("REMOTION_CONCURRENCY", "1"))))
    gl_mode = env("REMOTION_GL", "angle").strip() or "angle"
    crf = str(int(env("REMOTION_CRF", "20")))

    cmd = [
        npx,
        "remotion",
        "render",
        "IsometricExplainer",
        str(out_mp4),
        f"--props={bundle_path.resolve()}",
        f"--concurrency={concurrency}",
        f"--gl={gl_mode}",
        f"--crf={crf}",
        "--overwrite",
    ]
    events.emit("sari", "work", "Merender 3D Isometric + Callout + Subtitle + Audio di Remotion...", video_id=vid)
    print(f"  -> Menjalankan Remotion render (6GB VRAM safe, concurrency={concurrency}): {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, cwd=str(REMOTION_DIR))
    if result.returncode != 0:
        raise RuntimeError(f"Remotion render gagal dengan exit code {result.returncode}.")

    db.update_video(vid, status="done")
    events.emit("sari", "say", f"Video selesai dirender: {out_mp4.name}", video_id=vid)
    if telegram.configured():
        telegram.send(
            f"✅ {vid} video 3D Isometric selesai!\n"
            f"Judul: {bundle['title']}\n"
            f"Durasi: {bundle['duration_sec']:.1f} dtk\n"
            f"Output: output/{vid}/final.mp4"
        )
    return out_mp4


def produce_isometric(
    vid: str,
    *,
    tts_backend: str | None = None,
    align_backend: str = "auto",
    lenient_wps: bool = False,
    skip_render: bool = False,
    isolated_subprocesses: bool = True,
):
    """Jalankan seluruh 5 tahap sekuensial ramah 6GB VRAM untuk satu video."""
    video = db.get_video(vid)
    if not video:
        raise ValueError(f"Video {vid} tidak ditemukan di database.")

    print(f"\n=== PRODUKSI 3D ISOMETRIC EXPLAINER (6GB VRAM SEQUENTIAL): {vid} ===")
    try:
        print("\n[1/5] Riset & Naskah (Agus -> Rina -> Bayu | Cloud LLM 0 GB VRAM)")
        stage1_prepare_scripts(video)

        print("\n[2/5] Voiceover F5-TTS Indo + Trim Jeda >180ms (Subprocess ~3.0 GB VRAM -> EXIT)")
        stage2_generate_voiceover(vid, backend=tts_backend, isolated=isolated_subprocesses)

        print("\n[3/5] Ekstrak Word Timestamps faster-whisper int8 (Subprocess ~1.5 GB VRAM -> EXIT)")
        stage3_align_timestamps(vid, align_backend=align_backend, isolated=isolated_subprocesses)

        print("\n[4/5] Quality Check Otomatis Agent Sari (CPU Only -> Validasi JSON)")
        stage4_quality_check(vid, lenient_wps=lenient_wps, isolated=isolated_subprocesses)

        print("\n[5/5] Render 3D Isometrik + Callout + Subtitle + SFX (Remotion ~2.5 GB VRAM -> MP4)")
        result = stage5_render_remotion(vid, skip_render=skip_render)

        print(f"\n=== SELESAI: {result} ===")
        return result
    except Exception as exc:
        db.update_video(vid, status="failed")
        events.emit("system", "say", f"Produksi {vid} berhenti: {exc}", video_id=vid)
        for actor in ("adit", "agus", "rina", "bayu", "sari"):
            events.emit(actor, "back", video_id=vid)
        raise


def produce_next_isometric(**kwargs):
    row = db.one("SELECT id FROM videos WHERE status='queued' ORDER BY created_at, id LIMIT 1")
    if not row:
        print("Tidak ada video di antrean.")
        return None
    produce_isometric(row["id"], **kwargs)
    return row["id"]
