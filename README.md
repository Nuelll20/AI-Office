# AI-Office — 3D Isometric Explainer Pipeline (100% Gratis & Ramah 6GB VRAM)

Repository `AI-Office` telah di-upgrade mengikuti **AI-Office Upgrade Blueprint** dari pipeline slideshow ComfyUI + FFmpeg menjadi pipeline produksi video edukasi **3D Isometrik** yang konsisten secara spasial, beritme cepat (**2,2 – 2,6 kata/detik**), **100% gratis (open-source & CC0)**, dan aman dijalankan di **GPU 6GB VRAM** (serta bisa dikembangkan / diuji di MacBook Pro).

---

## Arsitektur 5 Tahap Sekuensial (Aman 6GB VRAM)

Setiap tahap yang memakai GPU berjalan dalam **subprocess terpisah** (atau eksplisit membersihkan cache CUDA) agar tidak pernah memuat dua model GPU sekaligus:

```text
[1] Riset & Naskah (Adit -> Agus -> Rina -> Bayu)   --> Cloud LLM Free Tier (0 GB VRAM)
       │
[2] Generate Voiceover (F5-TTS Indo + Trim >180ms)  --> Subprocess ~3.0 GB VRAM -> EXIT
       │
[3] Word-Level Timestamps (faster-whisper int8)     --> Subprocess ~1.5 GB VRAM -> EXIT
       │
[4] Quality Check Otomatis (Agent Sari)             --> CPU Only -> Validasi JSON
       │
[5] Render 3D + Callout + Subtitle + SFX (Remotion) --> Subprocess ~2.5 GB VRAM -> final.mp4
```

---

## Struktur Folder Utama

```text
AI-Office/
├── config/
│   ├── pools.json              # Preset "3d_isometric_explainer" & palet warna UI semantik
│   └── sfx_map.json            # Pemetaan 15 cue SFX wajib ke assets/sfx/
├── assets/
│   ├── voices/                 # Suara referensi F5-TTS (<12 detik: host_casual.wav)
│   ├── sfx/                    # 15+ file SFX CC0 (.wav/.mp3)
│   ├── bgm/                    # 2–3 musik latar santai (-22 dB)
│   └── models_3d/              # Prefab .glb CC0 (Kenney.nl / Quaternius / Poly Pizza) + manifest.json
├── scripts/
│   └── generate_cc0_sfx.py     # Generator 15 SFX + 2 BGM starter offline 100% CC0/prosedural
├── office/
│   ├── agents/
│   │   ├── adit.py             # Scout topik problem-solving sebab-akibat visual
│   │   ├── agus.py             # Creative Director pengunci gaya 3D isometrik & palet UI
│   │   ├── rina.py             # Writer pola Hook -> (Tapi -> Jadi) -> Payoff + CTA
│   │   ├── bayu.py             # Visual Director penghasil scene_timeline.json (1 base_world)
│   │   └── sari.py             # Editor & Automated QC (WPS, struktur, SFX, safe zone)
│   ├── audio/
│   │   ├── tts_f5.py           # F5-TTS (Eempostor/F5-TTS-INDO-FINETUNE-V2) + silenceremove + fallback edge-tts
│   │   └── aligner.py          # faster-whisper (small/medium int8) -> timestamps.json
│   ├── explainer_pipeline.py   # Orkestrator sekuensial 5 tahap ramah 6GB VRAM
│   └── cli.py                  # Antarmuka CLI utama
└── renderer_remotion/          # Renderer Remotion + Three.js (@react-three/fiber)
    ├── package.json
    └── src/
        ├── Root.tsx
        ├── IsometricExplainer.tsx
        ├── Scene3D.tsx         # Canvas 3D (@react-three/fiber) pembaca scene_timeline.json
        ├── CalloutLayer.tsx    # Stiker judul miring, badge label, tanda X/centang (safe zone)
        ├── SubtitleLayer.tsx   # Subtitle karaoke per kata (merah / hijau / kuning)
        └── AudioLayer.tsx      # Mixer VO (0 dB) + SFX (-6 dB) + BGM (-22 dB)
```

---

## Panduan Instalasi Cepat (Setelah Clone)

### 1. Prasyarat
- **Python 3.10+** & **FFmpeg** di PATH
- **Node.js 18.18+ / 20+** (untuk `renderer_remotion/`)
- *(Opsional di PC GPU 6GB NVIDIA)* PyTorch CUDA untuk F5-TTS lokal & faster-whisper GPU

### 2. Setup Python & Environment
```bash
git clone https://github.com/Nuelll20/AI-Office.git
cd AI-Office

python3 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

pip install -r requirements.txt
cp .env.example .env
```
Isi salah satu API key LLM **gratis** di `.env` (`GEMINI_API_KEY`, `GROQ_API_KEY`, atau `ROUTER_BASE_URL` + `ROUTER_API_KEY` + `ROUTER_MODEL`). Jika semua dikosongkan, sistem otomatis jalan di **Mode Mock** tanpa biaya.

### 3. Siapkan Aset Starter CC0 (15 SFX + 2 BGM)
```bash
python3 -m office.cli init-assets
```
> Anda bebas menimpa file di `assets/sfx/`, `assets/bgm/`, `assets/voices/host_casual.wav`, dan `assets/models_3d/*.glb` dengan aset CC0 pilihan sendiri (Pixabay, Freesound CC0, Kenney.nl, Quaternius, Poly Pizza).

### 4. Setup Renderer Remotion 3D
```bash
cd renderer_remotion
npm install
cd ..
```

---

## Cara Menjalankan Pipeline

```bash
# 1. Uji demo lengkap 3D Isometric Explainer ("Kenapa Rumah L Lebih Nyaman")
python3 -m office.cli demo

# Uji cepat tanpa GPU/internet (mock LLM + mock TTS + export bundle Remotion)
python3 -m office.cli demo --tts-backend mock --align-backend fallback --skip-render

# 2. Alur produksi normal
python3 -m office.cli scout                      # Adit riset 6 ide sebab-akibat visual
python3 -m office.cli pick 1 3                   # Masukkan ide ke antrean
python3 -m office.cli idea "Kenapa atap rumah tropis miring curam?"
python3 -m office.cli produce                    # Jalankan 5 tahap sekuensial -> output/<id>/final.mp4

# 3. Jalankan per tahap secara terpisah (untuk debug / hemat VRAM)
python3 -m office.cli tts --id <VIDEO_ID> --backend auto
python3 -m office.cli align --id <VIDEO_ID>
python3 -m office.cli qc --id <VIDEO_ID>
python3 -m office.cli render-3d --id <VIDEO_ID>

# 4. Preview interaktif di Remotion Studio
cd renderer_remotion && npm run dev

# 5. Menjalankan unit test
python3 -m unittest discover -s tests
```

> **Catatan Pipeline Legacy:** Mode lama (`ComfyUI + FFmpeg`) tetap dipertahankan untuk kompatibilitas mundur via `python3 -m office.cli produce --mode legacy`.
