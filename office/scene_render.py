"""Render 1 scene storyboard v3 menjadi klip MP4 sinematik Multi-POV (1080x1920, 30fps).

Peningkatan v2 (Storytelling & Multi-POV):
- Tidak langsung berdiri kaku & bicara: scene dibuka dengan jeda aksi visual dulu.
- Multi-POV otomatis per scene (Establishing -> Detail/Insert Cut-In -> Close-Up Emosional)
  sehingga kamera berpindah sudut pandang seperti animasi cerita sungguhan.
- Animasi sendi halus per frame (tangan menggambar/gestur, kepala menunduk lalu menengadah,
  lirikan mata, sorot mata berbinar, kedip natural, dan lip-sync dari amplitudo audio nyata).
- Staging dinamis (misal meja belajar kayu di foreground bila adegan duduk/meja, dan
  insert shot buku terbuka dengan animasi coretan/sketsa progresif sesuai isi adegan).
- Mendukung audio Edge TTS maupun file audio eksternal (--audio, misal dari ElevenLabs).
"""
import argparse
import hashlib
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from . import db, gemini_tts
from .actor_rig import OUTLINE, infer_actor_spec, render_actor
from .asset_cutout import latest_proof
from .config import OUTPUT_DIR

WIDTH = 1080
HEIGHT = 1920
FPS = 30
SUBTITLE_Y = 1650


def _run(args, timeout=120):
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


def _find_edge_tts():
    found = shutil.which("edge-tts")
    if found:
        return [found]
    scripts = Path(sys.executable).parent / "Scripts" / "edge-tts.exe"
    if scripts.exists():
        return [str(scripts)]
    return [sys.executable, "-m", "edge_tts"]


def _probe_duration(path):
    out = _run([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ], timeout=30)
    seconds = float(out.strip())
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f"Durasi audio tidak valid: {path}")
    return seconds


def _load_font(size, bold=False):
    candidates = (
        [
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\calibrib.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\calibri.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _parse_signed_int(value, suffix):
    m = re.match(r"^\s*([+-]?\d+)", str(value or "0"))
    return int(m.group(1)) if m else 0


def _detect_line_emotion(text, mood_hint=""):
    """Deteksi emosi baris dialog/narasi untuk mengatur intonasi TTS secara universal."""
    low = (text or "").lower()
    hint = (mood_hint or "").lower()

    if any(k in low for k in ("tertidur", "keletihan", "tengah malam", "tidur lelap", "menghentikan latihan")):
        return "sleepy"
    if any(k in low for k in (
        "maaf", "rendah", "gagal", "sedih", "kecewa", "menangis", "ragu",
        "lelah", "letih", "sulit", "berat", "khawatir", "cemas", "murung",
        "belum bisa", "tidak mampu", "menyesal",
    )):
        return "sad"
    if any(k in low for k in (
        "berhasil", "lulus", "bangga", "bahagia", "senang", "gembira",
        "juara", "hebat", "syukur", "terima kasih",
    )) or "!" in text:
        return "excited"
    if any(k in low for k in (
        "berjanji", "sungguh-sungguh", "pasti bisa", "pantang menyerah",
        "tidak pernah surut", "gigih", "semangat", "membahagiakan",
    )):
        return "determined"
    if any(k in low for k in ("tidak apa-apa", "kasih", "hangat", "menenangkan", "tulus")):
        return "warm"

    if any(k in hint for k in ("tidur", "tertidur", "lelap")):
        return "sleepy"
    if any(k in hint for k in ("sedih", "lesu", "kecewa", "ragu")):
        return "sad"
    if any(k in hint for k in ("senang", "bahagia", "gembira", "bangga")):
        return "excited"
    return "neutral"


def _apply_emotional_prosody(base_cfg, text, mood_hint=""):
    """Modulasi rate, pitch, dan jeda sesuai emosi baris agar intonasi tidak datar."""
    emotion = _detect_line_emotion(text, mood_hint)
    rate_val = _parse_signed_int(base_cfg.get("rate", "+0%"), "%")
    pitch_val = _parse_signed_int(base_cfg.get("pitch", "+0Hz"), "Hz")
    extra_gap = 0.0

    if emotion == "sad":
        rate_val -= 11
        pitch_val -= 4
        extra_gap = 0.28
    elif emotion == "sleepy":
        rate_val -= 14
        pitch_val -= 5
        extra_gap = 0.35
    elif emotion == "excited":
        rate_val += 5
        pitch_val += 5
        extra_gap = 0.05
    elif emotion == "determined":
        rate_val += 2
        pitch_val += 2
        extra_gap = 0.12
    elif emotion == "warm":
        rate_val -= 5
        pitch_val += 1
        extra_gap = 0.18

    rate_val = max(-22, min(14, rate_val))
    pitch_val = max(-14, min(18, pitch_val))
    cfg = {
        "voice": base_cfg["voice"],
        "rate": f"{rate_val:+d}%",
        "pitch": f"{pitch_val:+d}Hz",
    }
    return cfg, emotion, extra_gap


def _voice_for_speaker(speaker_id, actor_specs):
    if not speaker_id:
        return {"voice": "id-ID-ArdiNeural", "rate": "-4%", "pitch": "-2Hz"}
    spec = actor_specs.get(speaker_id) or {}
    if spec.get("species") == "fish":
        return {"voice": "id-ID-GadisNeural", "rate": "+2%", "pitch": "+8Hz"}
    age = spec.get("age", "adult")
    is_female = spec.get("is_female", False)
    if is_female:
        if age == "elder":
            return {"voice": "id-ID-GadisNeural", "rate": "-8%", "pitch": "-6Hz"}
        return {"voice": "id-ID-GadisNeural", "rate": "-2%", "pitch": "+0Hz"}
    if age == "child":
        return {"voice": "id-ID-ArdiNeural", "rate": "+2%", "pitch": "+16Hz"}
    if age == "elder":
        return {"voice": "id-ID-ArdiNeural", "rate": "-8%", "pitch": "-8Hz"}
    return {"voice": "id-ID-ArdiNeural", "rate": "-3%", "pitch": "-4Hz"}


def _parse_srt(srt_path):
    content = srt_path.read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\r?\n\r?\n+", content.strip())
    entries = []
    time_re = re.compile(
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
    )
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        match = None
        text_idx = 0
        for idx, line in enumerate(lines):
            m = time_re.search(line)
            if m:
                match = m
                text_idx = idx + 1
                break
        if not match or text_idx >= len(lines):
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(g) for g in match.groups())
        t0 = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
        t1 = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
        text = " ".join(lines[text_idx:]).strip()
        if text:
            entries.append((t0, t1, text))
    return entries


def _prepare_audio_timeline(
    lines,
    actor_specs,
    char_names,
    audio_dir,
    external_audio=None,
    lead_in=2.4,
    mood_hint="",
    reuse_existing_audio=False,
    base_actor_specs=None,
):
    """Bangun audio WAV 48kHz + timeline dialog/subtitle dengan intonasi emosional."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    gap = 0.40
    tail_out = 0.85
    wav_out = audio_dir / "scene_audio.wav"

    if external_audio:
        ext = Path(external_audio)
        if not ext.exists():
            raise ValueError(f"Berkas audio eksternal tidak ditemukan: {ext}")
        dur = _probe_duration(ext)
        total_duration = lead_in + dur + tail_out
        delay_ms = int(round(lead_in * 1000))
        _run([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={total_duration:.3f}",
            "-i", str(ext),
            "-filter_complex",
            f"[1:a]aresample=48000,adelay={delay_ms}|{delay_ms}[a1];"
            "[0:a][a1]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]",
            "-map", "[out]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(wav_out),
        ], timeout=90)

        non_empty = [ln for ln in lines if (ln.get("text") or "").strip()]
        total_words = sum(max(1, len(ln["text"].split())) for ln in non_empty) or 1
        timeline_lines = []
        subtitle_cues = []
        cur = lead_in
        for idx, ln in enumerate(non_empty, start=1):
            w_share = dur * (max(1, len(ln["text"].split())) / total_words)
            speaker = ln.get("speaker")
            label = char_names.get(speaker, "") if speaker else ""
            timeline_lines.append({
                "index": idx, "speaker": speaker, "speaker_label": label,
                "text": ln["text"].strip(), "start": cur, "end": cur + w_share,
            })
            subtitle_cues.append({
                "start": cur, "end": cur + w_share,
                "speaker_label": label, "text": ln["text"].strip(),
            })
            cur += w_share
        return wav_out, total_duration, timeline_lines, subtitle_cues

    tts_cmd = _find_edge_tts()
    use_gemini = gemini_tts.configured()
    segments = []
    timeline_lines = []
    subtitle_cues = []
    cursor = lead_in

    for idx, line in enumerate(lines, start=1):
        speaker = line.get("speaker")
        text = (line.get("text") or "").strip()
        if not text:
            continue
        base_cfg = _voice_for_speaker(speaker, base_actor_specs or actor_specs)
        voice_cfg, line_emotion, extra_gap = _apply_emotional_prosody(base_cfg, text, mood_hint)
        media_path = None
        srt_path = None

        # 1. Prioritaskan Gemini 3.8 Flash TTS bila GEMINI_API_KEY aktif (jauh lebih natural & ekspresif!)
        if use_gemini:
            gem_voice = gemini_tts.voice_for_speaker(
                speaker,
                actor_specs,
                base_actor_specs=base_actor_specs,
            )
            gem_style = gemini_tts.style_for_emotion(
                line_emotion,
                is_narrator=not speaker,
                spec=(actor_specs or {}).get(speaker),
            )
            gkey = hashlib.sha256(
                json.dumps(
                    {"provider": "gemini", "text": text, "voice": gem_voice, "style": gem_style},
                    ensure_ascii=False,
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest()[:16]
            gem_wav = audio_dir / f"line_{idx:02d}_gemini_{gkey}.wav"
            if gem_wav.exists() and gem_wav.stat().st_size > 1024:
                media_path = gem_wav
            else:
                existing_gem = sorted(
                    (
                        p for p in audio_dir.glob(f"line_{idx:02d}_gemini_*.wav")
                        if not p.name.endswith(".part") and p.stat().st_size > 1024
                    ),
                    key=lambda p: p.stat().st_mtime,
                )
                if reuse_existing_audio and existing_gem:
                    media_path = existing_gem[-1]
                else:
                    print(
                        f"Membuat suara Gemini TTS baris {idx} ({speaker or 'narator'}, "
                        f"suara={gem_voice}, emosi={line_emotion})...",
                        flush=True,
                    )
                    try:
                        media_path = gemini_tts.synthesize_wav(
                            text,
                            gem_wav,
                            voice=gem_voice,
                            style=gem_style,
                        )
                    except Exception as exc:
                        print(f"  [Fallback Edge TTS] Gemini TTS dilewati: {exc}", flush=True)
                        media_path = None

        # 2. Fallback Edge TTS bila GEMINI_API_KEY tidak diset atau Gemini sedang offline/limit
        if media_path is None:
            key = hashlib.sha256(
                json.dumps({"text": text, **voice_cfg}, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest()[:16]
            mp3_path = audio_dir / f"line_{idx:02d}_{key}.mp3"
            srt_path = audio_dir / f"line_{idx:02d}_{key}.srt"

            if not (mp3_path.exists() and srt_path.exists()):
                for stale_part in audio_dir.glob(f"line_{idx:02d}_*.part.*"):
                    stale_part.unlink(missing_ok=True)
                legacy = sorted(
                    (
                        p for p in audio_dir.glob(f"line_{idx:02d}_*.mp3")
                        if not p.name.endswith(".part.mp3") and p.stat().st_size > 0
                    ),
                    key=lambda p: p.stat().st_mtime,
                )
                if reuse_existing_audio and legacy:
                    mp3_path = legacy[-1]
                    srt_path = mp3_path.with_suffix(".srt")
                else:
                    part_mp3 = mp3_path.with_suffix(".part.mp3")
                    part_srt = srt_path.with_suffix(".part.srt")
                    print(
                        f"Membuat suara baris {idx} ({speaker or 'narator'}, emosi={line_emotion}, "
                        f"rate={voice_cfg['rate']}, pitch={voice_cfg['pitch']})...",
                        flush=True,
                    )
                    try:
                        _run(
                            tts_cmd
                            + [
                                "--voice", voice_cfg["voice"],
                                f"--rate={voice_cfg['rate']}",
                                f"--pitch={voice_cfg['pitch']}",
                                "--text", text,
                                "--write-media", str(part_mp3),
                                "--write-subtitles", str(part_srt),
                            ],
                            timeout=45,
                        )
                        part_mp3.replace(mp3_path)
                        part_srt.replace(srt_path)
                    except (RuntimeError, subprocess.TimeoutExpired):
                        part_mp3.unlink(missing_ok=True)
                        part_srt.unlink(missing_ok=True)
                        if legacy:
                            mp3_path = legacy[-1]
                            srt_path = mp3_path.with_suffix(".srt")
                            print(f"  [Offline fallback] Memakai cache suara terbaru: {mp3_path.name}", flush=True)
                        else:
                            raise
            media_path = mp3_path

        dur = _probe_duration(media_path)
        start_t = cursor
        end_t = cursor + dur
        speaker_label = char_names.get(speaker, "") if speaker else ""

        timeline_lines.append({
            "index": idx,
            "speaker": speaker,
            "speaker_label": speaker_label,
            "text": text,
            "emotion": line_emotion,
            "start": start_t,
            "end": end_t,
        })

        parsed = _parse_srt(srt_path) if (srt_path and srt_path.exists()) else []
        if parsed:
            for s0, s1, stext in parsed:
                subtitle_cues.append({
                    "start": start_t + s0,
                    "end": min(end_t + 0.15, start_t + s1),
                    "speaker_label": speaker_label,
                    "text": stext,
                })
        else:
            subtitle_cues.append({
                "start": start_t,
                "end": end_t,
                "speaker_label": speaker_label,
                "text": text,
            })

        segments.append((start_t, media_path))
        cursor = end_t + gap + extra_gap

    total_duration = max(5.0, (cursor - gap if segments else lead_in + 2.0) + tail_out)

    if not segments:
        _run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-t", f"{total_duration:.3f}", str(wav_out),
        ])
        return wav_out, total_duration, timeline_lines, subtitle_cues

    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={total_duration:.3f}"]
    filters = []
    mix_inputs = ["[0:a]"]
    for i, (offset_sec, mp3_path) in enumerate(segments, start=1):
        cmd.extend(["-i", str(mp3_path)])
        delay_ms = int(round(offset_sec * 1000))
        filters.append(f"[{i}:a]aresample=48000,adelay={delay_ms}|{delay_ms}[a{i}]")
        mix_inputs.append(f"[a{i}]")
    filters.append(
        "".join(mix_inputs)
        + f"amix=inputs={len(mix_inputs)}:duration=first:normalize=0,alimiter=limit=0.95[out]"
    )
    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[out]",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(wav_out),
    ])
    _run(cmd, timeout=90)
    return wav_out, total_duration, timeline_lines, subtitle_cues


def _audio_rms_per_frame(wav_path, total_frames, fps):
    with wave.open(str(wav_path), "rb") as wf:
        rate = wf.getframerate()
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sampwidth != 2:
        return [0.0] * total_frames

    total_samples = len(raw) // (2 * channels)
    step_samples = max(1, int(rate / fps))
    values = []
    for frame_idx in range(total_frames):
        s0 = frame_idx * step_samples
        s1 = min(total_samples, s0 + step_samples)
        if s0 >= total_samples or s1 <= s0:
            values.append(0.0)
            continue
        chunk = raw[s0 * 2 * channels : s1 * 2 * channels]
        stride = 2 * channels * 8
        sq_sum = 0.0
        count = 0
        for pos in range(0, len(chunk) - 1, stride):
            sample = struct.unpack_from("<h", chunk, pos)[0] / 32768.0
            sq_sum += sample * sample
            count += 1
        values.append(math.sqrt(sq_sum / max(1, count)))
    return values


def _discover_saved_assets(video_id, video):
    """Cari gambar lokasi (locations/ & asset-proof/) serta properti transparan tersimpan."""
    paths = {}
    try:
        proof_folder, proof = latest_proof(video_id, video)
    except ValueError:
        proof_folder, proof = None, None

    if proof_folder and proof:
        for item in proof.get("assets", []):
            p = proof_folder / item["file"]
            if p.exists():
                paths[item["asset_id"]] = p

        cutout_candidates = sorted(
            proof_folder.glob("cutouts-*/manifest.json"),
            key=lambda x: x.stat().st_mtime_ns,
            reverse=True,
        )
        if cutout_candidates:
            cdir = cutout_candidates[0].parent
            cman = json.loads(cutout_candidates[0].read_text(encoding="utf-8"))
            for item in cman.get("assets", []):
                if item.get("kind") == "prop":
                    single_p = cdir / "single-v1" / item["file"]
                    cut_p = cdir / item["file"]
                    if single_p.exists():
                        paths[item["asset_id"]] = single_p
                    elif cut_p.exists():
                        paths[item["asset_id"]] = cut_p

    # Utamakan latar lokasi resmi dari output/<video_id>/locations/manifest.json
    loc_dir = OUTPUT_DIR / video_id / "locations"
    loc_manifest = loc_dir / "manifest.json"
    if loc_manifest.exists():
        try:
            lman = json.loads(loc_manifest.read_text(encoding="utf-8"))
            for item in lman.get("assets", []):
                raw = Path(item["file"])
                candidate = raw if raw.is_absolute() else (loc_dir / raw)
                if candidate.exists():
                    paths[item["asset_id"]] = candidate
        except (OSError, ValueError, KeyError):
            pass
    return paths


def _paste_rgba(canvas, overlay, x, y):
    cw, ch = canvas.size
    ow, oh = overlay.size
    src_x0 = max(0, -x)
    src_y0 = max(0, -y)
    dst_x0 = max(0, x)
    dst_y0 = max(0, y)
    copy_w = min(ow - src_x0, cw - dst_x0)
    copy_h = min(oh - src_y0, ch - dst_y0)
    if copy_w <= 0 or copy_h <= 0:
        return
    region = overlay.crop((src_x0, src_y0, src_x0 + copy_w, src_y0 + copy_h))
    canvas.alpha_composite(region, (dst_x0, dst_y0))


def _cover_resize(image, target_w, target_h):
    src_w, src_h = image.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(round(src_w * scale))
    new_h = int(round(src_h * scale))
    resized = image.resize((new_w, new_h), Image.Resampling.LANCZOS)
    x0 = (new_w - target_w) // 2
    y0 = (new_h - target_h) // 2
    return resized.crop((x0, y0, x0 + target_w, y0 + target_h))


def _fallback_background(lighting_mode, w, h, indoor=False):
    palettes = {
        "warm": ((236, 198, 152), (168, 118, 78)) if indoor else ((248, 224, 186), (206, 152, 108)),
        "day": ((228, 236, 240), (192, 174, 146)) if indoor else ((206, 232, 246), (236, 222, 194)),
        "dusk": ((224, 166, 138), (110, 88, 120)),
        "night": ((40, 50, 74), (22, 26, 42)),
        "dark": ((36, 32, 40), (18, 16, 22)),
    }
    top, bot = palettes.get(lighting_mode, palettes["warm"])
    bg = Image.new("RGB", (w, h), top)
    draw = ImageDraw.Draw(bg)
    for y in range(h):
        t = y / max(1, h - 1)
        color = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (w, y)], fill=color)

    if indoor:
        for plank_y in range(0, h, 92):
            draw.line([(0, plank_y), (w, plank_y)], fill=(122, 82, 54), width=3)
        wx0, wy0, wx1, wy1 = int(w * 0.56), int(h * 0.14), int(w * 0.90), int(h * 0.44)
        win_col = (255, 226, 164) if lighting_mode in ("warm", "day", "dusk") else (48, 66, 108)
        draw.rounded_rectangle((wx0, wy0, wx1, wy1), radius=14, fill=win_col, outline=(96, 62, 42), width=14)
        draw.line([(int((wx0 + wx1) / 2), wy0), (int((wx0 + wx1) / 2), wy1)], fill=(96, 62, 42), width=10)
        draw.line([(wx0, int((wy0 + wy1) / 2)), (wx1, int((wy0 + wy1) / 2))], fill=(96, 62, 42), width=10)
    else:
        floor_y = int(h * 0.72)
        draw.rectangle((0, floor_y, w, h), fill=(158, 122, 92))
    return bg.convert("RGBA")


def _prepare_background(bg_path, lighting_mode, w, h, indoor=False, blur=1.5):
    if indoor:
        bg = _fallback_background(lighting_mode, w, h, indoor=True)
        if bg_path and bg_path.exists():
            with Image.open(bg_path) as im:
                tex = _cover_resize(im.convert("RGBA"), w, h).filter(ImageFilter.GaussianBlur(18))
            bg = Image.blend(bg, tex, 0.28)
    elif bg_path and bg_path.exists():
        with Image.open(bg_path) as im:
            bg = _cover_resize(im.convert("RGBA"), w, h)
    else:
        bg = _fallback_background(lighting_mode, w, h, indoor=False)

    if blur > 0:
        bg = bg.filter(ImageFilter.GaussianBlur(blur))

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    if lighting_mode == "warm":
        odraw.polygon(
            [(int(w * 0.52), int(h * 0.12)), (w, int(h * 0.10)), (int(w * 0.65), int(h * 0.85)), (int(w * 0.08), int(h * 0.76))],
            fill=(255, 214, 134, 48),
        )
        overlay = overlay.filter(ImageFilter.GaussianBlur(55))
        bg = Image.alpha_composite(bg, overlay)
    elif lighting_mode in ("night", "dark"):
        tint = Image.new("RGBA", (w, h), (18, 26, 52, 115 if lighting_mode == "night" else 145))
        bg = Image.alpha_composite(bg, tint)
        odraw.ellipse((int(w * 0.15), int(h * 0.38), int(w * 0.85), int(h * 0.82)), fill=(255, 186, 86, 75))
        overlay = overlay.filter(ImageFilter.GaussianBlur(85))
        bg = Image.alpha_composite(bg, overlay)
    elif lighting_mode == "dusk":
        tint = Image.new("RGBA", (w, h), (182, 108, 96, 48))
        bg = Image.alpha_composite(bg, tint)

    vig = Image.new("L", (w, h), 0)
    vdraw = ImageDraw.Draw(vig)
    vdraw.rectangle((0, 0, w, h), fill=95)
    vdraw.ellipse((int(w * 0.04), int(h * 0.05), int(w * 0.96), int(h * 0.92)), fill=0)
    vig = vig.filter(ImageFilter.GaussianBlur(90))
    dark = Image.new("RGBA", (w, h), (32, 22, 18, 125))
    vig_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vig_layer.paste(dark, (0, 0), vig)
    bg = Image.alpha_composite(bg, vig_layer)
    return bg


def _build_desk_foreground(w, h):
    """Bangun meja kayu 2.5D + buku terbuka di foreground agar aktor duduk alami."""
    desk = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(desk)
    top_y = int(h * 0.65)
    lip_y = top_y + 44
    draw.polygon(
        [(0, top_y), (w, top_y), (w, lip_y), (0, lip_y)],
        fill=(182, 130, 86, 255),
        outline=OUTLINE,
    )
    draw.line([(0, top_y), (w, top_y)], fill=OUTLINE, width=6)
    draw.rectangle((0, lip_y, w, h), fill=(138, 94, 58, 255))
    draw.line([(0, lip_y), (w, lip_y)], fill=OUTLINE, width=6)
    for y_off in (16, 86, 175, 280):
        draw.line([(0, top_y + y_off), (w, top_y + y_off)], fill=(116, 78, 48, 120), width=4)

    bx0, by0, bx1, by1 = int(w * 0.42), top_y - 26, int(w * 0.80), top_y + 34
    mid_x = (bx0 + bx1) // 2
    draw.polygon(
        [(bx0, by1), (bx0 + 26, by0), (mid_x, by0 + 8), (mid_x, by1 + 4)],
        fill=(248, 242, 228, 255),
        outline=OUTLINE,
    )
    draw.polygon(
        [(mid_x, by0 + 8), (bx1 - 26, by0), (bx1, by1), (mid_x, by1 + 4)],
        fill=(252, 248, 236, 255),
        outline=OUTLINE,
    )
    draw.line([(mid_x, by0 + 8), (mid_x, by1 + 4)], fill=OUTLINE, width=4)
    return desk


def _build_notebook_base(lighting_mode, w, h):
    """Pre-render meja kayu + buku kosong + glow sekali saja agar 20x lebih cepat."""
    frame = Image.new("RGBA", (w, h), (154, 108, 70, 255))
    draw = ImageDraw.Draw(frame)

    for y in range(0, h, 85):
        draw.line([(0, y), (w, y)], fill=(132, 88, 54, 160), width=5)

    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    px0, py0, px1, py1 = int(w * 0.08), int(h * 0.22), int(w * 0.92), int(h * 0.78)
    sdraw.rounded_rectangle((px0 + 18, py0 + 24, px1 + 18, py1 + 24), radius=26, fill=(44, 28, 18, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    frame = Image.alpha_composite(frame, shadow)

    draw = ImageDraw.Draw(frame)
    draw.rounded_rectangle((px0 - 16, py0 - 14, px1 + 16, py1 + 14), radius=24, fill=(196, 124, 82, 255), outline=OUTLINE, width=6)
    draw.rounded_rectangle((px0, py0, px1, py1), radius=16, fill=(252, 246, 232, 255), outline=OUTLINE, width=5)

    mid_x = (px0 + px1) // 2
    draw.line([(mid_x, py0), (mid_x, py1)], fill=(198, 182, 158, 255), width=6)
    for ly in range(py0 + 75, py1 - 45, 56):
        draw.line([(px0 + 36, ly), (mid_x - 24, ly)], fill=(214, 224, 232, 190), width=2)
        draw.line([(mid_x + 24, ly), (px1 - 36, ly)], fill=(214, 224, 232, 190), width=2)

    if lighting_mode in ("warm", "dusk"):
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glow)
        gdraw.ellipse((int(w * 0.35), -120, int(w * 1.25), int(h * 0.65)), fill=(255, 214, 134, 48))
        glow = glow.filter(ImageFilter.GaussianBlur(65))
        frame = Image.alpha_composite(frame, glow)
    return frame


def _render_notebook_insert_shot(base_notebook, progress, scene_text):
    """POV Shot 2 (Insert Close-Up): Gambar coretan progresif + pensil di atas buku."""
    frame = base_notebook.copy()
    w, h = frame.size
    draw = ImageDraw.Draw(frame)
    px0, py0, px1, py1 = int(w * 0.08), int(h * 0.22), int(w * 0.92), int(h * 0.78)
    mid_x = (px0 + px1) // 2

    low = scene_text.lower()
    is_building_sketch = any(k in low for k in ("gedung", "impian", "menggambar", "kota", "menara"))
    ink = (56, 62, 76, 255)
    pen_tip = (mid_x + 80, py0 + 260)

    if is_building_sketch:
        for i in range(5):
            if progress > i * 0.08:
                frac = min(1.0, (progress - i * 0.08) / 0.14)
                y_ln = py0 + 130 + i * 72
                x_end = int(px0 + 60 + (mid_x - px0 - 120) * frac * (0.85 if i % 2 == 0 else 0.65))
                draw.line([(px0 + 60, y_ln), (x_end, y_ln)], fill=(96, 102, 118, 220), width=6)

        base_y = py1 - 120
        buildings = [
            (mid_x + 60, base_y - 260, mid_x + 150, base_y),
            (mid_x + 165, base_y - 420, mid_x + 285, base_y),
            (mid_x + 300, base_y - 310, mid_x + 390, base_y),
        ]
        draw.line([(mid_x + 38, base_y), (px1 - 38, base_y)], fill=ink, width=6)

        for idx, (bx0, by0, bx1, by1) in enumerate(buildings):
            start_p = 0.10 + idx * 0.24
            local_p = max(0.0, min(1.0, (progress - start_p) / 0.26))
            if local_p <= 0:
                continue
            cur_top = int(by1 - (by1 - by0) * local_p)
            draw.rectangle((bx0, cur_top, bx1, by1), fill=(232, 238, 245, 220), outline=ink, width=6)
            if local_p > 0.45:
                for wy in range(cur_top + 28, by1 - 32, 48):
                    for wx in range(bx0 + 18, bx1 - 24, 34):
                        draw.rectangle((wx, wy, wx + 18, wy + 24), fill=(246, 206, 118, 235), outline=ink, width=2)
            pen_tip = (bx1, cur_top)

        if progress > 0.78:
            sp = min(1.0, (progress - 0.78) / 0.22)
            sx, sy = px1 - 95, py0 + 115
            sr = int(34 * sp)
            draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(248, 198, 92, 240), outline=ink, width=4)
            pen_tip = (sx + sr, sy)
    else:
        for i in range(7):
            start_p = i * 0.12
            local_p = max(0.0, min(1.0, (progress - start_p) / 0.16))
            if local_p <= 0:
                continue
            y_ln = py0 + 120 + i * 95
            x_start = mid_x + 55
            x_end = int(x_start + (px1 - x_start - 65) * local_p)
            draw.line([(x_start, y_ln), (x_end, y_ln)], fill=ink, width=7)
            pen_tip = (x_end, y_ln)

    px, py = pen_tip
    pencil_len = 260
    ang = math.radians(-38 + math.sin(progress * 18) * 3.5)
    p_end = (px + math.cos(ang) * pencil_len, py + math.sin(ang) * pencil_len)
    draw.line([(px, py), p_end], fill=OUTLINE, width=30)
    draw.line([(px, py), p_end], fill=(238, 186, 76, 255), width=20)
    draw.ellipse((px - 7, py - 7, px + 7, py + 7), fill=(48, 44, 46, 255))
    return frame


def _map_expression(text):
    low = (text or "").lower()
    if any(k in low for k in ("senang", "bahagia", "gembira", "senyum", "berbinar", "lega", "haru", "janji")):
        return "happy"
    if any(k in low for k in ("sedih", "ragu", "lesu", "kecewa", "menangis")):
        return "sad"
    if any(k in low for k in ("tidur", "tertidur", "lelap", "lelah")):
        return "sleep"
    if any(k in low for k in ("fokus", "tekad", "konsentrasi", "serius", "tegas", "tenang")):
        return "focused"
    return "normal"


def _wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""
    for word in words:
        trial = (current + " " + word).strip()
        box = draw.textbbox((0, 0), trial, font=font)
        if box[2] - box[0] <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:3]


def _draw_subtitle(frame, cue, font_text, font_name):
    if not cue or not cue.get("text"):
        return frame
    overlay = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    max_w = int(frame.width * 0.80)
    wrapped = _wrap_text(draw, cue["text"], font_text, max_w)
    if not wrapped:
        return frame

    line_heights = []
    line_widths = []
    for ln in wrapped:
        b = draw.textbbox((0, 0), ln, font=font_text)
        line_widths.append(b[2] - b[0])
        line_heights.append(b[3] - b[1])

    pad_x, pad_y = 38, 22
    line_gap = 12
    box_w = min(int(frame.width * 0.88), max(line_widths) + pad_x * 2)
    box_h = sum(line_heights) + line_gap * (len(wrapped) - 1) + pad_y * 2
    x0 = (frame.width - box_w) // 2
    y0 = SUBTITLE_Y - box_h // 2

    draw.rounded_rectangle(
        (x0, y0, x0 + box_w, y0 + box_h),
        radius=26,
        fill=(38, 28, 24, 215),
        outline=(236, 194, 130, 185),
        width=3,
    )

    speaker = cue.get("speaker_label")
    if speaker:
        nb = draw.textbbox((0, 0), speaker, font=font_name)
        nw = (nb[2] - nb[0]) + 36
        nh = (nb[3] - nb[1]) + 18
        nx0 = x0 + 24
        ny0 = y0 - nh - 8
        draw.rounded_rectangle(
            (nx0, ny0, nx0 + nw, ny0 + nh),
            radius=16,
            fill=(232, 162, 88, 250),
            outline=(44, 34, 30, 230),
            width=3,
        )
        draw.text((nx0 + 18, ny0 + 6), speaker, font=font_name, fill=(38, 26, 20, 255))

    ty = y0 + pad_y
    for ln, lw, lh in zip(wrapped, line_widths, line_heights):
        tx = (frame.width - lw) // 2
        draw.text((tx, ty), ln, font=font_text, fill=(252, 246, 236, 255))
        ty += lh + line_gap

    return Image.alpha_composite(frame, overlay)


def _plan_shots(scene, timeline_lines, total_duration):
    """Rencanakan pergantian Multi-POV otomatis berdasarkan isi scene & dialog."""
    scene_text = " ".join([
        str(scene.get("action") or ""),
        str((scene.get("visual") or {}).get("composition") or ""),
        " ".join(str(a.get("description") or "") for a in (scene.get("visual") or {}).get("actions", [])),
    ]).lower()

    has_desk_write = any(k in scene_text for k in ("menggambar", "menulis", "menoreh", "buku catatan", "lembar", "jadwal", "formulir"))
    first_talk = timeline_lines[0]["start"] if timeline_lines else 2.2
    talk_end = timeline_lines[-1]["end"] if timeline_lines else total_duration

    if has_desk_write:
        cut1 = min(max(1.8, first_talk - 0.35), total_duration * 0.34)
        cut2 = min(max(cut1 + 2.2, first_talk + (talk_end - first_talk) * 0.36), total_duration * 0.62)
        return [
            {"kind": "establishing", "start": 0.0, "end": cut1},
            {"kind": "insert_notebook", "start": cut1, "end": cut2},
            {"kind": "closeup", "start": cut2, "end": total_duration},
        ]

    cut1 = min(2.2, total_duration * 0.32)
    cut2 = min(total_duration * 0.65, max(cut1 + 2.0, first_talk + 1.8))
    return [
        {"kind": "establishing", "start": 0.0, "end": cut1},
        {"kind": "medium_alt", "start": cut1, "end": cut2},
        {"kind": "closeup", "start": cut2, "end": total_duration},
    ]


def render_scene_clip(video_id, scene_number=1, external_audio=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError("ID pekerjaan tidak valid.")
    video = db.get_video(video_id)
    if not video:
        raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
    board = video.get("scenes")
    if not isinstance(board, dict) or board.get("schema_version") != 3:
        raise ValueError("Pekerjaan belum memiliki storyboard Bayu versi 3.")

    scenes = board.get("scenes", [])
    scene = next((s for s in scenes if int(s.get("id", 0)) == int(scene_number)), None)
    if scene is None:
        raise ValueError(f"Scene {scene_number} tidak ditemukan pada storyboard.")

    bible = video.get("story_bible") or {}
    script = video.get("script") or {}
    char_defs = {c["id"]: c for c in bible.get("characters", [])}
    char_names = {c["id"]: c.get("name", c["id"]) for c in bible.get("characters", [])}
    state_defs = {st["id"]: st for st in script.get("character_states", [])}

    visual = scene.get("visual") or {}
    scene_actors = [a for a in visual.get("actors", []) if a.get("visible", True)]
    actor_specs_by_asset = {}
    actor_specs_by_char = {}

    for actor in scene_actors:
        aid = actor["asset_id"]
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
        actor_specs_by_asset[aid] = spec
        actor_specs_by_char[cid] = spec

    out_dir = OUTPUT_DIR / video_id / "scene-clips" / f"scene-{int(scene_number):02d}"
    out_dir.mkdir(parents=True, exist_ok=True)

    wav_path, total_duration, timeline_lines, subtitle_cues = _prepare_audio_timeline(
        scene.get("lines") or [],
        actor_specs_by_char,
        char_names,
        out_dir / "audio",
        external_audio=external_audio,
        lead_in=2.4,
    )
    total_frames = int(math.ceil(total_duration * FPS))
    rms_values = _audio_rms_per_frame(wav_path, total_frames, FPS)

    scene_text = " ".join([
        str(scene.get("action") or ""),
        str(visual.get("composition") or ""),
        " ".join(str(a.get("description") or "") for a in visual.get("actions", [])),
    ])
    low_text = scene_text.lower()
    is_seated_desk = any(k in low_text for k in ("meja belajar", "duduk di meja", "meja kelas", "meja kayu"))
    is_indoor = is_seated_desk or any(k in low_text for k in ("dinding kayu", "ruang kelas", "ruang tengah", "dalam rumah", "etalase"))

    saved_assets = _discover_saved_assets(video_id, video)
    bg_asset_id = (scene.get("asset_refs") or {}).get("background")
    lighting_mode = (visual.get("lighting") or {}).get("mode", "warm")

    stage_w, stage_h = int(WIDTH * 1.14), int(HEIGHT * 1.14)
    bg_wide = _prepare_background(saved_assets.get(bg_asset_id), lighting_mode, stage_w, stage_h, indoor=is_indoor, blur=1.4)
    bg_closeup = _prepare_background(saved_assets.get(bg_asset_id), lighting_mode, stage_w, stage_h, indoor=is_indoor, blur=9.5)
    desk_fg = _build_desk_foreground(stage_w, stage_h) if is_seated_desk else None
    notebook_base = _build_notebook_base(lighting_mode, stage_w, stage_h)

    shots = _plan_shots(scene, timeline_lines, total_duration)
    print(
        "Rencana Multi-POV: "
        + " -> ".join(f"{s['kind']} ({s['start']:.1f}-{s['end']:.1f}s)" for s in shots),
        flush=True,
    )

    base_cache = {}
    sized_cache = {}

    def get_rig(aid, actor_w, actor_h, pose, expr, mouth, blink, facing, phase_step, gaze, nod_step, sparkle, seated):
        bkey = (aid, pose, expr, mouth, blink, facing, phase_step, gaze, nod_step, sparkle, seated)
        if bkey not in base_cache:
            img, _ = render_actor(
                actor_specs_by_asset[aid],
                width=520,
                height=840,
                pose=pose,
                expression=expr,
                mouth=mouth,
                blink=blink,
                facing=facing,
                phase=phase_step / 6.0,
                ground_shadow=not seated,
                gaze=gaze,
                head_nod=nod_step / 2.0,
                sparkle=sparkle,
                seated=seated,
                supersample=2,
            )
            base_cache[bkey] = img
        skey = (bkey, actor_w, actor_h)
        if skey not in sized_cache:
            sized_cache[skey] = base_cache[bkey].resize((actor_w, actor_h), Image.Resampling.LANCZOS)
        return sized_cache[skey]

    font_text = _load_font(40, bold=True)
    font_name = _load_font(26, bold=True)
    motes = [
        ((i * 173) % stage_w, (i * 293) % int(stage_h * 0.72), 4 + (i % 5), 0.35 + (i % 4) * 0.12)
        for i in range(18)
    ]

    mp4_out = out_dir / f"scene_{int(scene_number):02d}.mp4"
    print(
        f"Merender {total_frames} frame ({total_duration:.2f} dtk @ {FPS}fps) ke {mp4_out.name}...",
        flush=True,
    )

    ffmpeg_proc = subprocess.Popen(
        [
            "ffmpeg", "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{WIDTH}x{HEIGHT}",
            "-r", str(FPS),
            "-i", "-",
            "-i", str(wav_path),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(mp4_out),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    try:
        for frame_idx in range(total_frames):
            t = frame_idx / FPS
            shot = next((s for s in shots if s["start"] <= t < s["end"]), shots[-1])
            shot_dur = max(0.1, shot["end"] - shot["start"])
            shot_p = max(0.0, min(1.0, (t - shot["start"]) / shot_dur))
            ease = 0.5 - 0.5 * math.cos(shot_p * math.pi)

            active_line = next((ln for ln in timeline_lines if ln["start"] <= t <= ln["end"]), None)
            active_speaker = active_line["speaker"] if active_line else None
            rms = rms_values[frame_idx]

            if frame_idx % 30 == 0:
                print(f"  Frame {frame_idx}/{total_frames} ({shot['kind']})...", flush=True)

            # --- POV 2: Insert Shot Buku Terbuka & Animasi Menggambar ---
            if shot["kind"] == "insert_notebook":
                stage = _render_notebook_insert_shot(notebook_base, shot_p, scene_text)
                zoom = 1.02 + 0.08 * ease
                pan_x = -0.02 + 0.04 * ease
                pan_y = 0.02 - 0.03 * ease
                crop_w = int(round(stage_w / zoom))
                crop_h = int(round(stage_h / zoom))
                cx = int(round(stage_w * (0.5 + pan_x)))
                cy = int(round(stage_h * (0.5 + pan_y)))
                x0 = max(0, min(stage_w - crop_w, cx - crop_w // 2))
                y0 = max(0, min(stage_h - crop_h, cy - crop_h // 2))
                frame = stage.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

            # --- POV 3: Close-Up Emosional (dada ke atas, latar bokeh) ---
            elif shot["kind"] == "closeup":
                stage = bg_closeup.copy()
                focus = next(
                    (a for a in scene_actors if active_speaker and a["asset_id"].split(":")[1] == active_speaker),
                    scene_actors[0] if scene_actors else None,
                )
                if focus:
                    aid = focus["asset_id"]
                    cid = aid.split(":")[1] if ":" in aid else aid
                    actor_h = int(stage_h * 1.18)
                    actor_w = int(actor_h * (420 / 680))
                    is_speaking = active_speaker == cid
                    pose = "promise" if any(k in low_text for k in ("janji", "berbinar", "tekad", "sukses")) else "talk"
                    expr = "normal" if is_speaking else "happy"
                    sparkle = any(k in low_text for k in ("berbinar", "janji", "sukses", "impian", "beasiswa"))
                    if is_speaking:
                        mouth = "open_wide" if rms > 0.085 else ("open_small" if rms > 0.026 else "smile")
                    else:
                        mouth = "smile"
                    blink = (t % 3.1) > 2.96
                    phase_step = int((t * 1.15) * 6) % 6
                    nod_val = (1.0 - min(1.0, shot_p * 2.5)) * 0.50
                    nod_step = 1 if nod_val > 0.25 else 0

                    sprite = get_rig(
                        aid, actor_w, actor_h, pose, expr, mouth, blink,
                        focus.get("facing", "right"), phase_step, "front", nod_step, sparkle, True,
                    )
                    bob_y = int(round(math.sin(t * 2.4) * 5.0))
                    ax = int(stage_w * 0.50 - sprite.width / 2)
                    ay = int(stage_h * 0.14) + bob_y
                    _paste_rgba(stage, sprite, ax, ay)

                zoom = 1.03 + 0.07 * ease
                crop_w = int(round(stage_w / zoom))
                crop_h = int(round(stage_h / zoom))
                x0 = (stage_w - crop_w) // 2
                y0 = max(0, int((stage_h - crop_h) * 0.38))
                frame = stage.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

            # --- POV 1 / Alt: Establishing & Action di panggung penuh ---
            else:
                stage = bg_wide.copy()
                for idx_a, actor in enumerate(scene_actors):
                    aid = actor["asset_id"]
                    cid = aid.split(":")[1] if ":" in aid else aid
                    scale = float(actor.get("scale", 0.78))
                    actor_h = int(stage_h * (0.72 if is_seated_desk else 0.54) * scale)
                    actor_w = int(actor_h * (420 / 680))

                    is_speaking = active_speaker == cid
                    if is_seated_desk and shot["kind"] == "establishing":
                        pose = "write"
                        expr = "focused"
                        gaze = "down"
                        nod_step = 1
                    elif is_speaking:
                        pose = "talk"
                        expr = _map_expression(actor.get("expression"))
                        gaze = "front"
                        nod_step = int(round(math.sin(t * 3.0) * 1.0))
                    else:
                        pose = "idle"
                        expr = _map_expression(actor.get("expression"))
                        gaze = "front"
                        nod_step = 0

                    if is_speaking:
                        mouth = "open_wide" if rms > 0.085 else ("open_small" if rms > 0.026 else "smile")
                    else:
                        mouth = "neutral" if expr == "focused" else "smile"

                    blink = ((t + idx_a * 1.1) % 3.3) > 3.16
                    phase_step = int((t * (1.6 if pose == "write" else 0.9)) * 6) % 6
                    sprite = get_rig(
                        aid, actor_w, actor_h, pose, expr, mouth, blink,
                        actor.get("facing", "right"), phase_step, gaze, nod_step, False, is_seated_desk,
                    )

                    bob_y = int(round(math.sin(t * 2.5 + idx_a) * 4.0))
                    ax = int(stage_w * (0.44 if is_seated_desk and len(scene_actors) == 1 else float(actor.get("x", 0.50))) - sprite.width / 2)
                    ay = int(stage_h * (0.62 if is_seated_desk else float(actor.get("y", 0.64))) - sprite.height * 0.62) + bob_y
                    _paste_rgba(stage, sprite, ax, ay)

                if desk_fg is not None:
                    stage = Image.alpha_composite(stage, desk_fg)

                if lighting_mode in ("warm", "dusk"):
                    p_layer = Image.new("RGBA", (stage_w, stage_h), (0, 0, 0, 0))
                    pdraw = ImageDraw.Draw(p_layer)
                    for mx0, my0, r, spd in motes:
                        mx = (mx0 + t * 20 * spd) % stage_w
                        my = (my0 - t * 14 * spd) % int(stage_h * 0.72)
                        alpha = int(45 + 30 * math.sin(t * 2.2 + mx0))
                        pdraw.ellipse((mx - r, my - r, mx + r, my + r), fill=(255, 232, 178, alpha))
                    stage = Image.alpha_composite(stage, p_layer)

                zoom = (1.00 + 0.08 * ease) if shot["kind"] == "establishing" else (1.06 + 0.06 * ease)
                pan_x = -0.02 + 0.03 * ease if shot["kind"] == "establishing" else 0.03 - 0.04 * ease
                crop_w = int(round(stage_w / zoom))
                crop_h = int(round(stage_h / zoom))
                cx = int(round(stage_w * (0.5 + pan_x)))
                cy = int(round(stage_h * 0.49))
                x0 = max(0, min(stage_w - crop_w, cx - crop_w // 2))
                y0 = max(0, min(stage_h - crop_h, cy - crop_h // 2))
                frame = stage.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)

            active_cue = next((c for c in subtitle_cues if c["start"] <= t <= c["end"]), None)
            if active_cue:
                frame = _draw_subtitle(frame, active_cue, font_text, font_name)

            fade = 1.0
            if t < 0.35:
                fade = t / 0.35
            elif t > total_duration - 0.35:
                fade = max(0.0, (total_duration - t) / 0.35)
            rgb_frame = frame.convert("RGB")
            if fade < 0.99:
                rgb_frame = ImageEnhance.Brightness(rgb_frame).enhance(fade)

            ffmpeg_proc.stdin.write(rgb_frame.tobytes())

        ffmpeg_proc.stdin.close()
        stderr = ffmpeg_proc.stderr.read().decode("utf-8", errors="replace")
        ret = ffmpeg_proc.wait(timeout=120)
        if ret != 0:
            raise RuntimeError(f"FFmpeg gagal: {stderr[-1500:]}")
    finally:
        if ffmpeg_proc.poll() is None:
            ffmpeg_proc.kill()

    meta = {
        "video_id": video_id,
        "scene": int(scene_number),
        "duration_sec": round(total_duration, 3),
        "fps": FPS,
        "resolution": [WIDTH, HEIGHT],
        "shots": shots,
        "seated_desk": is_seated_desk,
        "external_audio": str(external_audio) if external_audio else None,
        "lines": timeline_lines,
        "output": str(mp4_out),
    }
    (out_dir / "render_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return mp4_out, total_duration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID pekerjaan (misal 2026-w47-03)")
    parser.add_argument("--scene", type=int, default=1, help="Nomor scene (default: 1)")
    parser.add_argument("--audio", help="File audio eksternal MP3/WAV (misal hasil ElevenLabs)")
    args = parser.parse_args()
    try:
        mp4_path, dur = render_scene_clip(args.id, args.scene, external_audio=args.audio)
        print(f"KLIP SCENE SELESAI ({dur:.2f} dtk): {mp4_path}")
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"GAGAL: {exc}\n")


if __name__ == "__main__":
    main()