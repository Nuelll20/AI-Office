#!/usr/bin/env python3
"""Generator 15 SFX + 2 BGM starter 100% lokal (CC0/prosedural) tanpa dependensi eksternal.

Jalankan sekali setelah clone:
    python3 scripts/generate_cc0_sfx.py

File yang sudah ada tidak ditimpa kecuali dijalankan dengan flag --force,
sehingga SFX CC0 asli dari Pixabay/Freesound/Kenney.nl tetap aman.
"""
import argparse
import array
import math
import random
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SFX_DIR = ROOT / "assets" / "sfx"
BGM_DIR = ROOT / "assets" / "bgm"
SAMPLE_RATE = 44100


def _write_mono_wav(path: Path, samples, rate: int = SAMPLE_RATE):
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = array.array("h")
    for s in samples:
        clamped = max(-0.98, min(0.98, float(s)))
        buf.append(int(clamped * 32767))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(buf.tobytes())


def _noise_sweep(dur: float, f_start: float, f_end: float, amp: float = 0.7, seed: int = 1):
    rng = random.Random(seed)
    n = int(dur * SAMPLE_RATE)
    out = []
    lp = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        p = i / max(1, n - 1)
        env = math.sin(math.pi * p) ** 1.3
        freq = f_start + (f_end - f_start) * p
        alpha = min(0.95, max(0.02, 2.0 * math.pi * freq / SAMPLE_RATE))
        raw = rng.uniform(-1.0, 1.0)
        lp = lp + alpha * (raw - lp)
        tone = 0.25 * math.sin(2.0 * math.pi * (freq * 0.45) * t)
        out.append((lp * 0.85 + tone) * env * amp)
    return out


def _sine_chirp(dur: float, f0: float, f1: float, amp: float = 0.75, decay: float = 6.0):
    n = int(dur * SAMPLE_RATE)
    out = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        p = i / max(1, n - 1)
        freq = f0 + (f1 - f0) * (p ** 0.7)
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        attack = min(1.0, t / 0.008)
        env = attack * math.exp(-decay * p)
        out.append(math.sin(phase) * env * amp)
    return out


def _chord_chime(dur: float, freqs, amp: float = 0.55, stagger: float = 0.06):
    n = int(dur * SAMPLE_RATE)
    out = [0.0] * n
    for idx, freq in enumerate(freqs):
        start = int(idx * stagger * SAMPLE_RATE)
        for i in range(start, n):
            t = (i - start) / SAMPLE_RATE
            attack = min(1.0, t / 0.01)
            env = attack * math.exp(-3.8 * t)
            val = (
                math.sin(2.0 * math.pi * freq * t)
                + 0.3 * math.sin(4.0 * math.pi * freq * t) * math.exp(-5.0 * t)
            )
            out[i] += val * env * (amp / max(1, len(freqs)))
    return out


def build_sfx_samples(name: str):
    if name == "whoosh_fast":
        return _noise_sweep(0.28, 350, 2600, amp=0.75, seed=101)
    if name == "slide_whoosh":
        return _noise_sweep(0.42, 220, 1400, amp=0.68, seed=102)
    if name == "pop_in":
        return _sine_chirp(0.16, 260, 880, amp=0.82, decay=5.5)
    if name == "thud_drop":
        return _sine_chirp(0.32, 165, 48, amp=0.9, decay=7.0)
    if name == "flip_snap":
        return _sine_chirp(0.14, 920, 340, amp=0.72, decay=8.5)
    if name == "rain_loop":
        rng = random.Random(201)
        n = int(2.4 * SAMPLE_RATE)
        lp = 0.0
        out = []
        for i in range(n):
            p = i / max(1, n - 1)
            env = min(1.0, p / 0.08) * min(1.0, (1.0 - p) / 0.08)
            raw = rng.uniform(-1.0, 1.0)
            lp = 0.88 * lp + 0.12 * raw
            drop = 0.35 if rng.random() < 0.002 else 0.0
            out.append((lp * 0.55 + drop * rng.uniform(-1, 1)) * env * 0.65)
        return out
    if name == "wind_gust":
        return _noise_sweep(1.1, 180, 650, amp=0.55, seed=202)
    if name == "sizzle_heat":
        rng = random.Random(203)
        n = int(0.85 * SAMPLE_RATE)
        prev = 0.0
        out = []
        for i in range(n):
            p = i / max(1, n - 1)
            env = math.sin(math.pi * p) ** 0.7
            raw = rng.uniform(-1.0, 1.0)
            hp = raw - 0.72 * prev
            prev = raw
            out.append(hp * env * 0.42)
        return out
    if name == "water_splash":
        rng = random.Random(204)
        n = int(0.55 * SAMPLE_RATE)
        lp = 0.0
        out = []
        for i in range(n):
            t = i / SAMPLE_RATE
            p = i / max(1, n - 1)
            env = math.exp(-4.5 * p)
            raw = rng.uniform(-1.0, 1.0)
            lp = 0.76 * lp + 0.24 * raw
            bubble = 0.35 * math.sin(2.0 * math.pi * (420 + 280 * math.sin(24 * t)) * t)
            out.append((lp * 0.7 + bubble) * env * 0.65)
        return out
    if name == "error_buzz":
        n = int(0.35 * SAMPLE_RATE)
        out = []
        for i in range(n):
            t = i / SAMPLE_RATE
            p = i / max(1, n - 1)
            env = min(1.0, t / 0.01) * math.exp(-4.2 * p)
            sq = 0.5 if math.sin(2.0 * math.pi * 150 * t) >= 0 else -0.5
            sq2 = 0.4 if math.sin(2.0 * math.pi * 142 * t) >= 0 else -0.4
            out.append((sq + sq2) * 0.55 * env)
        return out
    if name == "ding_success":
        return _chord_chime(0.55, [587.33, 880.0, 1174.66], amp=0.72, stagger=0.05)
    if name == "confetti_cheer":
        return _chord_chime(0.85, [523.25, 659.25, 783.99, 1046.5], amp=0.75, stagger=0.06)
    if name == "camera_click":
        n = int(0.12 * SAMPLE_RATE)
        rng = random.Random(301)
        out = []
        for i in range(n):
            t = i / SAMPLE_RATE
            burst = math.exp(-75 * t) + 0.6 * math.exp(-90 * abs(t - 0.035))
            out.append((rng.uniform(-1, 1) * 0.7 + 0.3 * math.sin(2 * math.pi * 1800 * t)) * burst * 0.75)
        return out
    if name == "tick_soft":
        return _sine_chirp(0.08, 1200, 620, amp=0.55, decay=11.0)
    if name == "chime_cta":
        return _chord_chime(0.75, [523.25, 659.25, 987.77, 1046.5], amp=0.68, stagger=0.07)
    raise ValueError(f"SFX tidak dikenal: {name}")


def build_lofi_bgm(dur: float = 16.0, bpm: float = 96.0):
    n = int(dur * SAMPLE_RATE)
    out = [0.0] * n
    chords = [
        [261.63, 329.63, 392.00, 493.88],  # Cmaj7
        [220.00, 261.63, 329.63, 392.00],  # Am7
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        [196.00, 246.94, 293.66, 392.00],  # G6
    ]
    bar_sec = dur / len(chords)
    for b_idx, freqs in enumerate(chords):
        start = int(b_idx * bar_sec * SAMPLE_RATE)
        end = min(n, int((b_idx + 1) * bar_sec * SAMPLE_RATE))
        span = max(1, end - start)
        for i in range(start, end):
            t = (i - start) / SAMPLE_RATE
            frac = (i - start) / span
            env = math.sin(math.pi * frac) ** 0.55
            val = sum(math.sin(2.0 * math.pi * f * t) for f in freqs) / len(freqs)
            beat_pulse = 0.85 + 0.15 * math.sin(2.0 * math.pi * (bpm / 60.0) * t)
            out[i] += val * env * beat_pulse * 0.28
    return out


ALL_SFX = [
    "whoosh_fast",
    "slide_whoosh",
    "pop_in",
    "thud_drop",
    "flip_snap",
    "rain_loop",
    "wind_gust",
    "sizzle_heat",
    "water_splash",
    "error_buzz",
    "ding_success",
    "confetti_cheer",
    "camera_click",
    "tick_soft",
    "chime_cta",
]


def generate_all(force: bool = False):
    created = []
    for name in ALL_SFX:
        target = SFX_DIR / f"{name}.wav"
        if target.exists() and not force:
            continue
        _write_mono_wav(target, build_sfx_samples(name))
        created.append(target)

    for bgm_name, bpm in (("lofi_daylight.wav", 96.0), ("clean_explainer.wav", 102.0)):
        target = BGM_DIR / bgm_name
        if target.exists() and not force:
            continue
        _write_mono_wav(target, build_lofi_bgm(16.0, bpm=bpm))
        created.append(target)

    return created


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Timpa file WAV yang sudah ada")
    args = parser.parse_args()
    created = generate_all(force=args.force)
    print(f"Selesai! {len(created)} file audio starter CC0 dibuat di assets/sfx/ & assets/bgm/.")


if __name__ == "__main__":
    main()
