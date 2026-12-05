"""Orchestrator & klien resmi Gemini 3.8 TTS untuk dubbing AI-Office.

Fitur utama:
- **Model Failover Orchestrator otomatis:** memakai urutan model TTS aktif
  (`gemini-3.8-flash-tts` -> `gemini-3.8-flash-lite-tts`, dapat diatur via `GEMINI_TTS_MODELS`).
  Begitu satu model terkena limit kuota (HTTP 429 / RESOURCE_EXHAUSTED), orchestrator
  menandai model tersebut dalam cooldown lokal (`data/tts_orchestrator_state.json`) dan
  **langsung berpindah otomatis** ke model berikutnya tanpa buang waktu retry berulang!
- **Multi-key rotation (opsional):** mendukung `GEMINI_API_KEY` tunggal maupun daftar
  `GEMINI_API_KEYS=key1,key2` bila suatu saat ingin memakai lebih dari satu proyek.
- **Identitas suara konsisten lintas-scene:** suara dasar tiap tokoh tetap sama
  (`Enzo`, `Puck`, `Leda`, `Sulafat`, `Orus`, `Gacrux`, `Vindemiatrix`) walaupun model
  berpindah dari `gemini-3.8-flash-tts` ke `gemini-3.8-flash-lite-tts`.
- **Interactions API v1beta:** mendukung `google-genai` SDK bila terpasang, dengan fallback
  REST API standar tanpa dependensi ekstra.
"""
import argparse
import base64
import json
import re
import struct
import time
from pathlib import Path
from urllib import error, request

from .config import DATA_DIR, env

DEFAULT_MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")
DEFAULT_MODEL = DEFAULT_MODELS[0]
INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
STATE_PATH = DATA_DIR / "tts_orchestrator_state.json"

_LAST_CALL_MONOTONIC = 0.0
_RPD_COOLDOWN_SEC = 30 * 60   # 30 menit cooldown saat terdeteksi limit harian/kuota habis
_RPM_COOLDOWN_SEC = 65        # 65 detik cooldown saat terdeteksi limit per-menit


def configured():
    """Cek apakah minimal satu GEMINI_API_KEY tersedia dan provider TTS tidak dimatikan."""
    provider = (env("TTS_PROVIDER", "auto") or "auto").strip().lower()
    if provider == "edge":
        return False
    return bool(resolve_api_keys())


def resolve_api_keys(explicit_key=None):
    """Kumpulkan daftar API key unik dari parameter, GEMINI_API_KEYS, dan GEMINI_API_KEY."""
    keys = []
    if explicit_key and str(explicit_key).strip():
        keys.append(str(explicit_key).strip())
    raw_multi = (env("GEMINI_API_KEYS") or "").strip()
    if raw_multi:
        for item in raw_multi.split(","):
            val = item.strip()
            if val and val not in keys:
                keys.append(val)
    single = (env("GEMINI_API_KEY") or "").strip()
    if single and single not in keys:
        keys.append(single)
    return keys


def resolve_model_chain(explicit_model=None):
    """Susun daftar berurutan model TTS untuk failover otomatis."""
    chain = []
    if explicit_model and str(explicit_model).strip():
        chain.append(str(explicit_model).strip())

    raw_chain = (env("GEMINI_TTS_MODELS") or "").strip()
    if raw_chain:
        for item in raw_chain.split(","):
            val = item.strip()
            if val and val not in chain:
                chain.append(val)

    single_env = (env("GEMINI_TTS_MODEL") or "").strip()
    if single_env and single_env not in chain:
        chain.append(single_env)

    for fallback in DEFAULT_MODELS:
        if fallback not in chain:
            chain.append(fallback)
    return chain


def _slot_id(model_name, key_index):
    return f"{model_name}#k{key_index}"


def _load_state():
    if not STATE_PATH.exists():
        return {}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(state):
    try:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(STATE_PATH)
    except OSError:
        pass


def reset_orchestrator_state():
    """Hapus catatan cooldown model (berguna saat kuota sudah reset atau untuk pengujian)."""
    try:
        STATE_PATH.unlink(missing_ok=True)
    except OSError:
        pass


def _is_slot_cooled_down(state, slot, now_ts):
    entry = state.get(slot)
    if not isinstance(entry, dict):
        return False
    return float(entry.get("until", 0.0)) > now_ts


def _mark_slot_cooldown(state, slot, seconds, reason):
    state[slot] = {
        "until": time.time() + max(5.0, float(seconds)),
        "reason": str(reason)[:240],
        "marked_at": time.time(),
    }
    _save_state(state)


def _is_quota_error(message, status_code=None):
    if status_code == 429:
        return True
    low = str(message or "").lower()
    return any(tok in low for tok in ("429", "resource_exhausted", "quota", "rate limit", "too many requests"))


def _is_daily_limit(message):
    low = str(message or "").lower()
    return any(tok in low for tok in ("perday", "per day", "daily", "rpd", "quota exceeded"))


def _parse_retry_delay_seconds(detail, default_wait):
    m = re.search(r"retry(?:Delay| in)\D+(\d+(?:\.\d+)?)\s*s", str(detail or ""), re.I)
    if m:
        try:
            return max(2.0, min(65.0, float(m.group(1)) + 1.0))
        except ValueError:
            pass
    return default_wait


def voice_for_speaker(speaker, actor_specs, base_actor_specs=None):
    """Pilih nama suara Gemini 3.8 TTS yang konsisten lintas-scene untuk tiap tokoh/narator."""
    if not speaker:
        return env("GEMINI_TTS_VOICE_NARRATOR", "Enzo") or "Enzo"

    sp_low = str(speaker).lower()
    spec = (base_actor_specs or {}).get(speaker) or (actor_specs or {}).get(speaker) or {}
    if spec.get("species") == "fish":
        return env("GEMINI_TTS_VOICE_CHILD_BOY", "Puck") or "Puck"

    # Peran khusus studio Informatika / CS (Junior vs Senior/Mentor vs Bot)
    if any(k in sp_low for k in ("junior", "bimo", "mahasiswa", "pemula")):
        return env("GEMINI_TTS_VOICE_JUNIOR", "Puck") or "Puck"
    if any(k in sp_low for k in ("bot", "ai", "assistant")):
        return env("GEMINI_TTS_VOICE_BOT", "Zephyr") or "Zephyr"

    age = spec.get("age", "adult")
    is_female = bool(spec.get("is_female", False))

    if age == "child":
        if is_female:
            return env("GEMINI_TTS_VOICE_CHILD_GIRL", "Leda") or "Leda"
        return env("GEMINI_TTS_VOICE_CHILD_BOY", "Puck") or "Puck"
    if age == "elder":
        if is_female:
            return env("GEMINI_TTS_VOICE_ELDER_FEMALE", "Vindemiatrix") or "Vindemiatrix"
        return env("GEMINI_TTS_VOICE_ELDER_MALE", "Gacrux") or "Gacrux"
    if is_female:
        return env("GEMINI_TTS_VOICE_FEMALE", "Sulafat") or "Sulafat"
    return env("GEMINI_TTS_VOICE_MALE", "Orus") or "Orus"


def style_for_emotion(emotion, is_narrator=False, spec=None):
    """Susun arahan gaya suara bahasa Indonesia natural untuk `speech_metadata`."""
    role = "warm Indonesian storyteller narration" if is_narrator else "natural expressive Indonesian dialogue"
    if spec and spec.get("species") == "humanoid":
        if spec.get("age") == "child":
            role = "expressive 9-year-old Indonesian child speaking naturally"
        elif spec.get("is_female"):
            role = "warm gentle Indonesian mother speaking softly and clearly"
        elif spec.get("age") == "elder":
            role = "wise warm elderly Indonesian voice"
        else:
            role = "warm encouraging Indonesian adult speaking clearly"

    mood_map = {
        "sad": "gentle, slightly sorrowful, heartfelt, tender pace",
        "sleepy": "soft, hushed, calm nighttime storytelling tone",
        "excited": "joyful, bright, proud, energetic and heartfelt",
        "determined": "confident, steady, inspiring and sincere",
        "warm": "warm, comforting, reassuring and kind",
        "neutral": "clear, natural, engaging conversational tone",
    }
    mood = mood_map.get(emotion or "neutral", mood_map["neutral"])
    return f"{role}, {mood}, fluent Indonesian pronunciation"


def _pcm_to_wav(pcm_bytes, sample_rate=24000, bits_per_sample=16, channels=1):
    data_size = len(pcm_bytes)
    byte_rate = sample_rate * channels * (bits_per_sample // 8)
    block_align = channels * (bits_per_sample // 8)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    return header + pcm_bytes


def _ensure_wav_bytes(raw_bytes, mime_type=""):
    if raw_bytes.startswith(b"RIFF") and b"WAVE" in raw_bytes[:16]:
        return raw_bytes
    rate = 24000
    bits = 16
    for part in (mime_type or "").split(";"):
        part = part.strip().lower()
        if part.startswith("rate="):
            try:
                rate = int(part.split("=", 1)[1])
            except ValueError:
                pass
        elif part.startswith("audio/l"):
            try:
                bits = int(part.split("l", 1)[1])
            except ValueError:
                pass
    return _pcm_to_wav(raw_bytes, sample_rate=rate, bits_per_sample=bits)


def _extract_audio_from_rest(payload):
    """Ambil blok audio terakhir dari respons JSON Interactions API."""
    audio_b64 = None
    mime_type = "audio/wav"
    for step in payload.get("steps") or []:
        if step.get("type") != "model_output":
            continue
        for item in step.get("content") or []:
            if item.get("type") == "audio" and item.get("data"):
                audio_b64 = item["data"]
                mime_type = item.get("mime_type") or mime_type
    if not audio_b64:
        for item in payload.get("outputs") or []:
            if item.get("type") == "audio" and item.get("data"):
                audio_b64 = item["data"]
                mime_type = item.get("mime_type") or mime_type
    if not audio_b64:
        raise RuntimeError("Respons Gemini TTS tidak berisi data audio.")
    return base64.b64decode(audio_b64), mime_type


def _call_single_model(model_name, key, input_payload, gen_config, timeout=90):
    """Satu panggilan ke model TTS tertentu (SDK bila tersedia -> fallback REST v1beta)."""
    global _LAST_CALL_MONOTONIC

    # 1. Coba google-genai SDK resmi bila terpasang
    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
        _LAST_CALL_MONOTONIC = time.monotonic()
        interaction = client.interactions.create(
            model=model_name,
            input=input_payload,
            response_format={"type": "audio"},
            generation_config=gen_config,
        )
        out_audio = getattr(interaction, "output_audio", None)
        if out_audio and getattr(out_audio, "data", None):
            data = out_audio.data
            raw_bytes = base64.b64decode(data) if isinstance(data, str) else bytes(data)
            mime_type = getattr(out_audio, "mime_type", None) or "audio/wav"
            return raw_bytes, mime_type
    except ImportError:
        pass
    except Exception as exc:
        if _is_quota_error(exc):
            raise RuntimeError(f"Gemini TTS HTTP 429 ({model_name}): {exc}") from exc

    # 2. Jalur REST Interactions API v1beta
    body = json.dumps({
        "model": model_name,
        "input": input_payload,
        "response_format": {"type": "audio"},
        "generation_config": gen_config,
    }).encode("utf-8")
    req = request.Request(
        INTERACTIONS_URL,
        data=body,
        headers={
            "x-goog-api-key": key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        _LAST_CALL_MONOTONIC = time.monotonic()
        with request.urlopen(req, timeout=timeout) as resp:
            parsed = json.loads(resp.read().decode("utf-8"))
        return _extract_audio_from_rest(parsed)
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"Gemini TTS HTTP {exc.code} ({model_name}): {detail}") from exc
    except (error.URLError, OSError) as exc:
        raise RuntimeError(f"Gagal menghubungi Gemini TTS ({model_name}): {exc}") from exc


def synthesize_wav(
    text,
    output_wav,
    *,
    voice="Enzo",
    style="warm Indonesian storyteller narration, clear and natural",
    model=None,
    models=None,
    api_key=None,
    timeout=90,
    min_interval_sec=1.4,
    return_meta=False,
):
    """Sintesis teks menjadi WAV lewat TTS Orchestrator (otomatis failover antar model saat limit)."""
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("Teks TTS tidak boleh kosong.")

    keys = resolve_api_keys(explicit_key=api_key)
    if not keys:
        raise RuntimeError("GEMINI_API_KEY belum diisi di .env atau environment.")

    model_chain = list(models) if models else resolve_model_chain(explicit_model=model)
    out_path = Path(output_wav).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    input_payload = [{
        "type": "user_input",
        "content": [{
            "type": "text",
            "text": clean_text,
            "annotations": [{
                "type": "speech_metadata",
                "style": style,
            }],
        }],
    }]
    gen_config = {"speech_config": [{"voice": voice}]}

    state = _load_state()
    now_ts = time.time()

    # Susun kandidat (model, key_idx, key) yang TIDAK sedang cooldown
    candidates = []
    for k_idx, key in enumerate(keys):
        for m_name in model_chain:
            slot = _slot_id(m_name, k_idx)
            if not _is_slot_cooled_down(state, slot, now_ts):
                candidates.append((m_name, k_idx, key, slot))

    # Jika semua slot masih tercatat cooldown, cek apakah ada slot RPM pendek yang hampir habis
    if not candidates:
        soonest_slot = None
        soonest_until = float("inf")
        for k_idx, key in enumerate(keys):
            for m_name in model_chain:
                slot = _slot_id(m_name, k_idx)
                until = float((state.get(slot) or {}).get("until", 0.0))
                if until < soonest_until:
                    soonest_until = until
                    soonest_slot = (m_name, k_idx, key, slot)
        wait_rem = soonest_until - now_ts
        if soonest_slot and 0 < wait_rem <= 70:
            print(
                f"  [TTS Orchestrator] Semua model sedang jeda RPM; menunggu {wait_rem:.0f} dtk "
                f"untuk {soonest_slot[0]}...",
                flush=True,
            )
            time.sleep(wait_rem)
            candidates = [soonest_slot]
        else:
            raise RuntimeError(
                "Semua model Gemini TTS dalam rantai sedang limit kuota harian "
                f"({', '.join(model_chain)})."
            )

    errors_seen = []
    used_model = None
    raw_bytes = None
    mime_type = "audio/wav"

    for idx_c, (m_name, k_idx, key, slot) in enumerate(candidates):
        if min_interval_sec > 0 and _LAST_CALL_MONOTONIC > 0:
            elapsed = time.monotonic() - _LAST_CALL_MONOTONIC
            if elapsed < min_interval_sec:
                time.sleep(min_interval_sec - elapsed)

        try:
            raw_bytes, mime_type = _call_single_model(m_name, key, input_payload, gen_config, timeout=timeout)
            used_model = m_name
            if slot in state:
                state.pop(slot, None)
                _save_state(state)
            break
        except Exception as exc:
            msg = str(exc)
            errors_seen.append(f"{m_name}: {msg}")
            if _is_quota_error(msg):
                cooldown = (
                    _RPD_COOLDOWN_SEC
                    if _is_daily_limit(msg)
                    else _parse_retry_delay_seconds(msg, _RPM_COOLDOWN_SEC)
                )
                _mark_slot_cooldown(state, slot, cooldown, msg)
                next_label = candidates[idx_c + 1][0] if idx_c + 1 < len(candidates) else "fallback Edge TTS"
                print(
                    f"  [TTS Orchestrator] {m_name} limit/habis (cooldown {int(cooldown)} dtk) "
                    f"-> otomatis pindah ke {next_label}...",
                    flush=True,
                )
                continue
            # Error sementara non-kuota (misal 503): coba kandidat berikutnya bila ada
            if idx_c + 1 < len(candidates):
                print(
                    f"  [TTS Orchestrator] {m_name} gagal sementara -> pindah ke {candidates[idx_c + 1][0]}...",
                    flush=True,
                )
                continue
            raise

    if raw_bytes is None:
        raise RuntimeError("Semua model Gemini TTS gagal: " + " | ".join(errors_seen[-3:]))

    wav_bytes = _ensure_wav_bytes(raw_bytes, mime_type=mime_type)
    tmp = out_path.with_suffix(".wav.part")
    tmp.write_bytes(wav_bytes)
    tmp.replace(out_path)
    if return_meta:
        return out_path, {"model": used_model, "voice": voice}
    return out_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", help="Teks narasi/dialog yang akan disuarakan")
    parser.add_argument("--voice", default="Enzo", help="Nama suara Gemini 3.8 TTS (misal Enzo, Puck, Sulafat, Orus)")
    parser.add_argument("--style", default="warm Indonesian storyteller narration, clear and natural")
    parser.add_argument("--model", default=None, help="Model prioritas pertama (opsional)")
    parser.add_argument("--out", help="Path file WAV output")
    parser.add_argument("--reset-state", action="store_true", help="Hapus cache cooldown orchestrator")
    parser.add_argument("--status", action="store_true", help="Tampilkan status rantai model & cooldown")
    args = parser.parse_args()

    if args.reset_state:
        reset_orchestrator_state()
        print("Status cooldown TTS Orchestrator dibersihkan.")
        if not args.text:
            return

    if args.status:
        chain = resolve_model_chain(args.model)
        keys = resolve_api_keys()
        state = _load_state()
        now_ts = time.time()
        print(f"Rantai model TTS: {', '.join(chain)} | Jumlah API key: {len(keys)}")
        for k_idx in range(max(1, len(keys))):
            for m in chain:
                slot = _slot_id(m, k_idx)
                ent = state.get(slot)
                if ent and float(ent.get("until", 0)) > now_ts:
                    rem = int(float(ent["until"]) - now_ts)
                    print(f"  - {slot}: COOLDOWN ({rem} dtk tersisa)")
                else:
                    print(f"  - {slot}: SIAP")
        return

    if not args.text or not args.out:
        parser.error("Wajib sertakan --text dan --out (atau gunakan --status / --reset-state).")

    out, meta = synthesize_wav(
        args.text,
        args.out,
        voice=args.voice,
        style=args.style,
        model=args.model,
        return_meta=True,
    )
    print(f"SUARA GEMINI TTS TERSIMPAN (model={meta['model']}): {out} ({out.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
