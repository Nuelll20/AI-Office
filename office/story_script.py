"""Rina menulis naskah; Sari memeriksa kesinambungannya."""

import json

from . import llm
from .story_context import check
from .story_planner import require_real


VERSION = 2

WRITER = """Kamu Rina, penulis naskah edukasi Informatika / Computer Science untuk video animasi 3D
pendek (45-75 detik, target pemula s/d mahasiswa IT). Baca brief asli dan SELURUH pedoman Agus.
Tulis dialog 2 tokoh yang renyah, mengalir alami, akurat secara ilmu komputer, dan mudah dipahami.
Gunakan bahasa brief (Indonesia kasual edukatif dengan istilah teknis CS yang tetap tepat).

Kontrak JSON tanpa field tambahan:
{
 "title":"judul",
 "description":"ringkasan",
 "hashtags":["#informatika","#computerscience","#coding"],
 "character_states":[
   {
     "id":"state_id",
     "character_id":"id_dari_bible",
     "description":"penampilan pada tahap ini"
   }
 ],
 "scenes":[
   {
     "id":1,
     "beat_id":"id_beat",
     "location":"id_lokasi_atau_null",
     "time_label":"penanda tahap alur (WAJIB pakai label jelas: Kasus Nyata, Penyebab, Pengetahuan, Jawaban & Solusi, Verifikasi, Solusi Praktis)",
     "action":"satu aksi atau demonstrasi visual 3D CS yang jelas",
     "characters":["id_tokoh"],
     "states":{"id_tokoh":"state_id"},
     "extras":["deskripsi figur latar anonim"],
     "props":["id_benda"],
     "conditions":["kondisi visual/teknis penting, misal layar error 404, paket terenkripsi"],
     "lines":[
       {"speaker":"id_tokoh_1","text":"Pertanyaan hook tajam dari Junior"},
       {"speaker":"id_tokoh_2","text":"Penjelasan jernih & ringkas dari Senior"}
     ]
   }
 ]
}

Aturan:
- Semua beat harus tercakup dalam urutan pedoman. Setiap scene memiliki SATU lokasi 3D CS dan satu
  fokus visual/konsep utama. Total ideal 5-7 scene agar durasi video pas 45-75 detik.
- Scene 1 WAJIB berupa OPENING CASE nyata (time_label 'Kasus Nyata', lokasi `case_opening`):
  Junior Dev langsung menghadapi insiden/kasus konkret di 3 detik pertama (bukan langsung tanya
  teori kering!), lalu Senior mengajak membedah penyebab dan solusinya.
- Setelah Opening Case, susun scene berurutan ke: Pengetahuan & Penyebab -> Mekanisme Teknis 3D ->
  Jawaban & Solusi Visual -> Solusi Praktis penutup yang menjawab langsung kasus di Scene 1.
- Utamakan dialog tek-tok natural antar 2 tokoh (Junior bertanya/terkejut/menyimpulkan, Senior
  menjelaskan analogi & konsep CS). Narator (speaker null) boleh dipakai singkat bila diperlukan.
- Setiap kalimat pendek, tajam, enak dibaca subtitle pop 1-2 kata. Maksimal 40-55 kata terucap
  per scene agar ritme cepat dan total video 45-75 detik.
- Gunakan istilah Computer Science yang benar (misal RAM, SSD, CPU, HTTP, HTTPS, TLS, DNS, hash,
  enkripsi, firewall, DDoS, Big-O, binary search, Git branch/merge) sambil langsung jelaskan
  maknanya lewat analogi konkret.
- Tokoh, lokasi, dan properti wajib berasal dari pedoman. Jangan menambah tokoh bernama atau
  properti penting di luar pedoman.
- states harus mencakup semua characters dalam scene. Pertahankan ciri identitas visual tetap.
- Setiap speaker dialog harus hadir di characters. speaker null berarti narator.
- Pastikan perpindahan konsep (dari masalah -> analogi -> mekanisme -> kesimpulan) tersampaikan
  jelas lewat ucapan/dialog, bukan hanya ditulis di field action.
- Jika ada previous_script dan revision_notes, perbaiki bagian yang bermasalah sambil
  mempertahankan akurasi teknis CS, brief, dan struktur 45-75 detik.
"""

REVIEWER = """Kamu Sari, editor kesinambungan & akurasi materi Computer Science untuk animasi 3D.
Bandingkan brief, pedoman Agus, dan naskah Rina. Ini pemeriksaan makna & akurasi ilmu komputer,
bukan sekadar format JSON.
Periksa:
1. Akurasi konsep Computer Science (tidak boleh menyebarkan konsep teknis yang salah, misal
   menyamakan hashing dengan enkripsi atau RAM dengan storage permanen).
2. Scene 1 WAJIB diawali OPENING CASE nyata yang kuat (bukan teori kering), lalu mengalir jelas ke
   Pengetahuan/Penyebab -> Jawaban & Solusi Visual -> Solusi Praktis, dengan ritme 45-75 detik.
3. Kesetiaan pada brief, seluruh beat pedoman, konsistensi tokoh/state/properti/lokasi 3D CS.
4. Kejelasan penghubung antara analogi sederhana dengan mekanisme teknis aslinya lewat ucapan.
Laporkan hanya masalah konkret yang mengganggu pemahaman, akurasi CS, atau produksi, disertai
usulan perbaikan yang dapat dilakukan.

Format persis:
{"approved":true,"issues":[]}

atau:
{
  "approved":false,
  "issues":[
    {
      "scene_id":1,
      "message":"masalah konkret dan usulan perbaikan"
    }
  ]
}

scene_id boleh null untuk masalah keseluruhan cerita.
approved true harus tanpa issues.
approved false harus memiliki sedikitnya satu issue.
"""

class ScriptReviewRequired(ValueError):
    pass


def fields(value, names, label):
    check(
        isinstance(value, dict)
        and set(value) == set(names.split()),
        f"Field {label} tidak sesuai kontrak.",
    )


def texts(values, label, limit=100):
    check(
        isinstance(values, list)
        and len(values) <= limit
        and all(
            isinstance(value, str)
            and 0 < len(value.strip()) <= 2000
            for value in values
        ),
        f"{label} harus daftar teks.",
    )


def compile_script(candidate, context):
    revision = context.get("next_script_revision", 1)

    check(
        type(revision) is int and revision >= 1,
        "Revisi naskah harus bilangan bulat positif.",
    )

    fields(
        candidate,
        "title description hashtags character_states scenes",
        "naskah",
    )

    for key in ("title", "description"):
        check(
            isinstance(candidate[key], str)
            and 0 < len(candidate[key].strip()) <= 2000,
            f"{key} tidak valid.",
        )

    texts(candidate["hashtags"], "hashtags", 12)

    check(
        all(
            value.startswith("#")
            and not any(character.isspace() for character in value)
            for value in candidate["hashtags"]
        ),
        "Format hashtag tidak valid.",
    )

    bible = context["story_bible"]

    cast = {item["id"] for item in bible["characters"]}
    locations = {item["id"] for item in bible["locations"]}
    props = {item["id"] for item in bible["props"]}

    beats = {
        item["id"]: index
        for index, item in enumerate(bible["beats"])
    }

    variants = candidate["character_states"]

    check(
        isinstance(variants, list) and len(variants) <= 200,
        "character_states harus daftar.",
    )

    states = {}

    for item in variants:
        fields(
            item,
            "id character_id description",
            "character_state",
        )

        identity = item["id"]

        import re

        check(
            isinstance(identity, str)
            and re.fullmatch(r"[a-z][a-z0-9_-]{0,49}", identity)
            and identity not in states,
            "ID state tidak valid/duplikat.",
        )

        check(
            isinstance(item["character_id"], str)
            and item["character_id"] in cast,
            "State merujuk tokoh yang tidak terdaftar.",
        )

        check(
            isinstance(item["description"], str)
            and 0 < len(item["description"].strip()) <= 2000,
            "Deskripsi state tidak valid.",
        )

        states[identity] = item["character_id"]

    scenes = candidate["scenes"]

    check(
        isinstance(scenes, list) and 1 <= len(scenes) <= 100,
        "Naskah perlu 1-100 scene.",
    )

    result = []
    coverage = set()
    order = []

    for number, scene in enumerate(scenes, 1):
        fields(
            scene,
            "id beat_id location time_label action characters "
            "states extras props conditions lines",
            "scene",
        )

        check(
            type(scene["id"]) is int and scene["id"] == number,
            "ID scene harus berurutan mulai 1.",
        )

        beat = scene["beat_id"]

        check(
            isinstance(beat, str) and beat in beats,
            "Beat scene tidak terdaftar.",
        )

        coverage.add(beat)
        order.append(beats[beat])

        for key in ("time_label", "action"):
            check(
                isinstance(scene[key], str)
                and 0 < len(scene[key].strip()) <= 2000,
                f"{key} scene tidak valid.",
            )

        location = scene["location"]

        check(
            location is None
            or (
                isinstance(location, str)
                and location in locations
            ),
            "Lokasi scene tidak terdaftar.",
        )

        for group, known in (
            ("characters", cast),
            ("props", props),
        ):
            values = scene[group]

            texts(values, group)

            check(
                len(values) == len(set(values))
                and set(values) <= known,
                f"Referensi {group} tidak valid.",
            )

        mapping = scene["states"]

        check(
            isinstance(mapping, dict)
            and set(mapping) == set(scene["characters"]),
            "Setiap tokoh scene harus memiliki state.",
        )

        for character_id, state_id in mapping.items():
            check(
                isinstance(state_id, str)
                and states.get(state_id) == character_id,
                "State scene tidak cocok dengan tokohnya.",
            )

        texts(scene["extras"], "extras", 20)
        texts(scene["conditions"], "conditions", 30)

        lines = scene["lines"]

        check(
            isinstance(lines, list) and len(lines) <= 30,
            "lines harus daftar.",
        )

        for line in lines:
            fields(line, "speaker text", "line")

            speaker = line["speaker"]

            check(
                speaker is None
                or (
                    isinstance(speaker, str)
                    and speaker in scene["characters"]
                ),
                "Pembicara tidak hadir dalam scene.",
            )

            check(
                isinstance(line["text"], str)
                and bool(line["text"].strip()),
                "Ucapan tidak boleh kosong.",
            )

        narration = " ".join(
            line["text"].strip()
            for line in lines
        )

        words = len(narration.split())

        check(
            words <= 60,
            f"Scene {number} melebihi 60 kata; pecah adegannya.",
        )

        seconds = round(max(2, words / 2.4 + 0.5), 2)

        result.append(
            {
                **scene,
                "narration": narration,
                "word_count": words,
                "estimated_duration_sec": seconds,
            }
        )

    check(
        coverage == set(beats)
        and order == sorted(order),
        "Semua beat harus tercakup sesuai urutan pedoman.",
    )

    duration = round(
        sum(scene["estimated_duration_sec"] for scene in result),
        2,
    )

    check(
        duration <= 600,
        "Estimasi melebihi 600 detik; ringkas naskah.",
    )

    target = context["brief"]["target_duration_sec"]

    if target is not None:
        check(
            target * 0.75 <= duration <= target * 1.2,
            f"Estimasi {duration} detik belum sesuai "
            f"target {target} detik.",
        )

    return {
        **candidate,
        "schema_version": 2,
        "bible_revision": context["bible_revision"],
        "script_revision": revision,
        "scenes": result,
        "estimated_duration_sec": duration,
    }


def review_script(candidate, context):
    require_real()

    request = {
        "brief": context["brief"]["raw_text"],
        "story_bible": context["story_bible"],
        "script": candidate,
    }

    report = llm.ask_json(
        REVIEWER,
        json.dumps(request, ensure_ascii=False),
        mock=lambda: None,
        max_tokens=3000,
    )

    fields(report, "approved issues", "laporan QC")

    check(
        type(report["approved"]) is bool,
        "QC approved harus boolean.",
    )

    issues = report["issues"]

    check(
        isinstance(issues, list) and len(issues) <= 100,
        "QC issues harus daftar.",
    )

    for issue in issues:
        fields(issue, "scene_id message", "issue QC")

        scene_id = issue["scene_id"]

        check(
            scene_id is None
            or (
                type(scene_id) is int
                and 1 <= scene_id <= len(candidate["scenes"])
            ),
            "Scene pada QC tidak valid.",
        )

        check(
            isinstance(issue["message"], str)
            and 0 < len(issue["message"].strip()) <= 2000,
            "Pesan QC tidak valid.",
        )

    check(
        report["approved"] == (len(issues) == 0),
        "Keputusan QC tidak sesuai daftar masalah.",
    )

    return report


def write_and_review(
    context,
    on_attempt,
    on_stage=lambda stage, attempt: None,
):
    require_real()

    request = {
        "brief": {
            "raw_text": context["brief"]["raw_text"],
            "language": context["brief"]["language"],
            "target_duration_sec": (
                context["brief"]["target_duration_sec"]
            ),
        },
        "story_bible": context["story_bible"],
    }

    if context.get("previous_script") is not None:
        request["previous_script"] = context["previous_script"]

        request["revision_notes"] = context.get(
            "revision_notes",
            "",
        )

    for attempt in range(1, 4):
        on_stage("write", attempt)

        candidate = llm.ask_json(
            WRITER,
            json.dumps(request, ensure_ascii=False),
            mock=lambda: None,
            max_tokens=10000,
        )

        report = None
        error = None
        compiled = None

        try:
            compiled = compile_script(candidate, context)

        except (ValueError, TypeError, KeyError) as exc:
            error = str(exc)

        if compiled is not None:
            on_stage("review", attempt)

            try:
                report = review_script(compiled, context)

            except Exception as exc:
                on_attempt(
                    attempt,
                    candidate,
                    None,
                    f"QC belum berhasil: {exc}",
                )

                raise

        on_attempt(
            attempt,
            candidate,
            report,
            error,
        )

        if (
            compiled is not None
            and report is not None
            and report["approved"]
            and not error
        ):
            return {
                **compiled,
                "qc": report,
                "writer_version": VERSION,
            }

        request["previous_candidate"] = candidate
        request["feedback"] = {
            "validation_error": error,
            "qc": report,
        }

    raise ScriptReviewRequired(
        "Naskah belum lolos setelah 3 kandidat. "
        "Periksa draft dan catatan QC yang tersimpan."
    )