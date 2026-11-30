"""Notifikasi progress singkat ke Telegram setiap tahap produksi selesai.

Aman untuk dijalankan di semua worker: jika Telegram belum dikonfigurasi
atau jaringan sedang bermasalah, fungsi ini tidak pernah menggagalkan job.
"""
from . import db, telegram


def notify_stage(video_id, stage_title, detail="", *, video=None, force=False):
    """Kirim pesan progress singkat ke chat pemilik cerita di Telegram."""
    if not telegram.configured():
        return False

    try:
        record = video if isinstance(video, dict) else db.get_video(video_id)
        brief = (record or {}).get("brief") or {}
        tg_meta = brief.get("telegram") or {}
        chat_id = tg_meta.get("chat_id")
        if not force and (brief.get("source") != "telegram" or not chat_id):
            return False
        bible = (record or {}).get("story_bible") or {}
        title = bible.get("title") or (record or {}).get("idea") or video_id
        short_title = str(title).strip().splitlines()[0][:64]

        lines = [f"📌 Progress {video_id} — {short_title}", stage_title]
        if detail:
            lines.append(str(detail)[:220])
        return bool(telegram.send("\n".join(lines), chat_id=chat_id))
    except Exception as exc:
        print(f"Catatan: gagal mengirim notif progress Telegram ({video_id}): {exc}", flush=True)
        return False
