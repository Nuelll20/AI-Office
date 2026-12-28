"""Rina - Writer: menulis script.json pola 'Hook -> (Tapi -> Jadi) -> Payoff + CTA' gaya kasual Indonesia."""
from .. import llm
from ..config import load_json

VALID_BEAT_TYPES = ("hook", "problem", "solution", "payoff", "cta")
VALID_COLORS = ("danger", "solution", "highlight", "neutral")
SAFE_POSITIONS = ("top", "top_left", "left", "center_left", "upper_center")

SYSTEM = (
    "Kamu Rina, penulis naskah video edukasi 3D isometrik berbahasa Indonesia untuk Shorts/Reels/TikTok.\n"
    "ATURAN WAJIB:\n"
    "1. Gunakan pola ritme cepat: Hook (0-3 detik, type='hook') -> Loop Masalah-Solusi "
    "(type='problem' diawali 'Tapi...' / masalah nyata, LANGSUNG diikuti type='solution' diawali 'Jadi...' / solusi visual) "
    "tiap 3-5 detik -> Payoff (type='payoff') -> CTA singkat (type='cta').\n"
    "2. Gaya bahasa Indonesia kasual, mengalir, komunikatif ('kamu', 'nggak', 'kepanggang', 'lega', 'bikin').\n"
    "3. Target kecepatan baca 2.4 kata/detik (setiap beat idealnya 8-14 kata agar pas 3.5-5.5 detik).\n"
    "4. Setiap beat WAJIB punya:\n"
    "   - highlight_words: 1-3 kata/frasa persis yang muncul di teks, diberi warna konteks: "
    "'danger' (merah: masalah/larangan), 'solution' (hijau: solusi/manfaat), 'highlight' (kuning: istilah kunci/CTA).\n"
    "   - callout: badge singkat maks 32 karakter dengan style ('danger'|'solution'|'highlight'|'neutral') "
    "dan position HANYA dari ['top', 'top_left', 'left', 'center_left', 'upper_center'] agar aman dari tombol Reels/TikTok.\n"
    "   - sfx_cue: HANYA pilih dari daftar SFX yang disediakan."
)


def _valid_sfx_names():
    try:
        sfx_map = load_json("sfx_map.json")
        cues = sfx_map.get("cues") or {}
        if cues:
            return list(cues.keys())
    except OSError:
        pass
    return [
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


def _default_sfx_for_type(beat_type, index):
    mapping = {
        "hook": "thud_drop",
        "problem": "error_buzz" if index % 2 == 1 else "sizzle_heat",
        "solution": "slide_whoosh" if index % 2 == 0 else "ding_success",
        "payoff": "confetti_cheer",
        "cta": "chime_cta",
    }
    return mapping.get(beat_type, "pop_in")


def _mock_script(idea):
    low = (idea or "").lower()
    if any(k in low for k in ("rumah", "tanah", "ventilasi", "atap", "taman", "l")):
        return {
            "title": "Kenapa Rumah L Lebih Nyaman",
            "target_wps": 2.4,
            "beats": [
                {
                    "beat_id": 1,
                    "type": "hook",
                    "text": "Kalau kamu bangun rumah di tengah tanah, sisanya cuma jadi 4 lajur sempit yang nggak kepakai.",
                    "highlight_words": [
                        {"word": "4", "color": "danger"},
                        {"word": "nggak kepakai", "color": "danger"},
                    ],
                    "callout": {"label": "contoh: tanah 15 x 20 m", "style": "neutral", "position": "top"},
                    "sfx_cue": "thud_drop",
                },
                {
                    "beat_id": 2,
                    "type": "problem",
                    "text": "Tapi kalau rumah kotak itu kamu geser mepet pojok belakang, ruang tengahnya jadi gelap dan panas kayak oven.",
                    "highlight_words": [
                        {"word": "gelap", "color": "danger"},
                        {"word": "panas kayak oven", "color": "danger"},
                    ],
                    "callout": {"label": "pengap & kayak oven", "style": "danger", "position": "top_left"},
                    "sfx_cue": "sizzle_heat",
                },
                {
                    "beat_id": 3,
                    "type": "solution",
                    "text": "Jadi bangunannya kamu bentuk huruf L di pojok tanah supaya sisa lahannya menyatu jadi satu taman lega.",
                    "highlight_words": [
                        {"word": "huruf L", "color": "highlight"},
                        {"word": "taman lega", "color": "solution"},
                    ],
                    "callout": {"label": "taman lega", "style": "solution", "position": "left"},
                    "sfx_cue": "slide_whoosh",
                },
                {
                    "beat_id": 4,
                    "type": "problem",
                    "text": "Tapi waktu hujan deras turun, teras terbuka bisa bikin lantai dalam rumah basah kuyup kena tampias.",
                    "highlight_words": [
                        {"word": "hujan deras", "color": "danger"},
                        {"word": "basah kuyup", "color": "danger"},
                    ],
                    "callout": {"label": "kena tampias hujan", "style": "danger", "position": "top_left"},
                    "sfx_cue": "rain_loop",
                },
                {
                    "beat_id": 5,
                    "type": "solution",
                    "text": "Jadi kamu panjangkan atap tritisan dan pasang jendela dua sisi supaya angin masuk bebas lewat ventilasi silang.",
                    "highlight_words": [
                        {"word": "atap tritisan", "color": "solution"},
                        {"word": "ventilasi silang", "color": "solution"},
                    ],
                    "callout": {"label": "ventilasi silang", "style": "solution", "position": "left"},
                    "sfx_cue": "wind_gust",
                },
                {
                    "beat_id": 6,
                    "type": "payoff",
                    "text": "Hasilnya setiap kamar dapat cahaya alami, sirkulasi udara lancar, dan rumah terasa jauh lebih luas dan adem.",
                    "highlight_words": [
                        {"word": "cahaya alami", "color": "solution"},
                        {"word": "luas dan adem", "color": "solution"},
                    ],
                    "callout": {"label": "terang & adem alami", "style": "solution", "position": "upper_center"},
                    "sfx_cue": "confetti_cheer",
                },
                {
                    "beat_id": 7,
                    "type": "cta",
                    "text": "Menurut kamu, rumah impian lebih cocok bentuk L atau kotak? Tulis pendapatmu di kolom komentar ya!",
                    "highlight_words": [
                        {"word": "bentuk L", "color": "highlight"},
                        {"word": "kolom komentar", "color": "highlight"},
                    ],
                    "callout": {"label": "tulis di komentar!", "style": "highlight", "position": "top"},
                    "sfx_cue": "chime_cta",
                },
            ],
            "description": "Kenapa rumah bentuk L jauh lebih lega, terang, dan adem dibanding rumah di tengah tanah? Simak penjelasan 3D isometriknya!",
            "hashtags": ["#shorts", "#arsitektur", "#rumahtropis", "#desainrumah", "#edukasi3d"],
        }

    topic_clean = (idea or "Kenapa desain ini dibuat begini").strip().rstrip(".")
    short_title = topic_clean[:68]
    return {
        "title": short_title,
        "target_wps": 2.4,
        "beats": [
            {
                "beat_id": 1,
                "type": "hook",
                "text": f"Pernah nggak kamu kepikiran, {topic_clean[0].lower() + topic_clean[1:] if len(topic_clean) > 1 else topic_clean}?",
                "highlight_words": [{"word": "kepikiran", "color": "highlight"}],
                "callout": {"label": "fakta desain pintar", "style": "neutral", "position": "top"},
                "sfx_cue": "thud_drop",
            },
            {
                "beat_id": 2,
                "type": "problem",
                "text": "Kalau desainnya dibikin lurus biasa tanpa perhitungan, beban dan panas bakal numpuk lalu cepat rusak.",
                "highlight_words": [
                    {"word": "numpuk", "color": "danger"},
                    {"word": "cepat rusak", "color": "danger"},
                ],
                "callout": {"label": "cepat rusak", "style": "danger", "position": "top_left"},
                "sfx_cue": "error_buzz",
            },
            {
                "beat_id": 3,
                "type": "solution",
                "text": "Jadi para insinyur menggeser sudut strukturnya supaya tekanan tersebar rata dan jauh lebih stabil.",
                "highlight_words": [
                    {"word": "tersebar rata", "color": "solution"},
                    {"word": "lebih stabil", "color": "solution"},
                ],
                "callout": {"label": "tekanan tersebar rata", "style": "solution", "position": "left"},
                "sfx_cue": "slide_whoosh",
            },
            {
                "beat_id": 4,
                "type": "problem",
                "text": "Tapi saat cuaca ekstrem datang, bagian sambungan yang sempit masih rawan macet dan boros perawatan.",
                "highlight_words": [
                    {"word": "cuaca ekstrem", "color": "danger"},
                    {"word": "rawan macet", "color": "danger"},
                ],
                "callout": {"label": "rawan macet", "style": "danger", "position": "top_left"},
                "sfx_cue": "sizzle_heat",
            },
            {
                "beat_id": 5,
                "type": "solution",
                "text": "Jadi ditambahkan ruang gerak khusus dan jalur aliran yang bikin sistemnya tetap aman sepanjang tahun.",
                "highlight_words": [
                    {"word": "ruang gerak khusus", "color": "solution"},
                    {"word": "tetap aman", "color": "solution"},
                ],
                "callout": {"label": "aman sepanjang tahun", "style": "solution", "position": "left"},
                "sfx_cue": "ding_success",
            },
            {
                "beat_id": 6,
                "type": "payoff",
                "text": "Hasilnya hal yang kelihatannya sepele ini bikin aktivitas kita tiap hari jauh lebih aman dan efisien.",
                "highlight_words": [
                    {"word": "aman dan efisien", "color": "solution"},
                ],
                "callout": {"label": "efisien & tahan lama", "style": "solution", "position": "upper_center"},
                "sfx_cue": "confetti_cheer",
            },
            {
                "beat_id": 7,
                "type": "cta",
                "text": "Desain benda sehari-hari apa lagi yang bikin kamu penasaran? Tulis di komentar buat kita bedah bareng!",
                "highlight_words": [
                    {"word": "komentar", "color": "highlight"},
                    {"word": "bedah bareng", "color": "highlight"},
                ],
                "callout": {"label": "request di komentar!", "style": "highlight", "position": "top"},
                "sfx_cue": "chime_cta",
            },
        ],
        "description": f"{topic_clean}. Penjelasan 3D isometrik singkat dan mudah dipahami.",
        "hashtags": ["#shorts", "#desain", "#edukasi3d", "#tahukahkamu"],
    }


def _normalize_script(data, idea, pack):
    valid_sfx = set(_valid_sfx_names())
    raw_beats = data.get("beats") if isinstance(data, dict) else None
    if not isinstance(raw_beats, list) or not raw_beats:
        data = _mock_script(idea)
        raw_beats = data["beats"]

    normalized = []
    for idx, b in enumerate(raw_beats, start=1):
        if not isinstance(b, dict):
            continue
        text = str(b.get("text") or "").strip()
        if not text:
            continue
        btype = str(b.get("type") or "").strip().lower()
        if btype not in VALID_BEAT_TYPES:
            if idx == 1:
                btype = "hook"
            elif idx == len(raw_beats):
                btype = "cta"
            else:
                btype = "problem" if idx % 2 == 0 else "solution"

        highlights = []
        for hw in b.get("highlight_words") or []:
            if isinstance(hw, dict) and str(hw.get("word") or "").strip():
                color = str(hw.get("color") or "highlight").strip().lower()
                if color not in VALID_COLORS:
                    color = "highlight"
                highlights.append({"word": str(hw["word"]).strip(), "color": color})

        raw_callout = b.get("callout")
        callout = None
        if isinstance(raw_callout, dict) and str(raw_callout.get("label") or "").strip():
            c_style = str(raw_callout.get("style") or "neutral").strip().lower()
            if c_style not in VALID_COLORS:
                c_style = "danger" if btype == "problem" else ("solution" if btype == "solution" else "neutral")
            c_pos = str(raw_callout.get("position") or "top").strip().lower()
            if c_pos not in SAFE_POSITIONS:
                c_pos = "left" if btype == "solution" else "top"
            callout = {
                "label": str(raw_callout["label"]).strip()[:40],
                "style": c_style,
                "position": c_pos,
            }

        sfx = str(b.get("sfx_cue") or "").strip()
        if sfx not in valid_sfx:
            sfx = _default_sfx_for_type(btype, idx)

        normalized.append(
            {
                "beat_id": idx,
                "type": btype,
                "text": text,
                "highlight_words": highlights,
                "callout": callout,
                "sfx_cue": sfx,
            }
        )

    if not normalized:
        return _mock_script(idea)

    # Pastikan beat pertama bertipe hook
    normalized[0]["type"] = "hook"

    # Pastikan setiap problem langsung diikuti solution (aturan struktur Sari)
    repaired = []
    for i, beat in enumerate(normalized):
        repaired.append(beat)
        if beat["type"] == "problem":
            next_type = normalized[i + 1]["type"] if i + 1 < len(normalized) else None
            if next_type != "solution":
                repaired.append(
                    {
                        "beat_id": 0,
                        "type": "solution",
                        "text": "Jadi solusinya cukup ubah tata letak dan buka jalur sirkulasinya biar langsung terasa lega.",
                        "highlight_words": [{"word": "langsung terasa lega", "color": "solution"}],
                        "callout": {"label": "solusi lebih lega", "style": "solution", "position": "left"},
                        "sfx_cue": "ding_success",
                    }
                )

    for idx, beat in enumerate(repaired, start=1):
        beat["beat_id"] = idx

    target_wps = float(data.get("target_wps") or pack.get("target_wps") or 2.4)
    title = str(data.get("title") or idea[:68]).strip()[:70]
    description = str(data.get("description") or f"{title} — penjelasan 3D isometrik.").strip()
    hashtags = data.get("hashtags")
    if not isinstance(hashtags, list) or not hashtags:
        hashtags = ["#shorts", "#edukasi3d", "#desain", "#arsitektur"]

    return {
        "schema": "isometric_script_v1",
        "title": title,
        "target_wps": round(target_wps, 2),
        "beats": repaired,
        "description": description,
        "hashtags": [str(h) for h in hashtags],
        # Kompatibilitas mundur dengan pipeline/UI lama yang membaca `scenes`
        "scenes": [{"id": b["beat_id"], "narration": b["text"]} for b in repaired],
    }


def write_script(idea, pack):
    """Hasilkan script.json dengan pola Hook -> (Tapi -> Jadi) -> Payoff + CTA."""
    sfx_list = _valid_sfx_names()
    target_wps = float(pack.get("target_wps", 2.4))
    dur = int(pack.get("duration_sec", 40))
    n_beats = max(6, min(9, round(dur / 5.5)))

    user = (
        f"Topik: {idea}\n"
        f"Genre: {pack.get('genre', {}).get('desc', 'edukasi desain & sistem')}\n"
        f"Target durasi: ~{dur} detik ({n_beats} beats), target kecepatan baca: {target_wps} kata/detik.\n"
        f"Daftar sfx_cue yang VALID: {sfx_list}\n"
        f"Daftar callout.position yang AMAN: {list(SAFE_POSITIONS)}\n\n"
        "Struktur WAJIB:\n"
        "- beat 1: type='hook' (masalah/pertanyaan pemancing 0-3 detik)\n"
        "- minimal 2 pasang berurutan: type='problem' -> LANGSUNG diikuti type='solution' ('Tapi... Jadi...')\n"
        "- 1 beat type='payoff' (hasil akhir positif)\n"
        "- beat terakhir: type='cta' (ajakan komentar singkat)\n\n"
        "Format JSON WAJIB:\n"
        '{"title": "...", "target_wps": 2.4, "beats": ['
        '{"beat_id": 1, "type": "hook", "text": "...", '
        '"highlight_words": [{"word": "...", "color": "danger"}], '
        '"callout": {"label": "...", "style": "neutral", "position": "top"}, '
        '"sfx_cue": "thud_drop"}], '
        '"description": "...", "hashtags": ["#shorts", "..."]}'
    )

    data = llm.ask_json(SYSTEM, user, mock=lambda: _mock_script(idea))
    return _normalize_script(data, idea, pack)
