"""Sari - Editor & Automated Quality Check (QC) sebelum masuk ke Remotion.

Validasi wajib sebelum render GPU (CPU only):
1. Cek Ritme: kecepatan baca berada di kisaran 2.2 - 2.6 kata/detik.
2. Cek Struktur:
   - Beat 1 bertipe 'hook'
   - Setiap beat bertipe 'problem' langsung diikuti beat 'solution'
   - Setiap 'sfx_cue' valid dan terdaftar di config/sfx_map.json
   - Semua beat_id di script.json cocok dengan scene_timeline.json dan target animasi ada di base_world
3. Cek Safe Zone: posisi callout & subtitle tidak menabrak area tombol kanan/bawah Reels, TikTok, dan Shorts.
"""
import argparse
import json
import re
from pathlib import Path

from .. import events
from ..config import OUTPUT_DIR, load_json

DEFAULT_WPS_MIN = 2.2
DEFAULT_WPS_MAX = 2.6
SAFE_CALLOUT_POSITIONS = {"top", "top_left", "left", "center_left", "upper_center"}
UNSAFE_POSITIONS = {"bottom", "bottom_right", "right", "bottom_left", "center_right"}


def _count_words(text):
    return len(re.findall(r"[A-Za-z0-9À-ÿ]+", str(text or "")))


def _load_sfx_cues():
    sfx_map = load_json("sfx_map.json")
    return set((sfx_map.get("cues") or {}).keys())


def validate_project(script, timeline=None, timestamps=None, *, pack=None, strict_wps=True):
    """Jalankan semua pemeriksaan QC Sari dan kembalikan laporan dict."""
    errors = []
    warnings = []

    wps_range = (pack or {}).get("wps_range") or [DEFAULT_WPS_MIN, DEFAULT_WPS_MAX]
    wps_min = float(wps_range[0])
    wps_max = float(wps_range[1])

    safe_zone_cfg = (pack or {}).get("safe_zone") or {}
    allowed_positions = set(safe_zone_cfg.get("allowed_callout_positions") or SAFE_CALLOUT_POSITIONS)

    beats = (script or {}).get("beats")
    if not isinstance(beats, list) or not beats:
        return {
            "passed": False,
            "errors": ["script.json tidak memiliki daftar 'beats' yang valid."],
            "warnings": [],
            "metrics": {"beat_count": 0, "total_words": 0, "overall_wps": 0.0},
        }

    # --- 1. Validasi Struktur & SFX ---
    valid_sfx = _load_sfx_cues()

    if beats[0].get("type") != "hook":
        errors.append(
            f"Beat 1 harus bertipe 'hook', ditemukan '{beats[0].get('type')}'."
        )

    total_words = 0
    beat_word_counts = {}
    for idx, beat in enumerate(beats):
        bid = beat.get("beat_id")
        btype = beat.get("type")
        text = str(beat.get("text") or "").strip()
        words = _count_words(text)
        total_words += words
        beat_word_counts[bid] = words

        if not text:
            errors.append(f"Beat {bid}: teks narasi kosong.")

        # Cek problem -> solution berpasangan langsung
        if btype == "problem":
            next_beat = beats[idx + 1] if idx + 1 < len(beats) else None
            if not next_beat or next_beat.get("type") != "solution":
                found = next_beat.get("type") if next_beat else "EOF"
                errors.append(
                    f"Beat {bid} bertipe 'problem' harus langsung diikuti beat 'solution' (ditemukan: {found})."
                )

        # Cek sfx_cue terdaftar di config/sfx_map.json
        sfx_cue = beat.get("sfx_cue")
        if not sfx_cue:
            errors.append(f"Beat {bid}: 'sfx_cue' wajib diisi.")
        elif sfx_cue not in valid_sfx:
            errors.append(
                f"Beat {bid}: sfx_cue '{sfx_cue}' tidak terdaftar di config/sfx_map.json."
            )

        # --- 3. Cek Safe Zone Callout ---
        callout = beat.get("callout")
        if isinstance(callout, dict):
            pos = str(callout.get("position") or "").strip().lower()
            label = str(callout.get("label") or "").strip()
            if pos in UNSAFE_POSITIONS or (pos and pos not in allowed_positions):
                errors.append(
                    f"Beat {bid}: posisi callout '{pos}' melanggar safe zone Reels/TikTok/Shorts "
                    f"(gunakan salah satu: {sorted(allowed_positions)})."
                )
            if len(label) > 42:
                warnings.append(
                    f"Beat {bid}: label callout terlalu panjang ({len(label)} karakter, disarankan <= 42)."
                )

    # Cek subtitle safe-zone dari style_pack bila tersedia
    sub_pos = ((pack or {}).get("subtitle") or {}).get("position", "safe_bottom_center")
    if sub_pos in {"bottom_edge", "bottom_right"}:
        errors.append(f"Posisi subtitle '{sub_pos}' menabrak tombol/caption bawah platform.")

    # --- 2. Cek Ritme (WPS: 2.2 - 2.6 kata/detik) ---
    total_duration_sec = 0.0
    per_beat_wps = []

    if isinstance(timestamps, dict) and float(timestamps.get("duration_sec") or 0) > 0:
        total_duration_sec = float(timestamps["duration_sec"])
        for bspan in timestamps.get("beats") or []:
            bid = bspan.get("beat_id")
            span_dur = max(0.05, float(bspan.get("end", 0)) - float(bspan.get("start", 0)))
            wc = beat_word_counts.get(bid, _count_words(bspan.get("text", "")))
            bwps = round(wc / span_dur, 2)
            per_beat_wps.append({"beat_id": bid, "words": wc, "duration_sec": round(span_dur, 2), "wps": bwps})
            if bwps < (wps_min - 0.35) or bwps > (wps_max + 0.45):
                warnings.append(
                    f"Beat {bid}: ritme lokal {bwps:.2f} kata/detik agak jauh dari target {wps_min}-{wps_max}."
                )
    else:
        target_wps = float(script.get("target_wps") or 2.4)
        total_duration_sec = round(total_words / max(0.1, target_wps), 3)

    overall_wps = round(total_words / max(0.1, total_duration_sec), 2)
    if overall_wps < wps_min or overall_wps > wps_max:
        msg = (
            f"Ritme baca total {overall_wps:.2f} kata/detik di luar kisaran wajib "
            f"{wps_min:.1f}–{wps_max:.1f} kata/detik (total {total_words} kata dalam {total_duration_sec:.2f} dtk)."
        )
        if strict_wps:
            errors.append(msg)
        else:
            warnings.append(msg)

    # --- 4. Validasi Sinkronisasi scene_timeline.json (jika diberikan) ---
    if timeline is not None:
        base_world = timeline.get("base_world") if isinstance(timeline, dict) else None
        beat_actions = timeline.get("beat_actions") if isinstance(timeline, dict) else None
        if not isinstance(base_world, dict) or not isinstance(base_world.get("objects"), list):
            errors.append("scene_timeline.json tidak memiliki 'base_world.objects' yang valid.")
        else:
            obj_ids = {o.get("id") for o in base_world["objects"] if isinstance(o, dict)}
            if not isinstance(beat_actions, list):
                errors.append("scene_timeline.json tidak memiliki daftar 'beat_actions'.")
            else:
                action_bids = {a.get("beat_id") for a in beat_actions if isinstance(a, dict)}
                script_bids = {b.get("beat_id") for b in beats}
                missing_bids = sorted(script_bids - action_bids)
                if missing_bids:
                    errors.append(
                        f"scene_timeline.json kekurangan beat_actions untuk beat_id: {missing_bids}."
                    )
                for act in beat_actions:
                    bid = act.get("beat_id")
                    for anim in act.get("animations") or []:
                        target = anim.get("target")
                        if target not in obj_ids:
                            errors.append(
                                f"scene_timeline beat {bid}: target animasi '{target}' tidak ada di base_world.objects."
                            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "beat_count": len(beats),
            "total_words": total_words,
            "duration_sec": round(total_duration_sec, 3),
            "overall_wps": overall_wps,
            "wps_range": [wps_min, wps_max],
            "per_beat_wps": per_beat_wps,
        },
    }


def run_qc(video_id, *, strict_wps=True):
    """Muat JSON proyek dari output/<video_id>/, jalankan QC Sari, dan simpan qc_report.json."""
    out = OUTPUT_DIR / video_id
    script_path = out / "script.json"
    timeline_path = out / "scene_timeline.json"
    ts_path = out / "timestamps.json"
    pack_path = out / "style_pack.json"

    if not script_path.exists():
        raise FileNotFoundError(f"script.json tidak ditemukan: {script_path}")

    script = json.loads(script_path.read_text(encoding="utf-8"))
    timeline = json.loads(timeline_path.read_text(encoding="utf-8")) if timeline_path.exists() else None
    timestamps = json.loads(ts_path.read_text(encoding="utf-8")) if ts_path.exists() else None
    pack = json.loads(pack_path.read_text(encoding="utf-8")) if pack_path.exists() else None

    events.emit("sari", "work", "Memvalidasi ritme WPS, struktur, SFX, dan safe zone...", video_id=video_id)
    report = validate_project(script, timeline, timestamps, pack=pack, strict_wps=strict_wps)

    report_path = out / "qc_report.json"
    tmp = report_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(report_path)

    status_label = "LULUS" if report["passed"] else f"GAGAL ({len(report['errors'])} error)"
    events.emit(
        "sari",
        "say",
        f"QC {status_label} — {report['metrics']['overall_wps']} kata/detik, {report['metrics']['beat_count']} beat.",
        video_id=video_id,
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID video di folder output/<id>/")
    parser.add_argument(
        "--lenient-wps",
        action="store_true",
        help="Jadikan pelanggaran WPS sebagai warning (bukan error fatal)",
    )
    args = parser.parse_args()
    report = run_qc(args.id, strict_wps=not args.lenient_wps)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
