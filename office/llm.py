"""Klien JSON AI Office mendukung Free Tier Cloud LLM (Gemini / Groq / OpenRouter / 9router).

Urutan prioritas otomatis (0 GB VRAM):
1. ROUTER_BASE_URL + ROUTER_API_KEY + ROUTER_MODEL (OpenRouter / 9router / endpoint OpenAI-compatible apa pun)
2. GEMINI_API_KEY (Google Gemini OpenAI-compatible endpoint, default gemini-2.5-flash)
3. GROQ_API_KEY (Groq OpenAI-compatible endpoint, default llama-3.3-70b-versatile)
4. Kosong semua -> MODE MOCK (tanpa biaya, untuk uji alur)
"""
import json
import math
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .config import env

_announced = False

GEMINI_OPENAI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"
GROQ_OPENAI_BASE = "https://api.groq.com/openai/v1"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _resolve_provider():
    """Kembalikan (provider_name, base_url, api_key, model) atau None jika tidak ada."""
    r_base = env("ROUTER_BASE_URL").strip().rstrip("/")
    r_key = env("ROUTER_API_KEY").strip()
    r_model = env("ROUTER_MODEL").strip()
    if any((r_base, r_key, r_model)):
        return "router", r_base, r_key, r_model

    g_key = env("GEMINI_API_KEY").strip()
    if g_key:
        g_model = env("GEMINI_MODEL", "gemini-2.5-flash").strip()
        return "gemini", GEMINI_OPENAI_BASE, g_key, g_model

    q_key = env("GROQ_API_KEY").strip()
    if q_key:
        q_model = env("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
        return "groq", GROQ_OPENAI_BASE, q_key, q_model

    return None


def is_mock():
    mode = env("LLM_MODE", "auto").strip().lower()

    if mode not in {"auto", "mock", "real"}:
        raise RuntimeError("LLM_MODE harus auto, mock, atau real.")

    if mode == "mock":
        return True

    if mode == "real":
        return False

    return _resolve_provider() is None


def settings():
    resolved = _resolve_provider()
    if not resolved:
        raise RuntimeError(
            "Lengkapi salah satu penyedia LLM gratis di .env: "
            "GEMINI_API_KEY, GROQ_API_KEY, atau (ROUTER_BASE_URL + ROUTER_API_KEY + ROUTER_MODEL)."
        )

    provider, base, key, model = resolved

    if not all((base, key, model)):
        raise RuntimeError(
            "Lengkapi ROUTER_BASE_URL, ROUTER_API_KEY, "
            "dan ROUTER_MODEL di .env."
        )

    url = urlsplit(base)

    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or (provider == "router" and not (url.path.endswith("/v1") or url.path.endswith("/openai")))
    ):
        raise RuntimeError(
            "ROUTER_BASE_URL harus alamat API OpenAI-compatible (berakhir /v1 atau /openai)."
        )

    try:
        timeout = float(env("ROUTER_TIMEOUT", "180"))

        if not math.isfinite(timeout) or not 1 <= timeout <= 600:
            raise ValueError

    except ValueError:
        raise RuntimeError(
            "ROUTER_TIMEOUT harus 1 sampai 600 detik."
        ) from None

    return base, key, model, timeout


def _extract_json(text):
    text = text.strip()

    fence = re.fullmatch(
        r"```(?:json)?\s*\n?(.*?)\n?```",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )

    if fence:
        text = fence.group(1).strip()

    try:
        result = json.loads(text)
    except ValueError:
        # Coba ekstrak blok JSON pertama bila model menyelipkan teks pengantar singkat
        start_obj = text.find("{")
        start_arr = text.find("[")
        candidates = [i for i in (start_obj, start_arr) if i != -1]
        if not candidates:
            raise
        start = min(candidates)
        end = text.rfind("}") if text[start] == "{" else text.rfind("]")
        if end <= start:
            raise
        result = json.loads(text[start : end + 1])

    if not isinstance(result, (dict, list)):
        raise ValueError("Respons harus objek atau array JSON.")

    return result


def _request(messages, max_tokens):
    base, key, model, timeout = settings()

    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "max_tokens": max_tokens,
    }

    request = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(
            payload,
            ensure_ascii=False,
        ).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        opener = urllib.request.build_opener(NoRedirect())

        with opener.open(request, timeout=timeout) as response:
            data = json.load(response)

    except urllib.error.HTTPError as exc:
        hints = {
            400: "Periksa kompatibilitas model dan parameter permintaan.",
            401: "Periksa API key LLM di .env.",
            403: "Periksa izin API key dan akses model.",
            404: "Periksa base URL dan ID model.",
            429: "Periksa kuota atau batas permintaan (rate limit) free tier.",
        }

        hint = hints.get(
            exc.code,
            "Periksa status dan log penyedia API LLM.",
        )

        raise RuntimeError(
            f"LLM API HTTP {exc.code}. {hint}"
        ) from None

    except (TimeoutError, urllib.error.URLError):
        raise RuntimeError(
            "Server LLM tidak terjangkau atau melewati batas waktu."
        ) from None

    except (ValueError, UnicodeError):
        raise RuntimeError(
            "Respons HTTP LLM bukan JSON yang valid."
        ) from None

    if not isinstance(data, dict) or data.get("error"):
        raise RuntimeError(
            "Penyedia LLM mengembalikan respons gagal."
        )

    choices = data.get("choices")

    if (
        not isinstance(choices, list)
        or not choices
        or not isinstance(choices[0], dict)
    ):
        raise RuntimeError(
            "Respons LLM tidak memiliki choices yang valid."
        )

    choice = choices[0]
    reason = choice.get("finish_reason")

    if reason == "length":
        raise RuntimeError(
            "Respons terpotong. Naikkan max_tokens "
            "atau ringkas permintaan."
        )

    if reason not in (None, "stop"):
        raise RuntimeError(
            "Model tidak menyelesaikan respons teks secara normal."
        )

    message = choice.get("message")
    content = (
        message.get("content")
        if isinstance(message, dict)
        else None
    )

    if isinstance(content, list):
        content = "".join(
            part["text"]
            for part in content
            if isinstance(part, dict)
            and part.get("type") == "text"
            and isinstance(part.get("text"), str)
        )

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError(
            "Model tidak mengembalikan isi teks."
        )

    return content


def ask_json(system, user, mock, max_tokens=3000):
    global _announced

    if is_mock():
        if not _announced:
            print("MODE MOCK: tidak memanggil API AI.")
            _announced = True

        return mock()

    if not isinstance(max_tokens, int) or max_tokens < 1:
        raise ValueError(
            "max_tokens harus bilangan bulat positif."
        )

    messages = [
        {
            "role": "system",
            "content": system + (
                "\nBalas HANYA dengan objek atau array JSON valid. "
                "Tanpa Markdown, komentar, atau penjelasan di luar JSON."
            ),
        },
        {
            "role": "user",
            "content": user,
        },
    ]

    for attempt in range(2):
        text = _request(messages, max_tokens)

        try:
            return _extract_json(text)

        except ValueError:
            if attempt == 0:
                print(
                    "Format JSON belum valid; mencoba sekali lagi..."
                )

                messages[1]["content"] = user + (
                    "\nPastikan jawaban berupa JSON lengkap "
                    "yang dapat diparsing."
                )

    raise RuntimeError(
        "Model belum menghasilkan JSON valid setelah dua percobaan."
    )
