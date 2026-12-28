# Background Music (BGM) CC0

Taruh 2–3 musik latar santai (lo-fi / acoustic explainer) di folder ini, misalnya:
- `lofi_daylight.wav` (atau `.mp3`)
- `clean_explainer.wav`

Di `renderer_remotion/src/AudioLayer.tsx`, volume BGM otomatis dikunci di **-22 dB** (tipis di belakang VO 0 dB dan SFX -6 dB).
Anda juga bisa membuat starter BGM prosedural offline lewat `python3 scripts/generate_cc0_sfx.py`.
