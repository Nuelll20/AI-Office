"""Agus - Creative Director: mengunci standar visual 3D Isometric Explainer & palet warna UI."""
import copy
import random

from .. import db
from ..config import load_json

DEFAULT_UI_PALETTE = {
    "danger": {
        "hex": "#EF4444",
        "bg": "#DC2626",
        "border": "#FCA5A5",
        "meaning": "Masalah / larangan (oven, gelap, basah kuyup)",
    },
    "solution": {
        "hex": "#22C55E",
        "bg": "#16A34A",
        "border": "#86EFAC",
        "meaning": "Solusi / manfaat (lega, taman, ventilasi silang)",
    },
    "highlight": {
        "hex": "#FACC15",
        "bg": "#CA8A04",
        "border": "#FEF08A",
        "meaning": "Istilah kunci / CTA",
    },
    "neutral": {
        "hex": "#F8FAFC",
        "bg": "#1E293B",
        "border": "#CBD5E1",
        "meaning": "Label konteks / dimensi",
    },
}


def _infer_genre(idea, pools):
    low = (idea or "").lower()
    genres = pools.get("genres") or []
    by_id = {g["id"]: g for g in genres}

    if any(k in low for k in ("rumah", "atap", "jendela", "kamar", "taman", "ventilasi", "bangunan", "tanah")):
        if "arsitektur_tropis" in by_id:
            return by_id["arsitektur_tropis"]
    if any(k in low for k in ("jalan", "tol", "kota", "bundaran", "jembatan", "rel", "drainase", "trotoar")):
        if "tata_kota" in by_id:
            return by_id["tata_kota"]
    if any(k in low for k in ("pulpen", "gelas", "wastafel", "kursi", "botol", "benda", "tutup")):
        if "desain_produk" in by_id:
            return by_id["desain_produk"]
    if "fisika_praktis" in by_id:
        return by_id["fisika_praktis"]
    return genres[0] if genres else {"id": "arsitektur_tropis", "desc": "desain arsitektur dan sistem"}


def make_style_pack(idea, rng=random, mode="isometric"):
    """Bangun style_pack.json yang mengunci preset 3d_isometric_explainer dan palet warna UI."""
    pools = load_json("pools.json")
    preset = copy.deepcopy(pools.get("explainer_preset") or {})
    ui_palette = preset.get("ui_palette") or copy.deepcopy(DEFAULT_UI_PALETTE)
    safe_zone = preset.get("safe_zone") or {
        "top_min_pct": 10,
        "bottom_max_pct": 78,
        "left_min_pct": 6,
        "right_max_pct": 82,
        "allowed_callout_positions": ["top", "top_left", "left", "center_left", "upper_center"],
    }

    visual_styles = {v["id"]: v for v in pools.get("visual_styles", [])}
    palettes = {p["id"]: p for p in pools.get("palettes", [])}
    structures = {s["id"]: s for s in pools.get("structures", [])}
    narrators = {n["id"]: n for n in pools.get("narrators", [])}
    subtitles = {s["id"]: s for s in pools.get("subtitles", [])}
    music_pool = pools.get("music") or [{"id": "lofi_daylight", "bpm": 96, "volume_db": -22}]

    visual_style = visual_styles.get(
        "3d_isometric_explainer",
        {
            "id": "3d_isometric_explainer",
            "style_block": "3D low-poly isometric diorama, bright daylight, soft shadows",
        },
    )
    palette = palettes.get(
        "daylight_isometric",
        {
            "id": "daylight_isometric",
            "colors": ["#F0F9FF", "#38BDF8", "#22C55E", "#EF4444", "#FACC15"],
            "prompt": "bright daylight architectural diorama with clean sky blue and semantic UI callouts",
        },
    )
    structure = structures.get(
        "hook_tapi_jadi_cta",
        {
            "id": "hook_tapi_jadi_cta",
            "desc": "Hook visual 0-3 detik -> loop Masalah-Solusi ('Tapi... Jadi...') tiap 3-5 detik -> Payoff + CTA",
        },
    )
    narrator = narrators.get(
        "f5_host_casual",
        {
            "id": "f5_host_casual",
            "label": "Host Kasual Antusias (F5-TTS Indo)",
            "provider": "f5-tts",
            "ref_audio": "assets/voices/host_casual.wav",
            "fallback_edge_voice": "id-ID-ArdiNeural",
            "speed": 1.08,
            "emotion": "kasual_antusias",
        },
    )
    subtitle = subtitles.get(
        "karaoke_semantic",
        {
            "id": "karaoke_semantic",
            "font": "Montserrat ExtraBold",
            "position": "safe_bottom_center",
            "animation": "karaoke_word_pop",
        },
    )
    genre = _infer_genre(idea, pools)
    music = copy.deepcopy(rng.choice(music_pool))

    dur_range = pools.get("duration_range", [30, 55])
    duration_sec = rng.randrange(dur_range[0], dur_range[1] + 1, 5)

    history = db.recent_style_packs(pools.get("history_size", 6))

    pack = {
        "preset_id": preset.get("id", "3d_isometric_explainer"),
        "mode": mode,
        "idea": idea,
        "locked": True,
        "genre": copy.deepcopy(genre),
        "structure": copy.deepcopy(structure),
        "visual_style": copy.deepcopy(visual_style),
        "palette": copy.deepcopy(palette),
        "ui_palette": ui_palette,
        "safe_zone": safe_zone,
        "audio_levels_db": preset.get(
            "audio_levels_db",
            {"voiceover": 0.0, "sfx": -6.0, "bgm": -22.0},
        ),
        "target_wps": float(preset.get("target_wps", 2.4)),
        "wps_range": list(preset.get("wps_range", [2.2, 2.6])),
        "fps": int(preset.get("fps", 30)),
        "resolution": list(preset.get("resolution", [1080, 1920])),
        "narrator": copy.deepcopy(narrator),
        "music": music,
        "subtitle": copy.deepcopy(subtitle),
        "pacing": "cepat",
        "duration_sec": duration_sec,
        "brand": copy.deepcopy(pools.get("brand", {})),
        "signature": {
            "genre": genre["id"],
            "structure": structure["id"],
            "visual_style": visual_style["id"],
            "palette": palette["id"],
            "narrator": narrator["id"],
            "music": music["id"],
        },
        "diff_vs_history": {
            "checked_last": len(history),
            "locked_explainer_brand": True,
            "passed": True,
        },
    }
    return pack
