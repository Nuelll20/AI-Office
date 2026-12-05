"""Mesin desain suara sinematik (BGM instrumental hangat + SFX kontekstual lokal).

Prinsip kerja:
1. Jika pengguna menaruh file audio bebas hak cipta sendiri di assets/bgm/ atau
   assets/sfx/, file tersebut otomatis diprioritaskan.
2. Jika belum ada, modul ini mensintesis BGM piano lembut + pad hangat dan SFX
   halus (hujan malam, langkah kaki, goresan pensil, gelembung air, angin pagi)
   secara lokal 100% offline dengan Python + FFmpeg.
3. Mixing dilakukan tanpa mengubah durasi suara utama sehingga sinkronisasi
   subtitle dan RMS tetap presisi 100%.
"""
import array
import math
import re
import subprocess
import wave
from pathlib import Path

from .config import ROOT

ASSETS_BGM_DIR = ROOT / "assets" / "bgm"
ASSETS_SFX_DIR = ROOT / "assets" / "sfx"
SAMPLE_RATE = 48000

# Progresi akor hangat (Hz) untuk BGM cerita sinematik
CHORD_PROGRESSIONS = {
    "warm": [
        # Cadd9 -> G/B -> Am7 -> Fmaj7
        ([130.81, 196.00, 261.63, 293.66, 329.63], [261.63, 329.63, 392.00, 523.25, 392.00, 329.63]),
        ([123.47, 196.00, 246.94, 293.66, 392.00], [246.94, 293.66, 392.00, 493.88, 392.00, 293.66]),
        ([110.00, 164.81, 220.00, 261.63, 329.63], [220.00, 261.63, 329.63, 440.00, 329.63, 261.63]),
        ([87.31, 174.61, 220.00, 261.63, 329.63], [220.00, 261.63, 329.63, 349.23, 329.63, 261.63]),
    ],
    "sad": [
        # Am9 -> Fmaj7 -> Dm9 -> Em7
        ([110.00, 164.81, 220.00, 246.94, 261.63], [220.00, 261.63, 329.63, 246.94, 220.00, 196.00]),
        ([87.31, 174.61, 220.00, 261.63, 329.63], [174.61, 220.00, 261.63, 329.63, 261.63, 220.00]),
        ([146.83, 220.00, 261.63, 293.66, 329.63], [293.66, 329.63, 349.23, 329.63, 293.66, 220.00]),
        ([82.41, 164.81, 196.00, 246.94, 293.66], [196.00, 246.94, 293.66, 246.94, 196.00, 164.81]),
    ],
    "adventure": [
        # Fmaj7 -> C -> G -> Am7
        ([174.61, 220.00, 261.63, 329.63], [261.63, 329.63, 349.23, 440.00, 392.00, 329.63]),
        ([130.81, 196.00, 261.63, 329.63], [261.63, 329.63, 392.00, 523.25, 392.00, 329.63]),
        ([196.00, 246.94, 293.66, 392.00], [293.66, 392.00, 493.88, 587.33, 493.88, 392.00]),
        ([110.00, 164.81, 220.00, 261.63], [220.00, 261.63, 329.63, 440.00, 392.00, 329.63]),
    ],
    "tech": [
        # Em9 -> Cmaj7 -> Gmaj7 -> Dadd9 (modern lo-fi tech / computer science explainer!)
        ([164.81, 196.00, 246.94, 293.66, 369.99], [329.63, 392.00, 493.88, 587.33, 493.88, 392.00]),
        ([130.81, 196.00, 246.94, 329.63], [261.63, 329.63, 392.00, 493.88, 392.00, 329.63]),
        ([196.00, 246.94, 293.66, 369.99], [293.66, 369.99, 493.88, 587.33, 493.88, 369.99]),
        ([146.83, 220.00, 293.66, 329.63], [293.66, 369.99, 440.00, 587.33, 440.00, 369.99]),
    ],
}


def _run_ffmpeg(args, timeout=90):
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout)[-1500:])


def infer_story_bgm_mood(bible):
    """Tentukan suasana musik latar dari genre dan tone cerita secara universal."""
    text = " ".join([
        str((bible or {}).get("genre") or ""),
        str((bible or {}).get("tone") or ""),
        str((bible or {}).get("premise") or ""),
        str((bible or {}).get("title") or ""),
    ]).lower()
    if any(k in text for k in (
        "informatika", "computer science", "coding", "server", "jaringan", "https",
        "http", "algoritma", "ram", "ssd", "cpu", "git", "ddos", "enkripsi", "hash",
        "teknologi", "programmer", "database", "firewall",
    )):
        return "tech"
    if any(k in text for k in ("petualangan", "fantasi", "ceria", "komedi", "laut", "ajaib")):
        return "adventure"
    if any(k in text for k in ("duka", "tragedi", "pilu", "melankolis", "sendu")):
        return "sad"
    return "warm"


def detect_scene_sfx(scene, bible=None):
    """Deteksi efek suara latar halus yang cocok untuk satu scene (whole-word regex)."""
    visual = scene.get("visual") or {}
    lighting = (visual.get("lighting") or {}).get("mode", "warm")
    combined = " ".join([
        str(scene.get("action") or ""),
        str(visual.get("composition") or ""),
        " ".join(str(c) for c in (scene.get("conditions") or [])),
    ]).lower()
    premise = str((bible or {}).get("premise") or "").lower()

    if re.search(r"\b(server|data center|ddos|network|jaringan|https|firewall|enkripsi|hash)\b", combined):
        return "server_hum"
    if re.search(r"\b(coding|ngoding|keyboard|monitor|terminal|kode|laptop|program)\b", combined):
        return "keyboard_typing"
    if re.search(r"\b(laut|terumbu|ikan|bawah air|samudra|karang)\b", f"{combined} {premise}"):
        return "bubbles"
    if re.search(r"\b(hujan|gerimis|rintik|badai)\b", combined):
        return "rain"
    if re.search(r"\b(berjalan|menyusuri|melangkah)\b", combined):
        return "footsteps"
    if re.search(r"\b(menggambar|menorehkan|menuliskan|menulis)\b", combined):
        return "writing"
    if lighting in ("night", "dark"):
        return "night_room"
    return "day_breeze"


def _find_custom_audio(directory, preferred_names):
    if not directory.exists():
        return None
    exts = (".wav", ".mp3", ".m4a", ".ogg")
    for stem in preferred_names:
        for ext in exts:
            candidate = directory / f"{stem}{ext}"
            if candidate.exists() and candidate.stat().st_size > 1000:
                return candidate
    return None


def _write_stereo_wav(path, left_samples, right_samples, rate=SAMPLE_RATE):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part.wav")
    interleaved = array.array("h")
    for l_val, r_val in zip(left_samples, right_samples):
        li = max(-32767, min(32767, int(l_val * 32767.0)))
        ri = max(-32767, min(32767, int(r_val * 32767.0)))
        interleaved.append(li)
        interleaved.append(ri)
    with wave.open(str(tmp), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(interleaved.tobytes())
    tmp.replace(path)
    return path


def _synthesize_bgm_loop(mood, loop_sec, raw_wav):
    """Sintesis 1 loop piano lembut + pad hangat (16 dtk) di 24kHz lalu di-upsample FFmpeg."""
    rate = 24000
    n_samples = int(loop_sec * rate)
    chords = CHORD_PROGRESSIONS.get(mood, CHORD_PROGRESSIONS["warm"])
    bar_sec = loop_sec / len(chords)

    left = [0.0] * n_samples
    right = [0.0] * n_samples
    two_pi = 2.0 * math.pi

    for bar_idx, (pad_freqs, arp_freqs) in enumerate(chords):
        bar_start = int(bar_idx * bar_sec * rate)
        bar_end = min(n_samples, int((bar_idx + 1) * bar_sec * rate))
        bar_len = max(1, bar_end - bar_start)

        # 1. Soft warm pad chord dengan amplop halus
        for i in range(bar_start, bar_end):
            local_t = (i - bar_start) / rate
            frac = (i - bar_start) / bar_len
            env_pad = math.sin(math.pi * frac) ** 0.65
            val_l = 0.0
            val_r = 0.0
            for idx_f, freq in enumerate(pad_freqs):
                # Sedikit detune kiri-kanan untuk efek stereo hangat
                ph_l = two_pi * freq * local_t
                ph_r = two_pi * (freq * 1.0022) * local_t
                s_l = math.sin(ph_l) + 0.22 * math.sin(2.0 * ph_l)
                s_r = math.sin(ph_r) + 0.22 * math.sin(2.0 * ph_r)
                w = 0.055 if idx_f == 0 else 0.042
                val_l += s_l * w
                val_r += s_r * w
            left[i] += val_l * env_pad
            right[i] += val_r * env_pad

        # 2. Felt-piano arpeggio lembut
        note_step = bar_sec / len(arp_freqs)
        for n_idx, freq in enumerate(arp_freqs):
            n_start = bar_start + int(n_idx * note_step * rate)
            n_dur = min(bar_sec * 0.72, 2.2)
            n_end = min(n_samples, n_start + int(n_dur * rate))
            pan = -0.18 + 0.36 * (n_idx / max(1, len(arp_freqs) - 1))
            gain_l = 0.5 * (1.0 - pan)
            gain_r = 0.5 * (1.0 + pan)
            for i in range(n_start, n_end):
                nt = (i - n_start) / rate
                attack = min(1.0, nt / 0.025)
                decay = math.exp(-nt * 2.15)
                env_n = attack * decay * 0.14
                tone = (
                    math.sin(two_pi * freq * nt)
                    + 0.28 * math.sin(two_pi * freq * 2.0 * nt) * math.exp(-nt * 3.5)
                    + 0.08 * math.sin(two_pi * freq * 3.0 * nt) * math.exp(-nt * 5.0)
                )
                left[i] += tone * env_n * gain_l
                right[i] += tone * env_n * gain_r

    return _write_stereo_wav(raw_wav, left, right, rate=rate)


def ensure_bgm_wav(mood, duration_sec, output_wav):
    """Siapkan file BGM WAV 48kHz stereo sepanjang duration_sec (pakai file kustom bila ada)."""
    output_wav = Path(output_wav)
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    dur = max(4.0, float(duration_sec))
    fade_out_start = max(0.5, dur - 2.2)

    custom = _find_custom_audio(ASSETS_BGM_DIR, (mood, "default", "bgm"))
    tmp_out = output_wav.with_suffix(".part.wav")

    if custom:
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-stream_loop", "-1",
            "-i", str(custom),
            "-t", f"{dur:.3f}",
            "-af",
            f"aresample=48000,lowpass=f=4500,volume=0.22,"
            f"afade=t=in:st=0:d=1.5,afade=t=out:st={fade_out_start:.3f}:d=2.2",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])
        tmp_out.replace(output_wav)
        return output_wav

    loop_wav = output_wav.parent / f"_bgm_loop_{mood}.wav"
    if not loop_wav.exists() or loop_wav.stat().st_size < 10000:
        _synthesize_bgm_loop(mood, 16.0, loop_wav)

    _run_ffmpeg([
        "ffmpeg", "-y",
        "-stream_loop", "-1",
        "-i", str(loop_wav),
        "-t", f"{dur:.3f}",
        "-af",
        f"aresample=48000,lowpass=f=2200,aecho=0.8:0.85:55:0.32,volume=0.55,"
        f"afade=t=in:st=0:d=1.5,afade=t=out:st={fade_out_start:.3f}:d=2.2",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(tmp_out),
    ])
    tmp_out.replace(output_wav)
    return output_wav


def ensure_sfx_wav(kind, duration_sec, output_wav):
    """Siapkan SFX lingkungan halus (hujan, langkah kaki, pensil, gelembung, angin)."""
    output_wav = Path(output_wav)
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    dur = max(2.0, float(duration_sec))
    fade_out_start = max(0.2, dur - 0.8)
    tmp_out = output_wav.with_suffix(".part.wav")

    custom = _find_custom_audio(ASSETS_SFX_DIR, (kind,))
    if custom:
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-stream_loop", "-1",
            "-i", str(custom),
            "-t", f"{dur:.3f}",
            "-af",
            f"aresample=48000,volume=0.14,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.3f}:d=0.8",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])
        tmp_out.replace(output_wav)
        return output_wav

    if kind == "rain":
        af = (
            f"bandpass=f=1100:w=900,lowpass=f=2800,volume=0.055,"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_start:.3f}:d=0.8"
        )
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=pink:r=48000:d={dur:.3f}",
            "-af", af,
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])
    elif kind == "footsteps":
        # Denyut langkah kaki lembut (~1.6 langkah/dtk) di jalan batu + angin lembut
        af = (
            f"bandpass=f=320:w=240,tremolo=f=1.6:d=0.88,volume=0.075,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.3f}:d=0.7"
        )
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=brown:r=48000:d={dur:.3f}",
            "-af", af,
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])
    elif kind == "writing":
        af = (
            f"bandpass=f=1900:w=800,tremolo=f=3.2:d=0.75,volume=0.032,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.3f}:d=0.7"
        )
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=pink:r=48000:d={dur:.3f}",
            "-af", af,
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])
    elif kind == "server_hum":
        # Dengung data center modern sangat halus & bersih
        af = (
            f"bandpass=f=240:w=180,tremolo=f=1.2:d=0.25,volume=0.026,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.3f}:d=0.7"
        )
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=brown:r=48000:d={dur:.3f}",
            "-af", af,
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])
    elif kind == "keyboard_typing":
        # Ritme ketikan halus di lab coding
        af = (
            f"bandpass=f=2400:w=900,tremolo=f=4.8:d=0.82,volume=0.024,"
            f"afade=t=in:st=0:d=0.3,afade=t=out:st={fade_out_start:.3f}:d=0.6"
        )
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=pink:r=48000:d={dur:.3f}",
            "-af", af,
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])
    elif kind == "bubbles":
        af = (
            f"bandpass=f=600:w=420,tremolo=f=2.4:d=0.65,volume=0.048,"
            f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_start:.3f}:d=0.8"
        )
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=brown:r=48000:d={dur:.3f}",
            "-af", af,
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])
    else:
        # night_room / day_breeze: room tone sangat halus agar jeda dialog tidak terasa kosong
        vol = "0.018" if kind == "night_room" else "0.022"
        af = (
            f"lowpass=f=700,volume={vol},"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.3f}:d=0.7"
        )
        _run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=brown:r=48000:d={dur:.3f}",
            "-af", af,
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_out),
        ])

    tmp_out.replace(output_wav)
    return output_wav


def mix_voice_with_sfx(voice_wav, sfx_wav, output_wav):
    """Gabungkan suara dialog/narasi dengan SFX halus tanpa mengubah durasi suara utama."""
    output_wav = Path(output_wav)
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = output_wav.with_suffix(".part.wav")
    _run_ffmpeg([
        "ffmpeg", "-y",
        "-i", str(voice_wav),
        "-i", str(sfx_wav),
        "-filter_complex",
        "[0:a]aresample=48000[v];"
        "[1:a]aresample=48000[s];"
        "[v][s]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]",
        "-map", "[out]",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(tmp_out),
    ])
    tmp_out.replace(output_wav)
    return output_wav
