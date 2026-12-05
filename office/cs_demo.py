"""Generator episode contoh Informatika / Computer Science (Dialog 2 Tokoh, 45-75 dtk).

Membuat 1 pekerjaan siap-render (`cs-https-01`: "Kenapa Ada Ikon Gembok di HTTPS?")
di database SQLite untuk langsung menguji seluruh dunia 3D CS baru:
- coding_lab (monitor HTTPS & kode)
- network_highway (Client Laptop <-> Gembok Emas HTTPS <-> Server + paket data melesat)
- algorithm_arena (Mesin Enkripsi/Hash 3D)
- server_room (Data Center 4 rak server LED berkedip)
"""
import argparse
import json
import time
from contextlib import closing

from . import db


def seed_cs_https_episode(video_id="cs-https-01"):
    """Simpan episode contoh Informatika 6 scene (~55 dtk) siap render via Remotion Toon3D."""
    db.init()
    bible = {
        "title": "Akun Dibobol di WiFi Kafe? Ini Fungsi HTTPS!",
        "premise": (
            "Opening Case: Bimo panik karena akun bank-nya langsung dibobol usai login lewat WiFi kafe gratis. "
            "Kak Nadia lalu membedah penyebabnya (HTTP biasa tanpa gembok), menjelaskan pengetahuan enkripsi TLS "
            "secara 3D, lalu memperlihatkan solusi visual HTTPS & langkah praktis sebelum login."
        ),
        "genre": "edukasi informatika",
        "tone": "santai, seru, jelas, dan akurat",
        "ending": "Bimo paham penyebab kebocoran di HTTP biasa dan selalu memastikan ikon gembok HTTPS sebelum login.",
        "characters": [
            {
                "id": "junior_bimo",
                "name": "Bimo",
                "description": "Mahasiswa informatika laki-laki muda ramah, rambut rapi gelap, memakai hoodie biru kasual, ekspresif dan penuh rasa ingin tahu.",
            },
            {
                "id": "senior_nadia",
                "name": "Kak Nadia",
                "description": "Senior software engineer wanita berkacamata bulat, rambut disanggul rapi, memakai jaket kerja abu gelap rapi, sabar dan cerdas.",
            },
        ],
        "locations": [
            {"id": "case_opening", "name": "Opening Case WiFi Kafe", "description": "Panggung insiden kasus nyata dengan layar peringatan merah NOT SECURE & akun dibobol."},
            {"id": "coding_lab", "name": "Lab Coding", "description": "Studio programmer modern dengan monitor HTTPS 200 OK menyala."},
            {"id": "network_highway", "name": "Jalur Jaringan Internet", "description": "Jalur 3D Client menuju Server dengan aliran paket data."},
            {"id": "algorithm_arena", "name": "Arena Enkripsi", "description": "Ruang mesin enkripsi dan kunci kriptografi 3D."},
            {"id": "server_room", "name": "Data Center Server", "description": "Ruang server dengan rak LED berkedip dan kabel optik."},
        ],
        "props": [
            {"id": "paket_data", "name": "Paket Data", "description": "Kubus paket data yang dikirim lewat jaringan."},
            {"id": "gembok_https", "name": "Gembok HTTPS", "description": "Ikon gembok emas enkripsi TLS."},
        ],
        "beats": [
            {"id": "beat_1", "action": "Opening Case: Bimo panik karena akun bank-nya dibobol setelah login di WiFi kafe gratis pada situs HTTP biasa.", "characters": ["junior_bimo", "senior_nadia"], "location": "case_opening", "props": []},
            {"id": "beat_2", "action": "Penyebab: paket data HTTP polos berjalan terbuka di jalur jaringan dan langsung dibaca hacker.", "characters": ["junior_bimo", "senior_nadia"], "location": "network_highway", "props": ["paket_data"]},
            {"id": "beat_3", "action": "Pengetahuan enkripsi TLS: teks rahasia masuk mesin enkripsi 3D dan berubah jadi kode acak.", "characters": ["junior_bimo", "senior_nadia"], "location": "algorithm_arena", "props": ["gembok_https"]},
            {"id": "beat_4", "action": "Jawaban & Solusi HTTPS: paket data terkunci gembok emas meluncur aman dari client ke server.", "characters": ["junior_bimo", "senior_nadia"], "location": "network_highway", "props": ["paket_data", "gembok_https"]},
            {"id": "beat_5", "action": "Verifikasi di data center server: hanya server asli yang punya kunci privat untuk membuka data.", "characters": ["junior_bimo", "senior_nadia"], "location": "server_room", "props": ["gembok_https"]},
            {"id": "beat_6", "action": "Solusi Praktis di lab coding: Bimo melihat monitor HTTPS hijau aman dan paham kebiasaan cek gembok sebelum login.", "characters": ["junior_bimo", "senior_nadia"], "location": "coding_lab", "props": []},
        ],
        "continuity_rules": [
            "Bimo selalu mengenakan hoodie biru dan Kak Nadia selalu berkacamata bulat.",
            "HTTP biasa divisualisasikan dengan paket merah/terbuka, sedangkan HTTPS dengan gembok emas terkunci.",
        ],
    }

    character_states = [
        {"id": "bimo_hoodie", "character_id": "junior_bimo", "description": "Mahasiswa IT laki-laki muda berhoodie biru"},
        {"id": "nadia_mentor", "character_id": "senior_nadia", "description": "Senior engineer wanita berkacamata bulat dan baju kerja rapi"},
    ]

    scenes = [
        {
            "id": 1,
            "beat_id": "beat_1",
            "location": "case_opening",
            "time_label": "Kasus Nyata",
            "action": "Opening Case di WiFi kafe: Bimo panik melihat peringatan NOT SECURE dan akun bank dibobol, lalu Kak Nadia langsung memeriksa alamat HTTP-nya.",
            "props": [],
            "conditions": ["Layar insiden kasus nyata menampilkan WiFi publik NOT SECURE dan password bocor"],
            "lines": [
                {"speaker": "junior_bimo", "text": "Waduh Kak! Aku baru login pakai WiFi kafe gratis, eh akun bank-ku langsung dibobol! Padahal password-ku udah rumit!"},
                {"speaker": "senior_nadia", "text": "Lihat link-nya, Bimo! Kamu login di situs HTTP biasa tanpa gembok — ini yang bikin datamu langsung terbaca!"},
            ],
            "asset_refs": {
                "actors": ["character:junior_bimo:bimo_hoodie", "character:senior_nadia:nadia_mentor"],
                "props": [],
                "background": "location:case_opening",
            },
            "visual": {
                "shot": "medium",
                "camera": {"motion": "push_in", "focus": None},
                "lighting": {"mode": "dark", "description": "Pencahayaan insiden merah-amber dramatis"},
                "composition": "Bimo panik di kiri, Kak Nadia sigap di kanan di bawah layar insiden kasus nyata",
                "actors": [
                    {"asset_id": "character:junior_bimo:bimo_hoodie", "x": 0.34, "y": 0.66, "scale": 0.82, "facing": "right", "visible": True, "expression": "panik kaget dan khawatir"},
                    {"asset_id": "character:senior_nadia:nadia_mentor", "x": 0.66, "y": 0.64, "scale": 0.84, "facing": "left", "visible": True, "expression": "tegas dan sigap"},
                ],
                "props": [],
                "actions": [],
            },
        },
        {
            "id": 2,
            "beat_id": "beat_2",
            "location": "network_highway",
            "time_label": "Penyebab",
            "action": "Di jalur jaringan internet, paket data HTTP biasa meluncur terbuka menuju server dan rawan disadap hacker.",
            "props": ["paket_data"],
            "conditions": ["HTTP biasa tanpa enkripsi rawan sadap hacker"],
            "lines": [
                {"speaker": "senior_nadia", "text": "Bayangkan kamu mengirim kartu pos terbuka lewat WiFi umum. Hacker di tengah jaringan bisa langsung membaca isinya!"},
                {"speaker": "junior_bimo", "text": "Waduh, gawat juga ya kalau lagi login akun bank di kafe!"},
            ],
            "asset_refs": {
                "actors": ["character:junior_bimo:bimo_hoodie", "character:senior_nadia:nadia_mentor"],
                "props": ["prop:paket_data"],
                "background": "location:network_highway",
            },
            "visual": {
                "shot": "wide",
                "camera": {"motion": "push_in", "focus": None},
                "lighting": {"mode": "dark", "description": "Pencahayaan jaringan peringatan merah"},
                "composition": "Dua tokoh di bawah jalur jaringan Client ke Server",
                "actors": [
                    {"asset_id": "character:junior_bimo:bimo_hoodie", "x": 0.34, "y": 0.66, "scale": 0.82, "facing": "right", "visible": True, "expression": "kaget dan khawatir"},
                    {"asset_id": "character:senior_nadia:nadia_mentor", "x": 0.66, "y": 0.64, "scale": 0.84, "facing": "left", "visible": True, "expression": "serius menjelaskan"},
                ],
                "props": [],
                "actions": [],
            },
        },
        {
            "id": 3,
            "beat_id": "beat_3",
            "location": "algorithm_arena",
            "time_label": "Pengetahuan TLS",
            "action": "Di arena enkripsi 3D, Kak Nadia menunjukkan mesin enkripsi TLS yang mengacak teks menjadi kode rahasia.",
            "props": ["gembok_https"],
            "conditions": ["Mesin enkripsi mengubah plain text menjadi ciphertext"],
            "lines": [
                {"speaker": "senior_nadia", "text": "Nah, di HTTPS ada protokol TLS. Sebelum dikirim, datamu diacak lewat enkripsi menjadi kode rahasia yang mustahil ditebak."},
                {"speaker": "junior_bimo", "text": "Ohhh, berarti walau paketnya dicegat di tengah jalan, isinya cuma huruf acak?"},
            ],
            "asset_refs": {
                "actors": ["character:junior_bimo:bimo_hoodie", "character:senior_nadia:nadia_mentor"],
                "props": ["prop:gembok_https"],
                "background": "location:algorithm_arena",
            },
            "visual": {
                "shot": "medium",
                "camera": {"motion": "push_in", "focus": None},
                "lighting": {"mode": "warm", "description": "Panggung teknologi berkilau"},
                "composition": "Mesin enkripsi berputar di atas kedua tokoh",
                "actors": [
                    {"asset_id": "character:junior_bimo:bimo_hoodie", "x": 0.34, "y": 0.66, "scale": 0.82, "facing": "right", "visible": True, "expression": "tersenyum paham dan antusias"},
                    {"asset_id": "character:senior_nadia:nadia_mentor", "x": 0.66, "y": 0.64, "scale": 0.84, "facing": "left", "visible": True, "expression": "tersenyum hangat"},
                ],
                "props": [],
                "actions": [],
            },
        },
        {
            "id": 4,
            "beat_id": "beat_4",
            "location": "network_highway",
            "time_label": "Jawaban & Solusi",
            "action": "Di jalur jaringan internet HTTPS, paket data berlapis gembok emas meluncur aman dari client ke server.",
            "props": ["paket_data", "gembok_https"],
            "conditions": ["HTTPS aktif dengan gembok emas terkunci"],
            "lines": [
                {"speaker": "senior_nadia", "text": "Tepat sekali! Ikon gembok HTTPS menandakan jalur client dan server sudah terenkripsi aman."},
                {"speaker": "junior_bimo", "text": "Keren! Terus gimana server bisa membaca lagi kode acaknya?"},
            ],
            "asset_refs": {
                "actors": ["character:junior_bimo:bimo_hoodie", "character:senior_nadia:nadia_mentor"],
                "props": ["prop:paket_data", "prop:gembok_https"],
                "background": "location:network_highway",
            },
            "visual": {
                "shot": "wide",
                "camera": {"motion": "push_in", "focus": None},
                "lighting": {"mode": "day", "description": "Pencahayaan jaringan aman biru emas"},
                "composition": "Gembok emas HTTPS berputar di tengah jalur paket",
                "actors": [
                    {"asset_id": "character:junior_bimo:bimo_hoodie", "x": 0.34, "y": 0.66, "scale": 0.82, "facing": "right", "visible": True, "expression": "ceria dan penasaran"},
                    {"asset_id": "character:senior_nadia:nadia_mentor", "x": 0.66, "y": 0.64, "scale": 0.84, "facing": "left", "visible": True, "expression": "bangga dan ramah"},
                ],
                "props": [],
                "actions": [],
            },
        },
        {
            "id": 5,
            "beat_id": "beat_5",
            "location": "server_room",
            "time_label": "Verifikasi Server",
            "action": "Di ruang server data center yang hijau menyala, Kak Nadia menjelaskan kunci privat yang hanya dimiliki server asli.",
            "props": ["gembok_https"],
            "conditions": ["Data center sehat dengan lampu LED hijau"],
            "lines": [
                {"speaker": "senior_nadia", "text": "Browser mengunci data pakai kunci publik, dan cuma server asli yang menyimpan kunci privat untuk membukanya."},
            ],
            "asset_refs": {
                "actors": ["character:junior_bimo:bimo_hoodie", "character:senior_nadia:nadia_mentor"],
                "props": ["prop:gembok_https"],
                "background": "location:server_room",
            },
            "visual": {
                "shot": "medium",
                "camera": {"motion": "push_in", "focus": None},
                "lighting": {"mode": "day", "description": "Cahaya ruang server modern"},
                "composition": "Rak server LED hijau di belakang kedua tokoh",
                "actors": [
                    {"asset_id": "character:junior_bimo:bimo_hoodie", "x": 0.34, "y": 0.66, "scale": 0.82, "facing": "right", "visible": True, "expression": "fokus dan kagum"},
                    {"asset_id": "character:senior_nadia:nadia_mentor", "x": 0.66, "y": 0.64, "scale": 0.84, "facing": "left", "visible": True, "expression": "tegas dan ramah"},
                ],
                "props": [],
                "actions": [],
            },
        },
        {
            "id": 6,
            "beat_id": "beat_6",
            "location": "coding_lab",
            "time_label": "Solusi Praktis",
            "action": "Kembali di lab coding dengan monitor HTTPS hijau aman, Bimo tersenyum puas menutup penjelasan.",
            "props": [],
            "conditions": ["Monitor menampilkan status 200 OK HTTPS SAFE"],
            "lines": [
                {"speaker": "junior_bimo", "text": "Pantas saja! Mulai sekarang wajib cek ikon gembok HTTPS dulu sebelum ketik password!"},
                {"speaker": "senior_nadia", "text": "Mantap! Di dunia informatika, keamanan selalu dimulai dari kebiasaan kecil."},
            ],
            "asset_refs": {
                "actors": ["character:junior_bimo:bimo_hoodie", "character:senior_nadia:nadia_mentor"],
                "props": [],
                "background": "location:coding_lab",
            },
            "visual": {
                "shot": "medium",
                "camera": {"motion": "push_in", "focus": None},
                "lighting": {"mode": "warm", "description": "Cahaya hangat penutup di lab coding"},
                "composition": "Bimo dan Kak Nadia tersenyum di depan monitor HTTPS hijau",
                "actors": [
                    {"asset_id": "character:junior_bimo:bimo_hoodie", "x": 0.34, "y": 0.66, "scale": 0.82, "facing": "right", "visible": True, "expression": "bahagia dan bersemangat"},
                    {"asset_id": "character:senior_nadia:nadia_mentor", "x": 0.66, "y": 0.64, "scale": 0.84, "facing": "left", "visible": True, "expression": "tersenyum bangga"},
                ],
                "props": [],
                "actions": [],
            },
        },
    ]

    board = {
        "schema_version": 3,
        "video_id": video_id,
        "title": bible["title"],
        "bible_revision": 1,
        "script_revision": 1,
        "planner_version": 1,
        "source_hash": "cs-https-demo-v1",
        "style": {"id": "dmation_toon3d_cs"},
        "assets": {
            "character:junior_bimo:bimo_hoodie": {"kind": "character", "name": "Bimo"},
            "character:senior_nadia:nadia_mentor": {"kind": "character", "name": "Kak Nadia"},
            "location:case_opening": {"kind": "location", "name": "Opening Case WiFi Kafe"},
            "location:coding_lab": {"kind": "location", "name": "Lab Coding"},
            "location:network_highway": {"kind": "location", "name": "Jalur Jaringan Internet"},
            "location:algorithm_arena": {"kind": "location", "name": "Arena Enkripsi"},
            "location:server_room": {"kind": "location", "name": "Data Center Server"},
        },
        "scenes": scenes,
    }

    script = {
        "script_revision": 1,
        "title": bible["title"],
        "description": bible["premise"],
        "hashtags": ["#informatika", "#computerscience", "#https", "#cybersecurity"],
        "character_states": character_states,
        "scenes": scenes,
    }

    brief = {
        "source": "cli",
        "raw_text": "Jelaskan cara kerja HTTPS dan kenapa ada ikon gembok di browser lewat dialog 2 tokoh informatika.",
        "language": "id",
        "target_duration_sec": 55,
    }

    now = time.time()
    with closing(db._conn()) as conn:
        with conn:
            conn.execute(
                """
                INSERT INTO videos (
                    id, idea, status, style_pack, brief, story_bible, bible_revision,
                    script, scenes, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    idea=excluded.idea,
                    status=excluded.status,
                    style_pack=excluded.style_pack,
                    brief=excluded.brief,
                    story_bible=excluded.story_bible,
                    bible_revision=excluded.bible_revision,
                    script=excluded.script,
                    scenes=excluded.scenes,
                    updated_at=excluded.updated_at
                """,
                (
                    video_id,
                    bible["title"],
                    "storyboard_ready",
                    json.dumps({"id": "dmation_toon3d_cs"}, ensure_ascii=False),
                    json.dumps(brief, ensure_ascii=False),
                    json.dumps(bible, ensure_ascii=False),
                    1,
                    json.dumps(script, ensure_ascii=False),
                    json.dumps(board, ensure_ascii=False),
                    now,
                    now,
                ),
            )
    return video_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", default="cs-https-01", help="ID pekerjaan demo CS (default cs-https-01)")
    args = parser.parse_args()
    vid = seed_cs_https_episode(args.id)
    print(f"EPISODE DEMO INFORMATIKA SIAP: {vid} (6 scene, dialog Bimo & Kak Nadia)")


if __name__ == "__main__":
    main()
