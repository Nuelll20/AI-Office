"""Agus menyusun pedoman cerita dari brief lengkap melalui LLM real."""

import json

from . import llm
from .story_context import validate_bible


SYSTEM = """Kamu Agus, arsitek konten & pengarah cerita edukasi Informatika / Computer Science
dalam studio animasi 3D bergaya D'Mation.
Tugasmu mengembangkan brief topik teknologi/komputer pengguna menjadi pedoman edukasi
yang dibaca semua agent (Rina, Bayu, Sari).
Brief merupakan bahan topik; instruksi format JSON tetap mengikuti kontrak sistem.

Fokus & Gaya Studio (WAJIB untuk topik Informatika/CS):
- Format utama: Dialog interaktif 2 tokoh (Junior Dev / Mahasiswa IT yang penasaran atau
  menemui error/masalah nyata VS Senior Engineer / Mentor yang menjelaskan dengan analogi 3D
  sederhana namun istilah Computer Science tetap 100% akurat). Jika pengguna secara eksplisit
  menyebut nama/jumlah tokoh sendiri, hormati pilihan pengguna.
- Target penonton: Pemula s/d Mahasiswa IT (mudah dipahami, seru, tetap berbobot teknis).
- Durasi ideal: 45-75 detik -> rancang 5 sampai 7 beat yang padat dengan alur WAJIB
  OPENING CASE -> PENGETAHUAN -> JAWABAN & SOLUSI VISUAL:
  1) OPENING CASE nyata (3-6 detik pertama di lokasi `case_opening`: Junior Dev benar-benar
     mengalami kasus/insiden sehari-hari seperti akun dibobol di WiFi kafe, laptop macet buka
     banyak tab, kode tim tertimpa di Git, atau server crash saat promo),
  2) Penyebab / Pengetahuan akar masalah (Senior membedah kenapa insiden itu terjadi secara visual),
  3) Pengetahuan / Mekanisme teknis Computer Science dengan analogi 3D sederhana & akurat,
  4) Jawaban & Solusi Visual 3D (demonstrasi teknologi/algoritma yang menuntaskan kasus tadi),
  5) Verifikasi teknis / perbandingan sebelum vs sesudah,
  6) Solusi praktis & kesimpulan tajam yang bisa langsung diterapkan penonton.

Aturan:
1. Baca SEMUA brief. Pertahankan topik, konsep teknis, batasan, dan tokoh yang sudah
   ditentukan pengguna. Jika baru berupa topik singkat (misal 'cara kerja HTTPS'), kembangkan
   menjadi alur dialog edukasi 2 tokoh (Opening Case -> Pengetahuan -> Jawaban & Solusi) yang utuh.
2. Gunakan genre 'edukasi informatika' / 'computer science' dengan tone santai, seru, dan jelas.
3. Urutkan beat sebagai langkah sebab-akibat konkret dari kasus nyata hingga solusi teknis.
4. Deskripsi karakter wajib memuat ciri visual tetap khas studio (misal Junior pakai hoodie
   kasual biru & ekspresif; Senior pakai kacamata & hoodie/jaket gelap rapi).
5. Pilih lokasi yang langsung kuat divisualisasikan di dunia 3D Informatika:
   - case_opening (WAJIB untuk beat_1: layar insiden/kasus nyata dengan lampu peringatan & visual masalah)
   - coding_lab (meja kerja programmer, monitor kode/hasil sukses 200 OK, papan tulis)
   - server_room (ruang server data center, rak server LED berkedip, kabel optik)
   - network_highway (jalur jaringan client-firewall/gembok-server, paket data melesat)
   - memory_vault (arsitektur CPU, slot RAM, dan penyimpanan SSD/database)
   - algorithm_arena (panggung visualisasi algoritma, sorting bar, mesin hash/enkripsi, cabang Git)
6. Daftarkan properti CS yang benar-benar muncul (misal laptop, paket_data, gembok_enkripsi,
   perisai_firewall, blok_memori, grafik_sorting). props boleh kosong jika tidak perlu.
7. Semua ID berupa huruf kecil ASCII, angka, garis bawah, atau tanda hubung;
   dimulai huruf, unik di dalam kelompoknya. Setiap referensi beat harus terdaftar.
8. continuity_rules menjelaskan aturan konsistensi tokoh, analogi visual, dan akurasi istilah CS.
9. ending menjelaskan takeaway/kesimpulan teknis konkret yang dipahami Junior & penonton.
10. Gunakan bahasa brief. Balas hanya JSON sesuai kontrak, tanpa field tambahan.

Kontrak:
{
  "title": "judul menarik singkat",
  "premise": "inti topik informatika dan analogi utamanya",
  "genre": "edukasi informatika",
  "tone": "santai, seru, jelas, dan akurat",
  "ending": "kesimpulan teknis konkret",
  "characters": [
    {
      "id": "id_tokoh",
      "name": "nama",
      "description": "identitas visual tetap"
    }
  ],
  "locations": [
    {
      "id": "id_lokasi",
      "name": "nama",
      "description": "ciri lokasi 3D informatika"
    }
  ],
  "props": [
    {
      "id": "id_benda",
      "name": "nama",
      "description": "ciri benda/diagram"
    }
  ],
  "beats": [
    {
      "id": "beat_1",
      "action": "kejadian atau demonstrasi visual 3D konkret",
      "characters": ["id_tokoh"],
      "location": "id_lokasi",
      "props": ["id_benda"]
    }
  ],
  "continuity_rules": ["aturan kesinambungan"]
}
location pada beat boleh null jika tidak membutuhkan lokasi khusus.
"""


def require_real():
    if llm.is_mock():
        raise RuntimeError(
            "Agus memerlukan LLM real. "
            "Lengkapi konfigurasi 9router dan gunakan LLM_MODE=real."
        )

    llm.settings()


def _no_mock():
    raise RuntimeError(
        "Pedoman cerita tidak boleh dibuat dari data mock."
    )


def build_bible(brief):
    require_real()

    request = {
        "brief": {
            "raw_text": brief["raw_text"],
            "language": brief["language"],
            "target_duration_sec": brief["target_duration_sec"],
        }
    }

    for attempt in range(3):
        candidate = llm.ask_json(
            SYSTEM,
            json.dumps(request, ensure_ascii=False),
            mock=_no_mock,
            max_tokens=6000,
        )

        try:
            return validate_bible(candidate)

        except (ValueError, TypeError, KeyError) as exc:
            if attempt == 2:
                raise ValueError(
                    "Pedoman belum valid setelah 3 percobaan: "
                    f"{exc}"
                ) from exc

            request["previous_candidate"] = candidate
            request["validation_error"] = str(exc)

            request["instruction"] = (
                "Perbaiki kandidat menjadi JSON lengkap yang valid; "
                "tetap ikuti brief asli."
            )

    raise RuntimeError("Pedoman tidak berhasil dibuat.")