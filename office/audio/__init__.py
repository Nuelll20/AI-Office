"""Paket audio AI-Office: F5-TTS Indo (6GB VRAM), faster-whisper aligner, dan kompatibilitas legacy."""
from . import aligner, legacy, tts_f5
from .legacy import (
    cached,
    command,
    digest,
    duration,
    generate_audio,
    synthesize,
    write_json,
)

__all__ = [
    "tts_f5",
    "aligner",
    "legacy",
    "generate_audio",
    "synthesize",
    "duration",
    "cached",
    "command",
    "digest",
    "write_json",
]
