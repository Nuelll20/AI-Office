# Reference Voices (F5-TTS Indo)

Taruh sampel suara referensi Anda di folder ini:
- **`host_casual.wav`** — Durasi **6–10 detik** (<12 detik), mono/stereo WAV 24kHz/48kHz, bersih tanpa BGM atau gema, intonasi kasual, cepat, dan antusias.

Sesuaikan transkrip persisnya di `.env`:
```env
F5_TTS_REF_AUDIO=assets/voices/host_casual.wav
F5_TTS_REF_TEXT=Teks persis yang diucapkan di file host_casual.wav
```

Jika `host_casual.wav` belum tersedia, `office/audio/tts_f5.py` akan otomatis mencoba sampel `.wav` lain yang ada di `assets/voices/` (misal `narrator_enzo.wav`) atau fallback ke `edge-tts` + `silenceremove`.
