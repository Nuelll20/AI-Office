"""Jembatan Python -> Remotion untuk merender cerita storyboard v3 menjadi MP4 HD.

Tugas modul ini:
1. Mengumpulkan latar ComfyUI, audio nyata (Edge TTS / cache / eksternal),
   amplitudo RMS per frame, subtitle, dan DNA visual aktor untuk semua scene.
2. Menyalin aset media ke renderer/public/jobs/<video_id>/ agar bisa diakses
   staticFile() oleh Remotion.
3. Menulis remotion_bundle.json dan (opsional) menjalankan npx remotion render.
"""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

from . import db
from .actor_rig import infer_actor_spec
from .config import OUTPUT_DIR, ROOT
from .location_assets import location_variant_asset_id
from .scene_render import (
    FPS,
    _audio_rms_per_frame,
    _discover_saved_assets,
    _prepare_audio_timeline,
)
from .sound_design import (
    detect_scene_sfx,
    ensure_bgm_wav,
    ensure_sfx_wav,
    infer_story_bgm_mood,
    mix_voice_with_sfx,
)
from .storybook_keyframes import (
    detect_atmosphere,
    discover_storybook_keyframes,
)

RENDERER_DIR = ROOT / "renderer"
PUBLIC_JOBS_DIR = RENDERER_DIR / "public" / "jobs"


def _align_timeline_to_rms(timeline_lines, subtitle_cues, rms_values, fps):
    """Kunci waktu mulai & selesai setiap dialog + subtitle ke gelombang suara nyata (RMS).

    Menghilangkan masalah Edge TTS di mana .srt lebih panjang ~1 detik dari suara asli
    dan jeda antar-kalimat di dalam satu baris tidak sinkron dengan kemunculan teks.
    """
    n_frames = len(rms_values)
    if n_frames == 0:
        return timeline_lines, subtitle_cues

    voice_thresh = 0.015
    silence_thresh = 0.010

    def _voice_span(t0, t1):
        f0 = max(0, min(n_frames - 1, int(math.floor(t0 * fps))))
        f1 = max(f0, min(n_frames - 1, int(math.ceil(t1 * fps))))
        active = [f for f in range(f0, f1 + 1) if rms_values[f] >= voice_thresh]
        if not active:
            return t0, t1
        vs = max(t0, active[0] / fps - 0.03)
        ve = min(t1, (active[-1] + 1) / fps + 0.05)
        return (round(vs, 3), round(ve, 3)) if ve > vs + 0.08 else (t0, t1)

    aligned_lines = []
    aligned_cues = []

    for ln in timeline_lines:
        orig_s = float(ln["start"])
        orig_e = float(ln["end"])
        vs, ve = _voice_span(orig_s, orig_e)

        # Ambil semua subtitle cue yang berada di dalam rentang baris ini
        line_cues = [
            dict(c)
            for c in subtitle_cues
            if orig_s - 0.15 <= 0.5 * (float(c["start"]) + float(c["end"])) <= orig_e + 0.25
        ]

        if len(line_cues) == 1:
            c = line_cues[0]
            c["start"] = vs
            c["end"] = ve
            aligned_cues.append(c)
        elif len(line_cues) > 1:
            # 1. Skala proporsional dari rentang .srt asli ke rentang suara nyata [vs, ve]
            c_min = float(line_cues[0]["start"])
            c_max = max(c_min + 0.1, float(line_cues[-1]["end"]))
            span_orig = max(0.1, c_max - c_min)
            span_voice = max(0.1, ve - vs)

            scaled = []
            for c in line_cues:
                rs = vs + ((float(c["start"]) - c_min) / span_orig) * span_voice
                re_ = vs + ((float(c["end"]) - c_min) / span_orig) * span_voice
                scaled.append({**c, "start": rs, "end": max(rs + 0.15, re_)})

            # 2. Cari lembah hening nyata (jeda napas antar-kalimat) di sekitar batas antar-cue
            for j in range(len(scaled) - 1):
                boundary = 0.5 * (scaled[j]["end"] + scaled[j + 1]["start"])
                search_f0 = max(
                    int(scaled[j]["start"] * fps) + 4,
                    int((boundary - 0.85) * fps),
                )
                search_f1 = min(
                    int(scaled[j + 1]["end"] * fps) - 4,
                    int((boundary + 0.85) * fps),
                    n_frames - 1,
                )
                if search_f1 > search_f0 + 2:
                    # Cari run frame hening terpanjang di jendela pencarian
                    best_run = None
                    cur_start = None
                    for f in range(search_f0, search_f1 + 1):
                        if rms_values[f] < silence_thresh:
                            if cur_start is None:
                                cur_start = f
                        else:
                            if cur_start is not None:
                                run = (cur_start, f - 1)
                                if best_run is None or (run[1] - run[0]) > (best_run[1] - best_run[0]):
                                    best_run = run
                                cur_start = None
                    if cur_start is not None:
                        run = (cur_start, search_f1)
                        if best_run is None or (run[1] - run[0]) > (best_run[1] - best_run[0]):
                            best_run = run

                    if best_run is not None and (best_run[1] - best_run[0]) >= 2:
                        scaled[j]["end"] = round(best_run[0] / fps + 0.03, 3)
                        scaled[j + 1]["start"] = round((best_run[1] + 1) / fps - 0.02, 3)
                    else:
                        mid_f = min(
                            range(search_f0, search_f1 + 1),
                            key=lambda f: rms_values[f],
                        )
                        mid_t = round(mid_f / fps, 3)
                        scaled[j]["end"] = mid_t
                        scaled[j + 1]["start"] = mid_t

            # 3. Kunci tiap cue ke frame suara pertamanya dan terakhirnya
            for j, c in enumerate(scaled):
                cs, ce = _voice_span(c["start"], c["end"])
                if j > 0 and cs < scaled[j - 1]["end"]:
                    cs = scaled[j - 1]["end"]
                c["start"] = round(cs, 3)
                c["end"] = round(max(cs + 0.12, ce), 3)
                aligned_cues.append(c)

        aligned_lines.append({
            **ln,
            "start": vs,
            "end": ve,
        })

    return aligned_lines, aligned_cues if aligned_cues else subtitle_cues


def _infer_actor_pose(action_text, expr_text, is_seated_desk, is_walking, is_sleeping, *, is_primary=True):
    low = f"{action_text} {expr_text}".lower()
    if is_sleeping:
        return "sleep"
    if is_walking:
        return "walk"
    if any(k in low for k in ("memeluk", "peluk")):
        return "hug"
    # Pose 'write' (memegang pensil menulis di meja) HANYA dipakai jika memang ada meja (is_seated_desk)
    if is_seated_desk and is_primary and any(k in low for k in ("menggambar", "menulis", "menoreh", "mengisi lembar")):
        return "write"
    if is_primary and any(k in low for k in ("memegang", "menunjukkan", "memasang bingkai")):
        return "hold"
    if any(k in low for k in ("lesu", "sedih", "ragu", "kecewa")):
        return "sad"
    if is_seated_desk:
        return "idle"
    return "idle"


def export_remotion_bundle(
    video_id,
    *,
    scenes_limit=None,
    transition_frames=8,
    reuse_existing_audio=False,
    include_bgm=True,
    include_sfx=True,
    visual_mode="auto",
):
    """Ekspor bundle JSON + aset media (keyframe Opsi 1 / latar, audio + SFX + BGM) ke renderer/public/jobs/<video_id>/."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError("ID pekerjaan tidak valid.")
    video = db.get_video(video_id)
    if not video:
        raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
    board = video.get("scenes")
    if not isinstance(board, dict) or board.get("schema_version") != 3:
        raise ValueError("Pekerjaan belum memiliki storyboard Bayu versi 3.")

    bible = video.get("story_bible") or {}
    script = video.get("script") or {}
    char_defs = {c["id"]: c for c in bible.get("characters", [])}
    char_names = {c["id"]: c.get("name", c["id"]) for c in bible.get("characters", [])}
    # Profil dasar setiap tokoh dari Story Bible (dipakai agar identitas suara konsisten dari Scene 1..12!)
    base_actor_specs_by_char = {
        cid: infer_actor_spec(cid, cdef.get("name", cid), cdef.get("description", ""), "", "")
        for cid, cdef in char_defs.items()
    }
    state_defs = {st["id"]: st for st in script.get("character_states", [])}
    saved_assets = _discover_saved_assets(video_id, video)
    storybook_keyframes = discover_storybook_keyframes(video_id)

    public_dir = PUBLIC_JOBS_DIR / video_id
    public_dir.mkdir(parents=True, exist_ok=True)
    rel_prefix = f"jobs/{video_id}"

    raw_scenes = board.get("scenes") or []
    if scenes_limit:
        raw_scenes = raw_scenes[: int(scenes_limit)]

    scene_bundles = []
    for idx, sc in enumerate(raw_scenes, start=1):
        sc_num = int(sc.get("id", idx))
        visual = sc.get("visual") or {}
        vis_actors = [a for a in visual.get("actors", []) if a.get("visible", True)]

        actor_specs_by_char = {}
        actor_specs_by_asset = {}
        for act in vis_actors:
            aid = act["asset_id"]
            parts = aid.split(":")
            cid = parts[1] if len(parts) >= 2 else aid
            sid = parts[2] if len(parts) >= 3 else ""
            cdef = char_defs.get(cid, {})
            sdef = state_defs.get(sid, {})
            spec = infer_actor_spec(
                cid,
                cdef.get("name", cid),
                cdef.get("description", ""),
                sdef.get("description", ""),
                sid,
            )
            # Pastikan tuple RGB jadi list JSON-serializable
            clean_spec = {
                k: list(v) if isinstance(v, tuple) else v
                for k, v in spec.items()
            }
            actor_specs_by_asset[aid] = clean_spec
            actor_specs_by_char[cid] = clean_spec

        # Audio nyata per scene dengan intonasi emosional sesuai konteks adegan
        action_text = str(sc.get("action") or "")
        comp_text = str(visual.get("composition") or "")
        cond_text = " ".join(str(c) for c in (sc.get("conditions") or []))
        mood_hint = " ".join([
            action_text,
            " ".join(str(a.get("expression") or "") for a in vis_actors),
        ])
        audio_work_dir = OUTPUT_DIR / video_id / "scene-clips" / f"scene-{sc_num:02d}" / "audio"
        wav_path, total_duration, timeline_lines, subtitle_cues = _prepare_audio_timeline(
            sc.get("lines") or [],
            actor_specs_by_char,
            char_names,
            audio_work_dir,
            lead_in=0.85,
            mood_hint=mood_hint,
            reuse_existing_audio=reuse_existing_audio,
            base_actor_specs=base_actor_specs_by_char,
        )
        duration_frames = max(45, int(math.ceil(total_duration * FPS)))
        rms_raw = _audio_rms_per_frame(wav_path, duration_frames, FPS)
        rms_values = [round(v, 4) for v in rms_raw]
        timeline_lines, subtitle_cues = _align_timeline_to_rms(
            timeline_lines,
            subtitle_cues,
            rms_values,
            FPS,
        )

        # Campurkan SFX lingkungan halus (hujan/langkah/pensil/gelembung) di bawah suara
        # sambil tetap mempertahankan RMS & timing murni dari suara asli!
        final_scene_wav = wav_path
        if include_sfx:
            try:
                sfx_kind = detect_scene_sfx(sc, bible)
                sfx_wav = audio_work_dir / f"sfx_{sfx_kind}.wav"
                mixed_wav = audio_work_dir / "scene_audio_sfx.wav"
                ensure_sfx_wav(sfx_kind, total_duration, sfx_wav)
                mix_voice_with_sfx(wav_path, sfx_wav, mixed_wav)
                final_scene_wav = mixed_wav
            except Exception as exc:
                print(f"Catatan SFX scene {sc_num} dilewati: {exc}", flush=True)

        # Salin WAV ke renderer/public/jobs/<video_id>/ dengan hash pendek (anti-stale browser cache)
        wav_stat = Path(final_scene_wav).stat()
        wav_tag = hashlib.sha1(f"{wav_stat.st_size}:{wav_stat.st_mtime_ns}".encode("utf-8")).hexdigest()[:8]
        for old_wav in public_dir.glob(f"scene_{sc_num:02d}*.wav"):
            if old_wav.name != f"scene_{sc_num:02d}_{wav_tag}.wav":
                old_wav.unlink(missing_ok=True)
        pub_audio_name = f"scene_{sc_num:02d}_{wav_tag}.wav"
        shutil.copy2(final_scene_wav, public_dir / pub_audio_name)

        # Analisis konteks adegan (perbaikan: tidur tidak pernah memicu insert buku!)
        combined = f"{action_text} {comp_text} {cond_text}".lower()

        is_sleeping = any(k in combined for k in ("tertidur", "tidur lelap", "kepala bersandar"))
        is_walking = (not is_sleeping) and any(
            k in action_text.lower() for k in ("berjalan", "menyusuri", "melangkah menuju")
        )
        is_seated_desk = (not is_walking) and any(
            k in combined for k in ("meja belajar", "duduk di meja", "meja kelas", "meja ujian", "di atas buku catatannya")
        )
        is_indoor = is_seated_desk or any(
            k in combined for k in ("dinding kayu", "ruang kelas", "ruang tengah", "dalam rumah", "etalase", "toko")
        )

        # Pilih latar ComfyUI: prioritaskan varian __interior untuk adegan di dalam rumah!
        bg_asset_id = (sc.get("asset_refs") or {}).get("background")
        loc_meta = (board.get("assets") or {}).get(bg_asset_id) if isinstance(board.get("assets"), dict) else {}
        loc_name = (loc_meta or {}).get("name", "")
        variant_bg_id = location_variant_asset_id(bg_asset_id, sc, loc_name)
        needs_interior_variant = (variant_bg_id != bg_asset_id)

        bg_src = saved_assets.get(variant_bg_id)
        background_is_interior = True
        if not bg_src:
            if needs_interior_variant:
                # Latar rumah masih eksterior: tandai agar Remotion pakai interior ruangan hangat
                # sampai ComfyUI merender varian __interior!
                background_is_interior = False
                bg_src = saved_assets.get(bg_asset_id)
            else:
                bg_src = saved_assets.get(bg_asset_id)

        bg_rel = None
        if bg_src and Path(bg_src).exists():
            bg_key = variant_bg_id if saved_assets.get(variant_bg_id) else bg_asset_id
            bg_name = f"bg_{re.sub(r'[^a-zA-Z0-9_-]+', '_', str(bg_key))}{Path(bg_src).suffix}"
            bg_dst = public_dir / bg_name
            if not bg_dst.exists() or bg_dst.stat().st_size != Path(bg_src).stat().st_size:
                shutil.copy2(bg_src, bg_dst)
            bg_rel = f"{rel_prefix}/{bg_name}"
        show_notebook_insert = (
            (not is_sleeping)
            and (not is_walking)
            and len(vis_actors) == 1
            and any(k in action_text.lower() for k in ("menggambar", "menorehkan", "menuliskan"))
        )

        # Cek apakah tokoh menggendong ransel/tas pada scene ini (universal untuk cerita apapun)
        props_in_scene = {str(p).lower() for p in (sc.get("props") or [])}
        has_bag_prop = any(
            any(tok in p for tok in ("ransel", "tas", "backpack", "bag"))
            for p in props_in_scene
        )
        wearing_backpack = (
            has_bag_prop
            and any(k in combined for k in ("menggendong", "berjalan", "menuju", "membawa tas", "membawa ransel"))
        )

        actors_out = []
        for idx_a, act in enumerate(vis_actors):
            aid = act["asset_id"]
            cid = aid.split(":")[1] if ":" in aid else aid
            pose = _infer_actor_pose(
                action_text,
                str(act.get("expression") or ""),
                is_seated_desk,
                is_walking,
                is_sleeping,
                is_primary=(idx_a == 0),
            )
            actors_out.append({
                "asset_id": aid,
                "character_id": cid,
                "name": char_names.get(cid, cid),
                "spec": actor_specs_by_asset[aid],
                "x": float(act.get("x", 0.5)),
                "y": float(act.get("y", 0.65)),
                "scale": float(act.get("scale", 0.85)),
                "facing": "left" if act.get("facing") == "left" else "right",
                "expression": str(act.get("expression") or ""),
                "pose": pose,
                "has_backpack": bool(wearing_backpack and idx_a == 0),
            })

        props_out = []
        for prop in visual.get("props", []):
            paid = prop["asset_id"]
            psrc = saved_assets.get(paid)
            prel = None
            if psrc and Path(psrc).exists():
                pname = f"prop_{re.sub(r'[^a-zA-Z0-9_-]+', '_', paid)}{Path(psrc).suffix}"
                pdst = public_dir / pname
                if not pdst.exists():
                    shutil.copy2(psrc, pdst)
                prel = f"{rel_prefix}/{pname}"
            props_out.append({
                "asset_id": paid,
                "name": paid.split(":", 1)[-1],
                "file": prel,
                "x": float(prop.get("x", 0.5)),
                "y": float(prop.get("y", 0.68)),
                "scale": float(prop.get("scale", 0.25)),
            })

        lighting_mode = (visual.get("lighting") or {}).get("mode", "warm")
        if lighting_mode not in ("warm", "day", "night", "dark", "dusk"):
            lighting_mode = "warm"

        cam_motion = ((visual.get("camera") or {}).get("motion") or "push_in")
        if cam_motion not in ("static", "push_in", "pan_left", "pan_right"):
            cam_motion = "push_in"

        shot = visual.get("shot", "medium")
        if shot not in ("wide", "medium", "close_up", "detail"):
            shot = "medium"

        # Kumpulkan keyframe shot Opsi 1 / Wan 2.2 (lewati bila mode toon3d agar bundle ringan & cepat!)
        shots_out = []
        raw_shots = [] if visual_mode == "toon3d" else (storybook_keyframes.get(sc_num) or [])
        if raw_shots:
            # Hitung batas frame per shot: prioritaskan sinkronisasi eksak ke `line_indices` pada timeline audio!
            line_by_idx = {int(ln["index"]): ln for ln in timeline_lines if "index" in ln}
            has_line_sync = (
                len(raw_shots) >= 2
                and all(isinstance(sh.get("line_indices"), list) and len(sh["line_indices"]) > 0 for sh in raw_shots)
                and all(int(sh["line_indices"][0]) in line_by_idx for sh in raw_shots)
            )
            boundaries = [0]
            if has_line_sync:
                for idx_sh in range(len(raw_shots) - 1):
                    prev_last = line_by_idx.get(int(raw_shots[idx_sh]["line_indices"][-1]))
                    next_first = line_by_idx.get(int(raw_shots[idx_sh + 1]["line_indices"][0]))
                    if prev_last and next_first:
                        cut_sec = 0.5 * (float(prev_last["end"]) + float(next_first["start"]))
                    elif next_first:
                        cut_sec = float(next_first["start"])
                    else:
                        cut_sec = total_duration * ((idx_sh + 1) / len(raw_shots))
                    cut_f = int(round(cut_sec * FPS))
                    min_f = boundaries[-1] + 24
                    max_f = max(min_f, duration_frames - 24 * (len(raw_shots) - 1 - idx_sh))
                    boundaries.append(max(min_f, min(max_f, cut_f)))
                boundaries.append(duration_frames)
            else:
                total_w = sum(max(0.1, float(sh.get("weight_share", 1.0))) for sh in raw_shots)
                cur_f = 0
                for idx_sh, sh in enumerate(raw_shots[:-1]):
                    share = max(0.1, float(sh.get("weight_share", 1.0))) / total_w
                    dur_f = max(24, int(round(duration_frames * share)))
                    cur_f = min(duration_frames - 24 * (len(raw_shots) - 1 - idx_sh), cur_f + dur_f)
                    boundaries.append(max(boundaries[-1] + 24, cur_f))
                boundaries.append(duration_frames)

            for idx_sh, sh in enumerate(raw_shots):
                src_img = Path(sh["abs_path"])
                sh_tag = hashlib.sha1(f"{src_img.stat().st_size}:{src_img.name}".encode("utf-8")).hexdigest()[:8]
                pub_shot_name = f"shot_{re.sub(r'[^a-zA-Z0-9_-]+', '_', sh['shot_id'])}_{sh_tag}{src_img.suffix}"
                pub_shot_dst = public_dir / pub_shot_name
                if not pub_shot_dst.exists():
                    shutil.copy2(src_img, pub_shot_dst)

                video_rel = None
                if sh.get("video_abs_path"):
                    src_vid = Path(sh["video_abs_path"])
                    if src_vid.exists() and src_vid.stat().st_size > 10_000:
                        v_tag = hashlib.sha1(f"{src_vid.stat().st_size}:{src_vid.name}".encode("utf-8")).hexdigest()[:8]
                        pub_vid_name = f"vid_{re.sub(r'[^a-zA-Z0-9_-]+', '_', sh['shot_id'])}_{v_tag}{src_vid.suffix}"
                        pub_vid_dst = public_dir / pub_vid_name
                        if not pub_vid_dst.exists():
                            shutil.copy2(src_vid, pub_vid_dst)
                        video_rel = f"{rel_prefix}/{pub_vid_name}"

                start_f = boundaries[idx_sh]
                dur_f = max(15, boundaries[idx_sh + 1] - start_f)
                cam_preset = sh.get("camera_preset", "slow_push_in")
                if cam_preset not in ("slow_push_in", "slow_pull_out", "pan_right", "pan_left", "gentle_drift"):
                    cam_preset = "slow_push_in"
                shots_out.append({
                    "shot_id": sh["shot_id"],
                    "file": f"{rel_prefix}/{pub_shot_name}",
                    "video_file": video_rel,
                    "start_frame": start_f,
                    "duration_frames": dur_f,
                    "camera_preset": cam_preset,
                    "framing": str(sh.get("framing") or ""),
                })

        atmosphere = detect_atmosphere(sc, bible)

        scene_bundles.append({
            "id": sc_num,
            "beat_id": str(sc.get("beat_id") or f"beat_{sc_num}"),
            "location_id": str(sc.get("location") or ""),
            "time_label": str(sc.get("time_label") or ""),
            "action": action_text,
            "shot": shot,
            "camera_motion": cam_motion,
            "lighting_mode": lighting_mode,
            "atmosphere": atmosphere,
            "is_indoor": is_indoor,
            "is_seated_desk": is_seated_desk,
            "show_notebook_insert": show_notebook_insert,
            "is_walking": is_walking,
            "is_sleeping": is_sleeping,
            "background_file": bg_rel,
            "background_is_interior": background_is_interior,
            "shots": shots_out,
            "audio_file": f"{rel_prefix}/{pub_audio_name}",
            "duration_sec": round(total_duration, 3),
            "duration_frames": duration_frames,
            "rms": rms_values,
            "actors": actors_out,
            "props": props_out,
            "lines": timeline_lines,
            "subtitles": subtitle_cues,
        })

    # Siapkan BGM instrumental hangat kontinu lintas-scene
    bgm_rel = None
    if include_bgm and scene_bundles:
        try:
            tf_int = max(0, min(12, int(transition_frames)))
            total_frames_all = sum(sc["duration_frames"] for sc in scene_bundles) - max(0, len(scene_bundles) - 1) * tf_int
            total_video_sec = max(5.0, total_frames_all / FPS + 1.0)
            bgm_mood = infer_story_bgm_mood(bible)
            bgm_wav = OUTPUT_DIR / video_id / "audio" / f"bgm_{bgm_mood}.wav"
            ensure_bgm_wav(bgm_mood, total_video_sec, bgm_wav)
            bgm_stat = bgm_wav.stat()
            bgm_tag = hashlib.sha1(f"{bgm_stat.st_size}:{bgm_mood}:{int(total_video_sec)}".encode("utf-8")).hexdigest()[:8]
            for old_bgm in public_dir.glob("bgm_*.wav"):
                if old_bgm.name != f"bgm_{bgm_mood}_{bgm_tag}.wav":
                    old_bgm.unlink(missing_ok=True)
            pub_bgm_name = f"bgm_{bgm_mood}_{bgm_tag}.wav"
            shutil.copy2(bgm_wav, public_dir / pub_bgm_name)
            bgm_rel = f"{rel_prefix}/{pub_bgm_name}"
        except Exception as exc:
            print(f"Catatan BGM dilewati: {exc}", flush=True)

    if visual_mode in ("toon3d", "storybook", "rig"):
        render_mode = visual_mode
    else:
        render_mode = "storybook" if any(sc.get("shots") for sc in scene_bundles) else "toon3d"

    bundle = {
        "video_id": video_id,
        "title": str(bible.get("title") or video.get("idea") or video_id),
        "fps": FPS,
        "transition_frames": int(transition_frames),
        "render_mode": render_mode,
        "bgm_file": bgm_rel,
        "scenes": scene_bundles,
    }

    bundle_path = OUTPUT_DIR / video_id / "remotion_bundle.json"
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    bundle_path.write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    # Simpan juga salinan default untuk Remotion Studio preview
    bundle_json = json.dumps(bundle, ensure_ascii=False, indent=2)
    (public_dir / "bundle.json").write_text(bundle_json, encoding="utf-8")
    latest_path = RENDERER_DIR / "public" / "latest_bundle.json"
    latest_path.parent.mkdir(parents=True, exist_ok=True)
    latest_path.write_text(bundle_json, encoding="utf-8")
    return bundle_path, bundle


def remotion_available():
    return (RENDERER_DIR / "package.json").exists() and (RENDERER_DIR / "node_modules").exists()


def render_with_remotion(
    video_id,
    output_mp4,
    *,
    scenes_limit=None,
    crf=20,
    timeout=1800,
    reuse_existing_audio=False,
    include_bgm=True,
    include_sfx=True,
    visual_mode="toon3d",
):
    """Ekspor bundle lalu jalankan npx remotion render StoryVideo -> output_mp4."""
    if not remotion_available():
        raise RuntimeError(
            f"Remotion renderer belum terpasang di {RENDERER_DIR}. "
            "Jalankan npm install di folder renderer."
        )
    bundle_path, bundle = export_remotion_bundle(
        video_id,
        scenes_limit=scenes_limit,
        reuse_existing_audio=reuse_existing_audio,
        include_bgm=include_bgm,
        include_sfx=include_sfx,
        visual_mode=visual_mode,
    )
    out_path = Path(output_mp4).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    npx = shutil.which("npx.cmd") or shutil.which("npx") or "npx"
    cmd = [
        npx,
        "remotion",
        "render",
        "StoryVideo",
        str(out_path),
        f"--props={bundle_path.resolve()}",
        f"--crf={int(crf)}",
        "--overwrite",
    ]
    if bundle.get("render_mode") == "toon3d":
        cmd.append("--gl=angle")
    print(
        f"Menjalankan Remotion render ({len(bundle['scenes'])} scene, mode={bundle.get('render_mode')}) -> {out_path}...",
        flush=True,
    )
    result = subprocess.run(
        cmd,
        cwd=str(RENDERER_DIR),
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Remotion render gagal dengan exit code {result.returncode}.")
    return out_path, bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID pekerjaan (misal 2026-w47-03)")
    parser.add_argument("--scenes", type=int, help="Batasi jumlah scene (misal 3 untuk uji cepat)")
    parser.add_argument(
        "--visual-mode",
        choices=("toon3d", "storybook", "rig", "auto"),
        default="toon3d",
        help="Gaya visual Remotion (default: toon3d gaya 3D Diorama Cel-Shaded)",
    )
    parser.add_argument("--export-only", action="store_true", help="Hanya ekspor JSON & aset tanpa render MP4")
    parser.add_argument("--reuse-audio", action="store_true", help="Pakai ulang cache suara lokal tanpa menghubungi Edge TTS")
    parser.add_argument("--no-bgm", action="store_true", help="Nonaktifkan musik latar (BGM)")
    parser.add_argument("--no-sfx", action="store_true", help="Nonaktifkan efek suara latar (SFX)")
    parser.add_argument("--out", help="Path output MP4 (default output/<id>/final_remotion.mp4)")
    parser.add_argument("--crf", type=int, default=20)
    args = parser.parse_args()

    try:
        if args.export_only:
            path, bundle = export_remotion_bundle(
                args.id,
                scenes_limit=args.scenes,
                reuse_existing_audio=args.reuse_audio,
                include_bgm=not args.no_bgm,
                include_sfx=not args.no_sfx,
                visual_mode=args.visual_mode,
            )
            print(f"BUNDLE SIAP ({len(bundle['scenes'])} scene, mode={bundle.get('render_mode')}): {path}")
        else:
            target = args.out or (
                OUTPUT_DIR / args.id / (f"preview_{args.scenes}scenes_remotion.mp4" if args.scenes else "final_remotion.mp4")
            )
            out_mp4, bundle = render_with_remotion(
                args.id,
                target,
                scenes_limit=args.scenes,
                crf=args.crf,
                reuse_existing_audio=args.reuse_audio,
                include_bgm=not args.no_bgm,
                include_sfx=not args.no_sfx,
                visual_mode=args.visual_mode,
            )
            print(f"REMOTION SELESAI ({len(bundle['scenes'])} scene, mode={bundle.get('render_mode')}): {out_mp4}")
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"GAGAL: {exc}\n")


if __name__ == "__main__":
    main()
