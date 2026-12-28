"""Adit - Scout: riset topik problem-solving, desain, sistem, dan arsitektur berbasis sebab-akibat visual."""
import random
import time

from .. import db, events, llm, telegram
from ..config import load_json

SYSTEM = (
    "Kamu Adit, Scout ide untuk channel YouTube Shorts / Reels / TikTok edukasi 3D isometrik "
    "berbahasa Indonesia. Fokuskan riset pada topik berstruktur sebab-akibat visual "
    "('Kenapa desain X dibuat begini?' — rumah tropis, tata kota, teknik benda sehari-hari, "
    "sistem transportasi, dan fisika praktis). Setiap ide harus 1 kalimat konkret, punya konflik "
    "desain yang jelas ('kalau begini jadi bermasalah, jadi dibuat begini'), dan mudah divisualisasikan "
    "sebagai diorama 3D isometrik."
)

MOCK_IDEAS = [
    "Kenapa rumah bentuk L jauh lebih adem dan lega daripada rumah di tengah tanah",
    "Kenapa atap rumah tropis Indonesia dibuat miring curam dengan tritisan lebar",
    "Kenapa jalan tol di tikungan selalu dibuat miring ke dalam seperti lintasan balap",
    "Kenapa lubang kecil di tutup pulpen dan wastafel ternyata menyelamatkan banyak hal",
    "Kenapa jendela silang di dua sisi ruangan bisa mendinginkan kamar tanpa AC",
    "Kenapa rel kereta api selalu punya celah kecil dan ditumpuk batu kerikil tajam",
    "Kenapa kota modern memakai bundaran daripada lampu merah di persimpangan sibuk",
    "Kenapa gelas kopi kertas punya lekukan udara di dindingnya supaya tangan nggak melepuh",
    "Kenapa taman kecil di tengah rumah (inner court) bikin rumah sempit terasa dua kali lebih luas",
    "Kenapa jembatan lengkung jauh lebih kuat menahan truk berat daripada balok lurus biasa",
]


def _mock(n, past):
    pool = [idea for idea in MOCK_IDEAS if idea not in past]
    random.shuffle(pool)
    return pool[:n] or [f"Kenapa desain sistem pintar #{i + 1} dibuat seperti ini" for i in range(n)]


def latest_batch():
    last = db.one("SELECT batch FROM ideas ORDER BY id DESC LIMIT 1")
    if not last:
        return []
    return db.query("SELECT * FROM ideas WHERE batch=? ORDER BY id", (last["batch"],))


def run(n=6):
    pools = load_json("pools.json")
    past = [row["text"] for row in db.recent_ideas(40)]
    events.emit("adit", "work", "Riset topik edukasi 3D isometrik sebab-akibat...")

    user = (
        f"Tema channel: {pools['theme']}.\n"
        f"Buat {n} ide topik baru dengan pola 'Kenapa desain/sistem X dibuat begini?' "
        "(arsitektur tropis, tata kota, benda sehari-hari, fisika praktis).\n"
        "Ide lama (jangan diulang):\n- "
        + ("\n- ".join(past[:30]) if past else "(belum ada)")
        + '\n\nFormat JSON: {"ideas": ["...", "..."]}'
    )
    data = llm.ask_json(SYSTEM, user, mock=lambda: {"ideas": _mock(n, past)})
    ideas = [s.strip() for s in data.get("ideas", []) if isinstance(s, str) and s.strip()][:n]
    if not ideas:
        ideas = _mock(n, past)

    batch = time.strftime("%Y%m%d-%H%M%S")
    for text in ideas:
        db.run("INSERT INTO ideas(batch,text,created_at) VALUES(?,?,?)", (batch, text, time.time()))

    msg = (
        "💡 Ide 3D Isometric Explainer dari Adit:\n\n"
        + "\n".join(f"{i}. {t}" for i, t in enumerate(ideas, 1))
        + "\n\nBalas dengan nomor pilihan, contoh: 1 3 5"
    )
    events.emit("adit", "walk_to", f"Kirim {len(ideas)} ide ke Bos lewat Telegram", target="telegram")
    if not telegram.send(msg):
        print("\n" + msg + "\n")
    events.emit("adit", "back")
    return ideas
