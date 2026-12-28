"""Wrapper faster-whisper (small/medium, int8, word_timestamps=True) -> timestamps.json.

Dirancang ramah 6GB VRAM:
- Bisa jalan di CPU (0 GB VRAM) atau CUDA int8 (~1.5 GB VRAM)
- Membersihkan VRAM secara eksplisit setelah selesai
- Memiliki fallback alignment proporsional deterministik bila faster-whisper belum terpasang
  atau sedang menjalankan mode mock/offline.
"""
from __future__ import annotations

import argparse
import gc
import json
import re
from pathlib import Path

from .. import events
from ..config import OUTPUT_DIR, env


def _clear_vram():
    gc.collect()
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except Exception:
        pass


def _tokenize_words(text):
    return [w for w in str(text or "").strip().split() if w]


def _proportional_align(video_id, script, beat_meta):
    """Fallback alignment presisi berbasis bobot panjang suku kata/karakter per beat."""
    beats_out = []
    words_out = []
    target_wps = float(script.get("target_wps") or 2.4)
    meta_by_bid = {int(m["beat_id"]): m for m in (beat_meta or [])}

    cursor = 0.0
    for beat in script.get("beats") or []:
        bid = int(beat["beat_id"])
        text = str(beat.get("text") or "").strip()
        tokens = _tokenize_words(text)
        m = meta_by_bid.get(bid)
        if m:
            b_start = float(m["start"])
            b_end = float(m["end"])
        else:
            b_start = cursor
            b_end = b_start + max(1.0, len(tokens) / max(1.8, target_wps))
            cursor = b_end + 0.06

        span = max(0.2, b_end - b_start)
        weights = [max(2, len(re.sub(r"[^A-Za-z0-9À-ÿ]", "", tok))) for tok in tokens]
        total_w = sum(weights) or 1

        w_cursor = b_start
        b_words = []
        for idx, tok in enumerate(tokens):
            dur = span * (weights[idx] / total_w)
            w_start = round(w_cursor, 3)
            w_end = round(b_end if idx == len(tokens) - 1 else w_cursor + dur, 3)
            w_cursor = w_end
            entry = {
                "word": tok,
                "start": w_start,
                "end": max(w_start + 0.04, w_end),
                "beat_id": bid,
            }
            b_words.append(entry)
            words_out.append(entry)

        beats_out.append(
            {
                "beat_id": bid,
                "start": round(b_start, 3),
                "end": round(b_end, 3),
                "text": text,
                "words": b_words,
            }
        )

    total_dur = max((b["end"] for b in beats_out), default=0.0)
    return {
        "video_id": video_id,
        "backend": "proportional_fallback",
        "duration_sec": round(total_dur, 3),
        "beats": beats_out,
        "words": words_out,
    }


def _whisper_align(video_id, audio_path: Path, script, beat_meta):
    """Jalankan faster-whisper (small/medium, int8, word_timestamps=True) lalu petakan ke beat_id."""
    from faster_whisper import WhisperModel  # type: ignore

    model_name = env("WHISPER_MODEL", "small").strip()
    compute_type = env("WHISPER_COMPUTE_TYPE", "int8").strip()
    device_pref = env("WHISPER_DEVICE", "auto").strip().lower()

    if device_pref == "auto":
        device = "cpu"
        try:
            import torch  # type: ignore

            if torch.cuda.is_available():
                device = "cuda"
        except Exception:
            device = "cpu"
    else:
        device = device_pref

    model = WhisperModel(model_name, device=device, compute_type=compute_type)
    try:
        segments, info = model.transcribe(
            str(audio_path),
            language="id",
            word_timestamps=True,
            vad_filter=True,
        )
        raw_words = []
        for seg in segments:
            for w in getattr(seg, "words", None) or []:
                token = str(getattr(w, "word", "")).strip()
                if not token:
                    continue
                raw_words.append(
                    {
                        "word": token,
                        "start": round(float(w.start), 3),
                        "end": round(float(w.end), 3),
                    }
                )
        audio_dur = round(float(getattr(info, "duration", 0.0) or 0.0), 3)
    finally:
        del model
        _clear_vram()

    if not raw_words:
        return _proportional_align(video_id, script, beat_meta)

    # Petakan setiap kata hasil Whisper ke beat_id berdasarkan rentang waktu beat_audio_meta.json
    meta_list = beat_meta or []
    beats_out = []
    words_out = []

    if meta_list:
        for m in meta_list:
            bid = int(m["beat_id"])
            b_start = float(m["start"])
            b_end = float(m["end"])
            b_words = []
            for w in raw_words:
                mid = 0.5 * (w["start"] + w["end"])
                if b_start - 0.08 <= mid <= b_end + 0.08:
                    entry = {**w, "beat_id": bid}
                    b_words.append(entry)
                    words_out.append(entry)
            if not b_words:
                # Jika suatu beat terlalu singkat & terlewat VAD, pakai fallback proporsional khusus beat ini
                sub_fallback = _proportional_align(
                    video_id,
                    {"beats": [{"beat_id": bid, "text": m["text"]}]},
                    [m],
                )
                b_words = sub_fallback["words"]
                words_out.extend(b_words)
            beats_out.append(
                {
                    "beat_id": bid,
                    "start": round(b_start, 3),
                    "end": round(b_end, 3),
                    "text": m["text"],
                    "words": b_words,
                }
            )
    else:
        for w in raw_words:
            words_out.append({**w, "beat_id": 1})
        beats_out.append(
            {
                "beat_id": 1,
                "start": words_out[0]["start"],
                "end": words_out[-1]["end"],
                "text": " ".join(w["word"] for w in words_out),
                "words": words_out,
            }
        )

    total_dur = max(audio_dur, max((b["end"] for b in beats_out), default=0.0))
    return {
        "video_id": video_id,
        "backend": f"faster-whisper:{model_name}:{device}:{compute_type}",
        "duration_sec": round(total_dur, 3),
        "beats": beats_out,
        "words": words_out,
    }


def align_video(video_id: str, *, backend: str = "auto"):
    """Hasilkan output/<video_id>/timestamps.json dengan timestamp per kata."""
    out = OUTPUT_DIR / video_id
    script_path = out / "script.json"
    audio_path = out / "audio" / "voiceover.wav"
    meta_path = out / "audio" / "beat_audio_meta.json"

    if not script_path.exists():
        raise FileNotFoundError(f"script.json tidak ditemukan: {script_path}")

    script = json.loads(script_path.read_text(encoding="utf-8"))
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    beat_meta = meta.get("beats") or []

    events.emit("sari", "work", "Mengekstrak word-level timestamps (faster-whisper)...", video_id=video_id)

    result = None
    if backend != "fallback" and audio_path.exists() and meta.get("backend") != "mock":
        try:
            result = _whisper_align(video_id, audio_path, script, beat_meta)
        except Exception as exc:
            if backend == "whisper":
                raise
            print(f"[Aligner] faster-whisper dilewati ({exc}); memakai fallback proporsional.", flush=True)

    if result is None:
        result = _proportional_align(video_id, script, beat_meta)

    ts_path = out / "timestamps.json"
    tmp = ts_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ts_path)

    events.emit(
        "sari",
        "say",
        f"Timestamps siap ({len(result['words'])} kata, {result['duration_sec']:.2f} dtk).",
        video_id=video_id,
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID video di output/<id>/")
    parser.add_argument(
        "--backend",
        choices=("auto", "whisper", "fallback"),
        default="auto",
        help="Backend alignment (default: auto)",
    )
    args = parser.parse_args()
    ts = align_video(args.id, backend=args.backend)
    print(f"TIMESTAMPS SIAP: {len(ts['words'])} kata ({ts['duration_sec']:.2f} dtk, backend={ts['backend']})")


if __name__ == "__main__":
    main()
