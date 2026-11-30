"""Generator keyframe sinematik 3D Clay Storybook (Opsi 1) memakai ComfyUI + IPAdapter Plus SDXL.

Alur universal untuk cerita apa pun dari Telegram:
1. Merencanakan 1..3 shot sinematik per scene (wide -> medium -> emotional close-up)
   agar adegan panjang tetap dinamis, ekspresif, dan aksi naskah benar-benar terlihat.
2. Menyiapkan potret referensi identitas per tokoh (pakai ulang single-v1 bila ada,
   atau render 1 potret referensi 3D clay di ComfyUI).
3. Menyusun prompt bahasa Inggris yang kohesif (via LLM dengan fallback deterministik)
   yang membedakan interior vs eksterior secara tegas.
4. Merender tiap keyframe shot via ComfyUI (IPAdapter Plus SDXL untuk mengunci identitas
   tokoh utama pada shot) lengkap dengan cache hash & manifest.json.
"""
import argparse
import json
import re
from pathlib import Path

from . import db, events, llm
from .actor_rig import infer_actor_spec
from .asset_cutout import latest_proof, run_graph, upload_png
from .asset_proof import digest, image_details, write_json
from .asset_variant import (
    choose_ipadapter_models,
    latest_single_manifest,
    prepare_reference_rgb,
    variant_graph,
)
from .comfyui import ComfyUI, workflow
from .config import OUTPUT_DIR, env
from .location_assets import scene_needs_interior_variant
from .story_worker import worker_lock

STYLE_POSITIVE = (
    "3D clay stop-motion storybook film still, Pixar tactile clay miniature aesthetic, "
    "soft subsurface scattering, cinematic volumetric lighting, shallow depth of field, "
    "expressive acting, cohesive warm storybook color grading, high detail, vertical 9:16 cinema frame"
)

STYLE_NEGATIVE = (
    "2D flat cartoon, stick figure, line art, anime, text, subtitles, speech bubble, "
    "watermark, logo, signature, split screen, collage, multiple panels, "
    "deformed hands, extra fingers, extra limbs, crossed eyes, blurry, low quality"
)

CAMERA_PRESETS = (
    "slow_push_in",
    "gentle_drift",
    "pan_right",
    "slow_pull_out",
    "pan_left",
)

PROMPT_SYSTEM = """You are a Pixar 3D clay storybook cinematographer writing ONE English SDXL image prompt.
Input is story data in Indonesian or English. Return ONLY valid JSON with two keys:
{
  "prompt": "vivid English visual description of this single film frame, 35..75 words",
  "negative": "optional extra negative terms, 0..15 words"
}

Strict rules:
1. Describe ONLY what is physically visible in this single frame: characters (preserve exact species, age, clothing, colors), facial emotion, physical action/interaction (hugging, writing, walking, sleeping at desk, holding letter/prop), and setting.
2. Respect interior vs exterior strictly: if is_interior is true, frame INSIDE the room (walls, window looking out, indoor furniture, warm lamp) and NEVER draw an outside house roof/facade.
3. Match the requested shot_framing (wide establishing / medium two-shot / emotional close-up / detail close-up).
4. Keep lighting consistent with lighting_mode (warm / day / dusk / night / dark).
5. No text, no speech bubbles, no subtitles, no camera brand names, no meta-instructions.
"""


def detect_atmosphere(scene, bible=None):
    """Deteksi efek atmosfer hidup untuk overlay Remotion secara universal (whole-word regex)."""
    visual = scene.get("visual") or {}
    lighting = (visual.get("lighting") or {}).get("mode", "warm")
    combined = " ".join([
        str(scene.get("action") or ""),
        str(visual.get("composition") or ""),
        " ".join(str(c) for c in (scene.get("conditions") or [])),
        " ".join(str(ln.get("text") or "") for ln in (scene.get("lines") or [])),
    ]).lower()
    premise = str((bible or {}).get("premise") or "").lower()

    if re.search(r"\b(laut|terumbu|ikan|bawah air|samudra|karang|kolam)\b", f"{combined} {premise}"):
        return "bubbles"
    if re.search(r"\b(hujan|gerimis|rintik|badai)\b", combined):
        return "rain"
    if re.search(r"\b(lampu minyak|lilin|lentera|tertidur|tengah malam|larut malam)\b", combined):
        return "lamp"
    is_sad = bool(re.search(r"\b(sedih|rendah|gagal|kecewa|ragu|lesu|maaf)\b", combined))
    if (not is_sad) and re.search(
        r"\b(lulus|berhasil|membuka usaha|juara|perayaan|bersyukur|berbuah manis|bangga)\b",
        combined,
    ):
        return "celebration"
    if lighting in ("night", "dark"):
        return "lamp"
    if lighting in ("day", "warm"):
        return "sunbeams"
    return "none"


def _estimate_scene_seconds(scene):
    words = sum(len(str(ln.get("text") or "").split()) for ln in (scene.get("lines") or []))
    # Rata-rata bahasa Indonesia ~2.3 kata/detik + jeda intro/outro ~2.2 dtk
    return max(6.0, words / 2.25 + 2.2)


def plan_scene_shots(scene, video, *, duration_sec=None, max_shots=3):
    """Rencanakan 1..3 shot sinematik per scene berdasarkan durasi dan pergantian dialog."""
    sc_num = int(scene.get("id", 1))
    visual = scene.get("visual") or {}
    vis_actors = [a for a in visual.get("actors", []) if a.get("visible", True)]
    lines = [ln for ln in (scene.get("lines") or []) if (ln.get("text") or "").strip()]
    est_dur = float(duration_sec) if duration_sec else _estimate_scene_seconds(scene)

    actor_ids = [
        a["asset_id"].split(":")[1] if ":" in a["asset_id"] else a["asset_id"]
        for a in vis_actors
    ]
    primary_char = actor_ids[0] if actor_ids else None
    secondary_char = actor_ids[1] if len(actor_ids) > 1 else primary_char

    action_low = str(scene.get("action") or "").lower()
    is_sleeping = any(k in action_low for k in ("tertidur", "tidur lelap", "kepala bersandar"))
    is_walking = (not is_sleeping) and any(k in action_low for k in ("berjalan", "menyusuri", "melangkah menuju"))
    is_writing = (not is_sleeping) and any(k in action_low for k in ("menggambar", "menorehkan", "menuliskan", "menulis"))

    # Tentukan jumlah shot optimal
    if max_shots <= 1 or est_dur <= 11.0:
        count = 1
    elif max_shots == 2 or est_dur <= 17.5:
        count = 2
    else:
        count = 3

    # Cari pembicara untuk tiap segmen agar close-up fokus pada tokoh yang bicara!
    speakers_order = []
    for ln in lines:
        sp = ln.get("speaker")
        if sp and (not speakers_order or speakers_order[-1] != sp):
            speakers_order.append(sp)

    shots = []
    if count == 1:
        framing = (
            "medium tracking walking shot"
            if is_walking
            else "intimate medium shot"
            if is_sleeping
            else "cinematic medium establishing shot"
        )
        cam = "pan_right" if is_walking else ("slow_pull_out" if is_sleeping else "slow_push_in")
        shots.append({
            "shot_index": 1,
            "shot_id": f"s{sc_num:02d}_shot01",
            "weight_share": 1.0,
            "framing": framing,
            "camera_preset": cam,
            "focus_character_id": primary_char,
            "beat_note": str(scene.get("action") or ""),
        })
    elif count == 2:
        sp1 = speakers_order[0] if speakers_order else primary_char
        sp2 = speakers_order[-1] if len(speakers_order) > 1 else secondary_char
        if is_writing and len(actor_ids) == 1:
            shots.append({
                "shot_index": 1,
                "shot_id": f"s{sc_num:02d}_shot01",
                "weight_share": 0.45,
                "framing": "cinematic medium establishing shot",
                "camera_preset": "slow_push_in",
                "focus_character_id": primary_char,
                "beat_note": str(scene.get("action") or ""),
            })
            shots.append({
                "shot_index": 2,
                "shot_id": f"s{sc_num:02d}_shot02",
                "weight_share": 0.55,
                "framing": "warm emotional close-up shot focusing on hands, notebook, and hopeful expression",
                "camera_preset": "gentle_drift",
                "focus_character_id": primary_char,
                "beat_note": f"Close-up detail: {scene.get('action') or ''}",
            })
        else:
            shots.append({
                "shot_index": 1,
                "shot_id": f"s{sc_num:02d}_shot01",
                "weight_share": 0.52,
                "framing": "medium two-shot establishing interaction" if len(actor_ids) >= 2 else "cinematic medium establishing shot",
                "camera_preset": "slow_push_in",
                "focus_character_id": sp1 or primary_char,
                "beat_note": str(scene.get("action") or ""),
            })
            shots.append({
                "shot_index": 2,
                "shot_id": f"s{sc_num:02d}_shot02",
                "weight_share": 0.48,
                "framing": "warm emotional medium close-up reaction shot",
                "camera_preset": "slow_pull_out" if sc_num % 2 == 0 else "gentle_drift",
                "focus_character_id": sp2 or primary_char,
                "beat_note": (
                    lines[-1]["text"]
                    if lines
                    else str(scene.get("action") or "")
                ),
            })
    else:
        # 3 shot untuk scene panjang (>17.5 dtk): Establishing -> Close-up Speaker 1 -> Close-up Speaker 2
        sp1 = speakers_order[0] if speakers_order else primary_char
        sp2 = speakers_order[1] if len(speakers_order) > 1 else secondary_char
        shots.append({
            "shot_index": 1,
            "shot_id": f"s{sc_num:02d}_shot01",
            "weight_share": 0.34,
            "framing": "medium two-shot establishing both characters interacting naturally",
            "camera_preset": "slow_push_in",
            "focus_character_id": primary_char,
            "beat_note": str(scene.get("action") or ""),
        })
        shots.append({
            "shot_index": 2,
            "shot_id": f"s{sc_num:02d}_shot02",
            "weight_share": 0.34,
            "framing": "expressive emotional medium close-up on the speaking character",
            "camera_preset": "gentle_drift",
            "focus_character_id": sp1 or primary_char,
            "beat_note": lines[0]["text"] if lines else str(scene.get("action") or ""),
        })
        shots.append({
            "shot_index": 3,
            "shot_id": f"s{sc_num:02d}_shot03",
            "weight_share": 0.32,
            "framing": "warm medium close-up showing heartfelt response and connection",
            "camera_preset": "slow_pull_out",
            "focus_character_id": sp2 or primary_char,
            "beat_note": lines[-1]["text"] if lines else str(scene.get("action") or ""),
        })

    return shots


def _fallback_english_prompt(scene, shot, video):
    """Fallback prompt bahasa Inggris deterministik yang universal bila LLM tidak aktif."""
    bible = video.get("story_bible") or {}
    script = video.get("script") or {}
    char_defs = {c["id"]: c for c in bible.get("characters", [])}
    loc_defs = {loc["id"]: loc for loc in bible.get("locations", [])}
    state_defs = {st["id"]: st for st in script.get("character_states", [])}
    visual = scene.get("visual") or {}
    lighting = (visual.get("lighting") or {}).get("mode", "warm")

    vis_actors = [a for a in visual.get("actors", []) if a.get("visible", True)]
    char_bits = []
    for act in vis_actors:
        aid = act["asset_id"]
        parts = aid.split(":")
        cid = parts[1] if len(parts) >= 2 else aid
        sid = parts[2] if len(parts) >= 3 else ""
        cdef = char_defs.get(cid, {})
        sdef = state_defs.get(sid, {})
        spec = infer_actor_spec(
            cid,
            cdef.get("name", cid),
            cdef.get("description", ""),
            sdef.get("description", ""),
            sid,
        )
        if spec.get("species") == "fish":
            desc = f"cute 3D clay animated fish character ({cdef.get('name', cid)})"
        else:
            gender = "woman" if spec.get("is_female") else "man"
            if spec.get("age") == "child":
                gender = "young girl" if spec.get("is_female") else "young boy"
            elif spec.get("age") == "elder":
                gender = "elderly woman" if spec.get("is_female") else "elderly man"
            outfit = (
                "Indonesian white-and-red elementary school uniform"
                if spec.get("outfit_style") == "uniform"
                else "neat collared shirt"
                if spec.get("outfit_style") == "formal"
                else "humble simple everyday home clothes"
            )
            extras = []
            if spec.get("glasses_style"):
                extras.append("wearing round glasses")
            if spec.get("hair_style") == "hijab":
                extras.append("wearing modest hijab")
            elif spec.get("hair_style") == "bun":
                extras.append("hair tied in neat bun")
            expr = str(act.get("expression") or "expressive").strip()
            extra_str = (", " + ", ".join(extras)) if extras else ""
            desc = f"a charming {gender} ({outfit}{extra_str}, expression: {expr})"
        char_bits.append(desc)

    loc_id = scene.get("location", "")
    loc_def = loc_defs.get(loc_id, {})
    loc_name = loc_def.get("name", loc_id)
    is_interior = scene_needs_interior_variant(scene, loc_name)
    setting = (
        f"inside a cozy warm interior room of {loc_name}, wooden walls, indoor furniture, warm window view"
        if is_interior
        else f"at {loc_name}, {loc_def.get('description', '')}"
    )

    lighting_map = {
        "warm": "warm golden hour cinematic light",
        "day": "bright soft morning daylight",
        "dusk": "soft orange-amber twilight glow",
        "night": "cozy midnight room lit by warm glowing oil lamp, blue moonlight outside window",
        "dark": "dramatic dim midnight light with warm table lamp pool",
    }
    light_desc = lighting_map.get(lighting, "warm cinematic storybook lighting")

    action_text = str(scene.get("action") or "").strip()
    subjects = " and ".join(char_bits) if char_bits else "an atmospheric storybook setting"
    prompt = (
        f"{shot['framing']}, {subjects}, scene action: {action_text}, "
        f"focus: {shot.get('beat_note', '')}, setting: {setting}, {light_desc}, {STYLE_POSITIVE}"
    )
    negative = STYLE_NEGATIVE
    if is_interior:
        negative = "exterior house, outside roof, outdoor building facade, street view, " + negative
    return prompt, negative, is_interior


def compose_shot_prompt(scene, shot, video, *, cache_dir=None, use_llm=True):
    """Susun prompt SDXL bahasa Inggris yang konsisten (LLM + cache + fallback deterministik)."""
    bible = video.get("story_bible") or {}
    script = video.get("script") or {}
    char_defs = {c["id"]: c for c in bible.get("characters", [])}
    loc_defs = {loc["id"]: loc for loc in bible.get("locations", [])}
    state_defs = {st["id"]: st for st in script.get("character_states", [])}
    visual = scene.get("visual") or {}
    loc_id = scene.get("location", "")
    loc_def = loc_defs.get(loc_id, {})
    is_interior = scene_needs_interior_variant(scene, loc_def.get("name", loc_id))

    payload = {
        "title": bible.get("title", ""),
        "genre": bible.get("genre", ""),
        "tone": bible.get("tone", ""),
        "scene_id": scene.get("id"),
        "shot_id": shot["shot_id"],
        "shot_framing": shot["framing"],
        "beat_note": shot.get("beat_note", ""),
        "action": scene.get("action", ""),
        "composition": visual.get("composition", ""),
        "lighting_mode": (visual.get("lighting") or {}).get("mode", "warm"),
        "is_interior": is_interior,
        "location": loc_def or {"id": loc_id},
        "props": scene.get("props") or [],
        "actors": [
            {
                "character_id": a["asset_id"].split(":")[1] if ":" in a["asset_id"] else a["asset_id"],
                "base": char_defs.get(a["asset_id"].split(":")[1] if ":" in a["asset_id"] else a["asset_id"], {}),
                "state": state_defs.get(a["asset_id"].split(":")[2] if len(a["asset_id"].split(":")) >= 3 else "", {}),
                "expression": a.get("expression", ""),
            }
            for a in visual.get("actors", [])
            if a.get("visible", True)
        ],
    }

    cache_key = digest(payload)[:16]
    cache_file = (cache_dir / f"{shot['shot_id']}-{cache_key}.prompt.json") if cache_dir else None
    if cache_file and cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached.get("prompt") and cached.get("negative"):
                return cached["prompt"], cached["negative"], is_interior
        except (OSError, ValueError):
            pass

    if use_llm:
        try:
            raw = llm.chat(
                PROMPT_SYSTEM,
                json.dumps(payload, ensure_ascii=False),
                temperature=0.35,
                max_tokens=300,
                timeout=60,
            )
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
            parsed = json.loads(cleaned)
            base_prompt = str(parsed.get("prompt") or "").strip()
            extra_neg = str(parsed.get("negative") or "").strip()
            if base_prompt and len(base_prompt.split()) >= 10:
                prompt = f"{base_prompt}, {STYLE_POSITIVE}"
                neg_parts = [STYLE_NEGATIVE]
                if is_interior:
                    neg_parts.insert(0, "exterior house, outside roof, outdoor building facade, street")
                if extra_neg:
                    neg_parts.append(extra_neg)
                negative = ", ".join(p for p in neg_parts if p)
                if cache_file:
                    write_json(cache_file, {"prompt": prompt, "negative": negative, "source": "llm"})
                return prompt, negative, is_interior
        except Exception:
            # Fallback bersih ke penyusun deterministik bila LLM offline/timeout
            pass

    prompt, negative, is_interior = _fallback_english_prompt(scene, shot, video)
    if cache_file:
        write_json(cache_file, {"prompt": prompt, "negative": negative, "source": "deterministic"})
    return prompt, negative, is_interior


def _find_existing_char_sprites(video_id, video):
    """Cari sprite tokoh tunggal dari asset-proof/single-v1 bila sudah pernah dirender."""
    found = {}
    try:
        proof_folder, proof = latest_proof(video_id, video)
        single_folder, manifest = latest_single_manifest(proof_folder, proof, video_id)
    except ValueError:
        return found
    for item in manifest.get("assets", []):
        if item.get("kind") == "character":
            aid = item.get("asset_id", "")
            cid = aid.split(":")[1] if ":" in aid else aid
            p = single_folder / item["file"]
            if p.exists():
                found[cid] = p
    return found


def ensure_character_references(video_id, video, client, checkpoint, refs_dir, *, seed=43):
    """Pastikan setiap tokoh utama punya potret referensi RGB persegi untuk IPAdapter."""
    refs_dir.mkdir(parents=True, exist_ok=True)
    bible = video.get("story_bible") or {}
    existing_sprites = _find_existing_char_sprites(video_id, video)
    ref_paths = {}

    for char in bible.get("characters", []):
        cid = char["id"]
        name = char.get("name", cid)
        desc = char.get("description", "")
        ref_rgb = refs_dir / f"ref_{re.sub(r'[^a-zA-Z0-9_-]+', '_', cid)}.png"

        if ref_rgb.exists() and ref_rgb.stat().st_size > 1000:
            ref_paths[cid] = ref_rgb
            continue

        if cid in existing_sprites:
            spec = infer_actor_spec(cid, name, desc)
            crop_mode = "full" if spec.get("species") == "fish" else "head"
            prepare_reference_rgb(existing_sprites[cid], ref_rgb, crop_mode=crop_mode)
            ref_paths[cid] = ref_rgb
            continue

        # Render 1 potret referensi 3D clay bersih untuk tokoh ini
        spec = infer_actor_spec(cid, name, desc)
        if spec.get("species") == "fish":
            prompt = f"clean studio portrait of a cute 3D clay animated fish character ({name}, {desc}), neutral plain background, {STYLE_POSITIVE}"
        else:
            prompt = (
                f"clean studio character head-and-shoulders portrait of {name} ({desc}), "
                f"facing front, neutral warm plain studio background, {STYLE_POSITIVE}"
            )
        ref_seed = int(digest([video_id, "char_ref", cid, seed])[:16], 16)
        raw_out = refs_dir / f"raw_{re.sub(r'[^a-zA-Z0-9_-]+', '_', cid)}.png"
        print(f"  Merender potret referensi tokoh: {name} ({cid})...", flush=True)
        client.generate(prompt, raw_out, seed=ref_seed, negative_prompt=STYLE_NEGATIVE)
        # Siapkan versi persegi RGB agar stabil di CLIP Vision
        prepare_reference_rgb(raw_out, ref_rgb, crop_mode="full")
        ref_paths[cid] = ref_rgb

    return ref_paths


def discover_storybook_keyframes(video_id):
    """Muat daftar keyframe yang sudah dirender dari output/<video_id>/keyframes/manifest.json.

    Mengembalikan dict {scene_id (int): [shot_record, ...]}.
    """
    manifest_path = OUTPUT_DIR / video_id / "keyframes" / "manifest.json"
    if not manifest_path.exists():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    by_scene = {}
    base = manifest_path.parent
    for sc in data.get("scenes", []):
        sid = int(sc["scene_id"])
        valid_shots = []
        for sh in sc.get("shots", []):
            p = base / sh["file"]
            if p.exists() and p.stat().st_size > 64:
                valid_shots.append({**sh, "abs_path": p})
        if valid_shots:
            by_scene[sid] = valid_shots
    return by_scene


def ensure_storybook_keyframes(
    video_id,
    *,
    scenes_limit=None,
    seed=43,
    weight=0.52,
    use_llm=True,
    plan_only=False,
    emit_events=True,
):
    """Render semua keyframe 3D Clay Storybook (Opsi 1) via ComfyUI + IPAdapter Plus SDXL."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError("ID pekerjaan tidak valid.")
    video = db.get_video(video_id)
    if not video:
        raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
    board = video.get("scenes")
    if not isinstance(board, dict) or board.get("schema_version") != 3:
        raise ValueError("Pekerjaan belum memiliki storyboard Bayu versi 3.")

    bible = video.get("story_bible") or {}
    raw_scenes = board.get("scenes") or []
    if scenes_limit:
        raw_scenes = raw_scenes[: int(scenes_limit)]

    folder = OUTPUT_DIR / video_id / "keyframes"
    prompts_dir = folder / "prompts"
    refs_dir = folder / "refs"
    folder.mkdir(parents=True, exist_ok=True)
    prompts_dir.mkdir(parents=True, exist_ok=True)

    # Susun rencana shot & prompt terlebih dahulu
    scene_plans = []
    total_shots = 0
    for sc in raw_scenes:
        sc_num = int(sc.get("id", 1))
        shots = plan_scene_shots(sc, video)
        atmosphere = detect_atmosphere(sc, bible)
        enriched = []
        for sh in shots:
            prompt, negative, is_interior = compose_shot_prompt(
                sc, sh, video, cache_dir=prompts_dir, use_llm=use_llm
            )
            enriched.append({
                **sh,
                "prompt": prompt,
                "negative": negative,
                "is_interior": is_interior,
            })
            total_shots += 1
        scene_plans.append({
            "scene_id": sc_num,
            "atmosphere": atmosphere,
            "shots": enriched,
        })

    if plan_only:
        plan_path = folder / "plan.json"
        write_json(plan_path, {
            "purpose": "storybook_keyframe_plan",
            "video_id": video_id,
            "total_shots": total_shots,
            "scenes": scene_plans,
        })
        return plan_path, scene_plans

    client = ComfyUI()
    checkpoint = env("COMFYUI_CHECKPOINT")
    if not checkpoint or checkpoint not in client.checkpoints():
        raise RuntimeError(
            "ComfyUI belum siap atau COMFYUI_CHECKPOINT tidak cocok. "
            "Nyalakan ComfyUI lalu cek dengan: python -m office.comfyui check"
        )

    # Cek apakah IPAdapter Plus SDXL tersedia di ComfyUI
    ipadapter_cfg = None
    try:
        nodes = client.call("/object_info")
        ip_model, clip_model, _, _ = choose_ipadapter_models(nodes)
        ipadapter_cfg = (ip_model, clip_model)
        print(f"IPAdapter aktif: {ip_model} + {clip_model}", flush=True)
    except ValueError as exc:
        print(f"Catatan: IPAdapter tidak aktif ({exc}); memakai SDXL standar.", flush=True)

    if emit_events:
        events.emit(
            "bayu",
            "say",
            f"Memulai render {total_shots} keyframe 3D Clay ({len(scene_plans)} scene) untuk {video_id}...",
            video_id=video_id,
        )

    ref_paths = {}
    uploaded_refs = {}
    if ipadapter_cfg:
        ref_paths = ensure_character_references(video_id, video, client, checkpoint, refs_dir, seed=seed)

    done_count = 0
    manifest_scenes = []
    for sp in scene_plans:
        sc_num = sp["scene_id"]
        rendered_shots = []
        for sh in sp["shots"]:
            done_count += 1
            shot_id = sh["shot_id"]
            focus_cid = sh.get("focus_character_id")
            use_ref = bool(ipadapter_cfg and focus_cid and focus_cid in ref_paths)

            ref_sha = image_details(ref_paths[focus_cid])["sha256"] if use_ref else None
            shot_seed = int(digest([video_id, shot_id, seed])[:16], 16)
            cache_sig = digest({
                "prompt": sh["prompt"],
                "negative": sh["negative"],
                "seed": shot_seed,
                "checkpoint": checkpoint,
                "ref_sha": ref_sha,
                "weight": weight if use_ref else 0.0,
            })[:12]
            out_png = folder / f"{shot_id}-{cache_sig}.png"
            meta_file = out_png.with_suffix(".meta.json")

            if out_png.exists() and meta_file.exists():
                print(f"[{done_count}/{total_shots}] Pakai keyframe tersimpan: {out_png.name}", flush=True)
            else:
                if emit_events:
                    events.emit(
                        "bayu",
                        "say",
                        f"Merender keyframe {shot_id} ({done_count}/{total_shots}) di ComfyUI...",
                        video_id=video_id,
                    )
                print(f"[{done_count}/{total_shots}] Merender ComfyUI: {shot_id} (IPAdapter={'YA' if use_ref else 'TIDAK'})...", flush=True)
                if use_ref:
                    if focus_cid not in uploaded_refs:
                        uploaded_refs[focus_cid] = upload_png(client, ref_paths[focus_cid])
                    graph = variant_graph(
                        checkpoint=checkpoint,
                        ipadapter_model=ipadapter_cfg[0],
                        clip_vision_model=ipadapter_cfg[1],
                        reference_image=uploaded_refs[focus_cid],
                        prompt=sh["prompt"],
                        negative_prompt=sh["negative"],
                        seed=shot_seed,
                        weight=weight,
                        start_at=0.12,
                        end_at=0.82,
                        weight_type="linear",
                    )
                    run_graph(client, graph, out_png)
                else:
                    client.generate(
                        sh["prompt"],
                        out_png,
                        seed=shot_seed,
                        negative_prompt=sh["negative"],
                    )
                write_json(meta_file, {
                    "video_id": video_id,
                    "scene_id": sc_num,
                    "shot_id": shot_id,
                    "seed": shot_seed,
                    "focus_character_id": focus_cid,
                    "used_ipadapter": use_ref,
                    "prompt": sh["prompt"],
                    "negative": sh["negative"],
                    "image": image_details(out_png),
                })

            rendered_shots.append({
                "shot_id": shot_id,
                "shot_index": sh["shot_index"],
                "file": out_png.name,
                "weight_share": sh["weight_share"],
                "framing": sh["framing"],
                "camera_preset": sh["camera_preset"],
                "focus_character_id": focus_cid,
                "is_interior": sh["is_interior"],
            })

        manifest_scenes.append({
            "scene_id": sc_num,
            "atmosphere": sp["atmosphere"],
            "shots": rendered_shots,
        })

    manifest_path = folder / "manifest.json"
    write_json(manifest_path, {
        "purpose": "storybook_keyframes",
        "video_id": video_id,
        "bible_revision": video.get("bible_revision"),
        "script_revision": (video.get("script") or {}).get("script_revision"),
        "total_shots": total_shots,
        "scenes": manifest_scenes,
    })
    return manifest_path, manifest_scenes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID pekerjaan (misal 2026-w47-03)")
    parser.add_argument("--scenes", type=int, help="Batasi jumlah scene (misal 3 untuk uji cepat)")
    parser.add_argument("--seed", type=int, default=43)
    parser.add_argument("--weight", type=float, default=0.52, help="Bobot IPAdapter (default 0.52)")
    parser.add_argument("--no-llm", action="store_true", help="Susun prompt secara deterministik tanpa LLM")
    parser.add_argument("--plan-only", action="store_true", help="Hanya susun rencana shot & prompt tanpa ComfyUI")
    args = parser.parse_args()

    try:
        with worker_lock("storybook-keyframes.lock", "Bayu keyframe storybook"):
            path, result = ensure_storybook_keyframes(
                args.id,
                scenes_limit=args.scenes,
                seed=args.seed,
                weight=args.weight,
                use_llm=not args.no_llm,
                plan_only=args.plan_only,
            )
        label = "RENCANA KEYFRAME" if args.plan_only else "KEYFRAME STORYBOOK SIAP"
        print(f"{label} ({len(result)} scene): {path}")
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"GAGAL: {exc}\n")


if __name__ == "__main__":
    main()
