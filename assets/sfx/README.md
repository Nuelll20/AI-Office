# Pustaka SFX Lokal CC0 (Minimal 15 Cue)

Folder ini menyimpan efek suara (`.wav` / `.mp3`) bebas hak cipta (CC0 / Royalty-Free dari Pixabay, Freesound CC0, atau Kenney.nl) yang dipetakan di `config/sfx_map.json`.

## Daftar 15 SFX Wajib
- **Transisi / Gerak:** `whoosh_fast`, `slide_whoosh`, `pop_in`, `thud_drop`, `flip_snap`
- **Lingkungan:** `rain_loop`, `wind_gust`, `sizzle_heat`, `water_splash`
- **Penekanan / UI:** `error_buzz`, `ding_success`, `confetti_cheer`, `camera_click`, `tick_soft`, `chime_cta`

## Generate Starter SFX CC0 Otomatis (100% Offline)
Jalankan perintah berikut dari root repo untuk membuat 15 file `.wav` prosedural bersih sebagai starter (bebas diganti kapan saja dengan file CC0 favorit Anda):
```bash
python3 scripts/generate_cc0_sfx.py
```
atau:
```bash
python3 -m office.cli init-assets
```
