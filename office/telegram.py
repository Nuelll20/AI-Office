import json
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .config import DATA_DIR, env

OFFSET_FILE = DATA_DIR / "tg_offset.txt"


def configured():
    return bool(env("TELEGRAM_BOT_TOKEN") and env("TELEGRAM_CHAT_ID"))


def _call(method, payload, timeout=30):
    url = f"https://api.telegram.org/bot{env('TELEGRAM_BOT_TOKEN')}/{method}"
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def send(text, *, chat_id=None):
    """Kirim pesan ke Telegram. Return True kalau sukses (tidak pernah raise)."""
    if not configured():
        return False
    try:
        target_chat = str(chat_id or env("TELEGRAM_CHAT_ID")).strip()
        _call("sendMessage", {"chat_id": target_chat, "text": text})
        return True
    except Exception as e:
        token = env("TELEGRAM_BOT_TOKEN")
        detail = str(e).replace(token, "***") if token else str(e)
        print(f"(Telegram gagal: {detail})")
        return False


def send_video(path, caption="", *, chat_id=None, timeout=180):
    """Kirim berkas video MP4 ke Telegram lewat sendVideo (multipart).

    Tidak mencetak token bot pada pesan error. Mengembalikan dict hasil API.
    """
    token = env("TELEGRAM_BOT_TOKEN").strip()
    target_chat = str(chat_id or env("TELEGRAM_CHAT_ID")).strip()
    if not token or not target_chat:
        raise RuntimeError("TELEGRAM_BOT_TOKEN atau TELEGRAM_CHAT_ID belum diisi di .env.")

    video_path = Path(path)
    if not video_path.exists():
        raise FileNotFoundError(f"Berkas video tidak ditemukan: {video_path}")
    size_bytes = video_path.stat().st_size
    if size_bytes == 0:
        raise ValueError(f"Berkas video kosong: {video_path}")
    if size_bytes > 50 * 1024 * 1024:
        raise ValueError("Ukuran video melebihi batas 50 MB Telegram Bot API.")

    boundary = "AI_Office_TG_" + uuid.uuid4().hex
    fields = [
        ("chat_id", target_chat),
        ("supports_streaming", "true"),
    ]
    if caption:
        fields.append(("caption", str(caption)[:1024]))

    parts = []
    for name, value in fields:
        parts.append(
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f'{value}\r\n'.encode("utf-8")
        )
    parts.append(
        (
            f'--{boundary}\r\n'
            f'Content-Disposition: form-data; name="video"; filename="{video_path.name}"\r\n'
            f'Content-Type: video/mp4\r\n\r\n'
        ).encode("utf-8")
    )
    parts.append(video_path.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    url = f"https://api.telegram.org/bot{token}/sendVideo"
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Telegram sendVideo gagal (HTTP {exc.code}).") from None
    except (urllib.error.URLError, OSError):
        raise RuntimeError("Telegram sendVideo gagal: koneksi bermasalah.") from None

    if not isinstance(data, dict) or not data.get("ok"):
        code = data.get("error_code") if isinstance(data, dict) else "-"
        raise RuntimeError(f"Telegram sendVideo ditolak (kode {code}).")
    return data["result"]


def _offset():
    try:
        return int(OFFSET_FILE.read_text())
    except Exception:
        return 0


def wait_reply(timeout_sec=600):
    """Tunggu 1 pesan teks dari chat bos. Return teks atau None."""
    end = time.time() + timeout_sec
    chat = str(env("TELEGRAM_CHAT_ID"))
    while time.time() < end:
        try:
            wait = int(max(1, min(20, end - time.time())))
            res = _call("getUpdates", {"offset": _offset(), "timeout": wait}, timeout=wait + 10)
        except Exception as e:
            print(f"(getUpdates gagal: {e})")
            time.sleep(3)
            continue
        for u in res.get("result", []):
            OFFSET_FILE.write_text(str(u["update_id"] + 1))
            m = u.get("message") or {}
            if str(m.get("chat", {}).get("id")) == chat and m.get("text"):
                return m["text"]
    return None
