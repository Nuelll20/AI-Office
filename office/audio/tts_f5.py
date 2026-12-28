"""Wrapper Voiceover F5-TTS Indo (Eempostor/F5-TTS-INDO-FINETUNE-V2) + auto silence trimming.

Dirancang khusus untuk GPU 6GB VRAM:
- Menggunakan --nfe_step 16 dan --remove_silence (~2.5 - 3.5 GB VRAM)
- Memangkas jeda mati >180 ms via FFmpeg silenceremove agar ritme narasi padat
- Fallback otomatis ke edge-tts + silenceremove bila F5-TTS/CUDA belum tersedia
- Membersihkan VRAM secara eksplisit (del model; gc.collect(); torch.cuda.empty_cache())
  dan disarankan dipanggil sebagai subprocess terpisah dari office/cli.py.
"""
from __future__ import annotations

import argparse
import array
import gc
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

from .. import events
from ..config import OUTPUT_DIR, ROOT, env

DEFAULT_F5_REPO = "Eempostor/F5-TTS-INDO-FINETUNE-V2"
DEFAULT_REF_AUDIO = "assets/voices/host_casual.wav"
DEFAULT_REF_TEXT = (
    "Halo teman-teman, kali ini kita bakal bongkar kenapa desain yang kelihatannya sepele "
    "ternyata bikin hidup jauh lebih nyaman!"
)
TARGET_SAMPLE_RATE = 24000


def _clear_vram():
    """Bersihkan VRAM PyTorch secara eksplisit untuk keamanan 6GB GDDR6."""
    gc.collect()
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except Exception:
        pass


def _count_words(text):
    return max(1, len(re.findall(r"[A-Za-z0-9À-ÿ]+", str(text or ""))))


def _run_cmd(args, timeout=240):
    res = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout or "Command gagal")[-2000:])
    return res.stdout


def wav_duration(path: Path) -> float:
    """Hitung durasi WAV via header wave stdlib atau fallback ffprobe."""
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0 and frames > 0:
                return frames / float(rate)
    except Exception:
        pass

    if shutil.which("ffprobe"):
        info = json.loads(
            _run_cmd(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "json",
                    str(path),
                ],
                timeout=30,
            )
        )
        sec = float(info.get("format", {}).get("duration", 0))
        if math.isfinite(sec) and sec > 0:
            return sec
    raise ValueError(f"Tidak bisa membaca durasi audio: {path}")


def trim_silence_ffmpeg(input_path: Path, output_wav: Path, max_silence_ms: int = 180) -> Path:
    """Pangkas jeda mati > max_silence_ms dengan FFmpeg silenceremove & normalisasi WAV 24kHz mono."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    if not shutil.which("ffmpeg"):
        if input_path.resolve() != output_wav.resolve():
            shutil.copy2(input_path, output_wav)
        return output_wav

    stop_dur = max(0.08, float(max_silence_ms) / 1000.0)
    tmp = output_wav.with_suffix(".trim.wav")
    af = (
        f"silenceremove=start_periods=1:start_duration=0.05:start_threshold=-42dB:"
        f"stop_periods=-1:stop_duration={stop_dur:.3f}:stop_threshold=-40dB,"
        f"apad=pad_dur=0.08"
    )
    try:
        _run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(input_path),
                "-af",
                af,
                "-ar",
                str(TARGET_SAMPLE_RATE),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp),
            ],
            timeout=90,
        )
        if tmp.exists() and tmp.stat().st_size > 1000:
            tmp.replace(output_wav)
            return output_wav
    except Exception:
        tmp.unlink(missing_ok=True)

    # Fallback konversi tanpa silenceremove jika audio terlalu pendek/pelan
    _run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-ar",
            str(TARGET_SAMPLE_RATE),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(tmp),
        ],
        timeout=90,
    )
    tmp.replace(output_wav)
    return output_wav


def resolve_ref_audio() -> Path | None:
    """Cari file suara referensi host_casual.wav atau sampel .wav lain di assets/voices/."""
    configured = env("F5_TTS_REF_AUDIO", DEFAULT_REF_AUDIO).strip()
    cand = Path(configured)
    if not cand.is_absolute():
        cand = ROOT / cand
    if cand.exists() and cand.stat().st_size > 1000:
        return cand

    voices_dir = ROOT / "assets" / "voices"
    if voices_dir.exists():
        for wav_file in sorted(voices_dir.glob("*.wav")):
            if wav_file.stat().st_size > 1000:
                return wav_file
    return None


def _synthesize_beat_f5_cli(text: str, out_wav: Path, ref_audio: Path, ref_text: str, nfe_step: int, speed: float):
    """Panggil f5-tts_infer-cli dengan checkpoint Eempostor/F5-TTS-INDO-FINETUNE-V2."""
    cli = shutil.which("f5-tts_infer-cli") or str(
        Path(sys.executable).parent / ("f5-tts_infer-cli.exe" if os.name == "nt" else "f5-tts_infer-cli")
    )
    if not Path(cli).exists() and not shutil.which("f5-tts_infer-cli"):
        raise RuntimeError("f5-tts_infer-cli tidak ditemukan.")

    repo_id = env("F5_TTS_MODEL_REPO", DEFAULT_F5_REPO).strip()
    ckpt_file = env("F5_TTS_CKPT_FILE", "").strip()
    vocab_file = env("F5_TTS_VOCAB_FILE", "").strip()

    # Jika pengguna belum menentukan path lokal ckpt/vocab, coba resolve lewat huggingface_hub
    if not ckpt_file:
        try:
            from huggingface_hub import hf_hub_download, list_repo_files  # type: ignore

            files = list_repo_files(repo_id)
            pt_candidates = [f for f in files if f.endswith((".safetensors", ".pt", ".ckpt"))]
            vocab_candidates = [f for f in files if f.endswith("vocab.txt")]
            if pt_candidates:
                ckpt_file = hf_hub_download(repo_id=repo_id, filename=pt_candidates[0])
            if vocab_candidates and not vocab_file:
                vocab_file = hf_hub_download(repo_id=repo_id, filename=vocab_candidates[0])
        except Exception as exc:
            raise RuntimeError(f"Gagal mengunduh checkpoint {repo_id}: {exc}") from exc

    work_dir = out_wav.parent / "_f5_tmp"
    work_dir.mkdir(parents=True, exist_ok=True)
    raw_name = f"raw_{out_wav.name}"

    cmd = [
        cli,
        "--model",
        "F5TTS_v1_Base",
        "--ref_audio",
        str(ref_audio),
        "--ref_text",
        ref_text,
        "--gen_text",
        text,
        "--nfe_step",
        str(int(nfe_step)),
        "--speed",
        f"{float(speed):.2f}",
        "--remove_silence",
        "--output_dir",
        str(work_dir),
        "--output_file",
        raw_name,
    ]
    if ckpt_file:
        cmd.extend(["--ckpt_file", ckpt_file])
    if vocab_file:
        cmd.extend(["--vocab_file", vocab_file])

    _run_cmd(cmd, timeout=int(float(env("TTS_TIMEOUT", "240"))))
    raw_path = work_dir / raw_name
    if not raw_path.exists():
        raise RuntimeError(f"Output F5-TTS tidak ditemukan di {raw_path}")
    return raw_path


def _synthesize_beat_edge(text: str, out_wav: Path):
    """Fallback ringan berbasis edge-tts (0 GB VRAM)."""
    exe = shutil.which("edge-tts") or str(
        Path(sys.executable).parent / ("edge-tts.exe" if os.name == "nt" else "edge-tts")
    )
    if not Path(exe).exists() and not shutil.which("edge-tts"):
        raise RuntimeError("edge-tts tidak ditemukan di PATH/.venv.")

    voice = env("TTS_VOICE", "id-ID-ArdiNeural").strip()
    rate = env("TTS_RATE", "+8%").strip()
    raw_mp3 = out_wav.with_suffix(".edge.mp3")
    try:
        _run_cmd(
            [
                exe,
                "--voice",
                voice,
                f"--rate={rate}",
                "--text",
                text,
                "--write-media",
                str(raw_mp3),
            ],
            timeout=int(float(env("TTS_TIMEOUT", "180"))),
        )
        return raw_mp3
    except Exception:
        raw_mp3.unlink(missing_ok=True)
        raise


def _synthesize_beat_mock(text: str, out_wav: Path, target_wps: float = 2.4):
    """Sintesis audio placeholder terkalibrasi durasi target_wps untuk uji offline/mock."""
    words = _count_words(text)
    dur_sec = max(1.2, words / max(1.8, float(target_wps)))
    n = int(dur_sec * TARGET_SAMPLE_RATE)
    samples = array.array("h")
    # Nada lembut sangat pelan agar file WAV valid & terdeteksi memiliki stream audio
    for i in range(n):
        t = i / TARGET_SAMPLE_RATE
        env_amp = math.sin(math.pi * (i / max(1, n - 1))) ** 0.5
        val = int(math.sin(2.0 * math.pi * 220.0 * t) * 400 * env_amp)
        samples.append(val)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(TARGET_SAMPLE_RATE)
        wf.writeframes(samples.tobytes())
    return out_wav


def _concat_wavs(wav_paths, output_wav: Path, gap_sec: float = 0.08):
    """Gabungkan daftar WAV mono 24kHz menjadi satu voiceover.wav utuh + kembalikan batas waktu per beat."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    gap_frames = int(max(0.0, gap_sec) * TARGET_SAMPLE_RATE)
    silence_bytes = b"\x00\x00" * gap_frames

    spans = []
    cursor = 0.0
    tmp = output_wav.with_suffix(".part.wav")

    with wave.open(str(tmp), "wb") as out_wf:
        out_wf.setnchannels(1)
        out_wf.setsampwidth(2)
        out_wf.setframerate(TARGET_SAMPLE_RATE)

        for idx, wp in enumerate(wav_paths):
            with wave.open(str(wp), "rb") as in_wf:
                frames = in_wf.readframes(in_wf.getnframes())
                rate = in_wf.getframerate() or TARGET_SAMPLE_RATE
                dur = in_wf.getnframes() / float(rate)
            start = cursor
            end = start + dur
            spans.append((round(start, 3), round(end, 3), round(dur, 3)))
            out_wf.writeframes(frames)
            cursor = end
            if idx < len(wav_paths) - 1 and gap_frames > 0:
                out_wf.writeframes(silence_bytes)
                cursor += gap_frames / float(TARGET_SAMPLE_RATE)

    tmp.replace(output_wav)
    return spans, round(cursor, 3)


def generate_voiceover(video_id: str, *, backend: str | None = None):
    """Hasilkan voiceover per beat + gabungan voiceover.wav & beat_audio_meta.json."""
    out = OUTPUT_DIR / video_id
    script_path = out / "script.json"
    if not script_path.exists():
        raise FileNotFoundError(f"script.json tidak ditemukan: {script_path}")

    script = json.loads(script_path.read_text(encoding="utf-8"))
    beats = script.get("beats") or []
    if not beats:
        raise ValueError("script.json tidak memiliki 'beats'.")

    target_wps = float(script.get("target_wps") or 2.4)
    chosen_backend = (backend or env("EXPLAINER_TTS_BACKEND", "auto")).strip().lower()
    trim_ms = int(float(env("TTS_TRIM_SILENCE_MS", "180")))
    nfe_step = int(float(env("F5_TTS_NFE_STEP", "16")))
    speed = float(env("F5_TTS_SPEED", "1.08"))
    ref_audio = resolve_ref_audio()
    ref_text = env("F5_TTS_REF_TEXT", DEFAULT_REF_TEXT).strip()

    audio_dir = out / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    events.emit(
        "sari",
        "work",
        f"Membuat voiceover ({chosen_backend}) untuk {len(beats)} beat...",
        video_id=video_id,
    )

    beat_wavs = []
    used_backend = chosen_backend
    try:
        for beat in beats:
            bid = int(beat["beat_id"])
            text = str(beat["text"]).strip()
            beat_wav = audio_dir / f"beat_{bid:02d}.wav"

            if chosen_backend == "mock":
                _synthesize_beat_mock(text, beat_wav, target_wps=target_wps)
                used_backend = "mock"
            elif chosen_backend == "f5":
                if not ref_audio:
                    raise RuntimeError(
                        "File suara referensi F5-TTS tidak ditemukan. Taruh file 6-10 detik di assets/voices/host_casual.wav."
                    )
                raw = _synthesize_beat_f5_cli(text, beat_wav, ref_audio, ref_text, nfe_step, speed)
                trim_silence_ffmpeg(raw, beat_wav, max_silence_ms=trim_ms)
                used_backend = "f5-tts"
            elif chosen_backend == "edge":
                raw = _synthesize_beat_edge(text, beat_wav)
                trim_silence_ffmpeg(raw, beat_wav, max_silence_ms=trim_ms)
                raw.unlink(missing_ok=True)
                used_backend = "edge-tts"
            else:  # auto: coba F5-TTS -> edge-tts -> mock
                synthesized = False
                if ref_audio:
                    try:
                        raw = _synthesize_beat_f5_cli(text, beat_wav, ref_audio, ref_text, nfe_step, speed)
                        trim_silence_ffmpeg(raw, beat_wav, max_silence_ms=trim_ms)
                        used_backend = "f5-tts"
                        synthesized = True
                    except Exception as exc:
                        print(f"[TTS] F5-TTS dilewati ({exc}); fallback ke edge-tts...", flush=True)

                if not synthesized:
                    try:
                        raw = _synthesize_beat_edge(text, beat_wav)
                        trim_silence_ffmpeg(raw, beat_wav, max_silence_ms=trim_ms)
                        raw.unlink(missing_ok=True)
                        used_backend = "edge-tts"
                        synthesized = True
                    except Exception as exc:
                        print(f"[TTS] edge-tts dilewati ({exc}); fallback ke mock audio...", flush=True)

                if not synthesized:
                    _synthesize_beat_mock(text, beat_wav, target_wps=target_wps)
                    used_backend = "mock"

            beat_wavs.append(beat_wav)
    finally:
        _clear_vram()

    voiceover_wav = audio_dir / "voiceover.wav"
    spans, total_dur = _concat_wavs(beat_wavs, voiceover_wav, gap_sec=0.06)

    beat_meta = []
    for beat, wp, (start, end, dur) in zip(beats, beat_wavs, spans):
        beat_meta.append(
            {
                "beat_id": int(beat["beat_id"]),
                "type": beat.get("type", "solution"),
                "text": beat["text"],
                "sfx_cue": beat.get("sfx_cue", "pop_in"),
                "start": start,
                "end": end,
                "duration_sec": dur,
                "wav_path": wp.relative_to(ROOT).as_posix(),
            }
        )

    meta = {
        "video_id": video_id,
        "backend": used_backend,
        "model_repo": env("F5_TTS_MODEL_REPO", DEFAULT_F5_REPO),
        "nfe_step": nfe_step,
        "trim_silence_ms": trim_ms,
        "voiceover_path": voiceover_wav.relative_to(ROOT).as_posix(),
        "duration_sec": total_dur,
        "beats": beat_meta,
    }
    meta_path = audio_dir / "beat_audio_meta.json"
    tmp_meta = meta_path.with_suffix(".json.tmp")
    tmp_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_meta.replace(meta_path)

    events.emit(
        "sari",
        "say",
        f"Voiceover siap ({used_backend}, {total_dur:.2f} dtk).",
        video_id=video_id,
    )
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID video di output/<id>/")
    parser.add_argument(
        "--backend",
        choices=("auto", "f5", "edge", "mock"),
        default=None,
        help="Backend TTS (default: baca EXPLAINER_TTS_BACKEND di .env)",
    )
    args = parser.parse_args()
    meta = generate_voiceover(args.id, backend=args.backend)
    print(f"VOICEOVER SIAP: {meta['voiceover_path']} ({meta['duration_sec']:.2f} dtk, backend={meta['backend']})")


if __name__ == "__main__":
    main()
