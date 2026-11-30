"""Generator keyframe sinematik 3D Animated Storybook (v3) memakai ComfyUI + IPAdapter Plus SDXL.

Alur universal untuk cerita apa pun dari Telegram:
1. Merencanakan shot sinematik yang sinkron 100% dengan giliran pembicara & narasi:
   - Dialog multi-tokoh: 1 shot per giliran pembicara + over-the-shoulder two-shot agar
     lawan bicara TIDAK pernah menghilang saat diajak bicara!
   - Narasi / monolog panjang: 2 beat sinematik sinkron kalimat & properti yang disebut.
2. Menyiapkan potret referensi 3D 1024x1024 per tokoh + face-crop ketat untuk IPAdapter
   agar wajah & rambut tetap konsisten antar-shot tanpa membocorkan warna baju lama.
3. Untuk shot 2 tokoh, memakai regional IPAdapter kiri & kanan (dual_character_variant_graph)
   agar wajah KEDUA tokoh tetap konsisten dan tidak pernah tertukar umur.
4. Menyusun prompt bahasa Inggris murni dengan aturan anatomi tangan ketat (tanpa tangan
   menyatu / ekstra, tanpa laptop palsu).
5. Mendukung `--animate` untuk langsung menghidupkan setiap shot via Wan 2.2 TI2V 5B!
"""
import argparse
import json
import re
from pathlib import Path

from PIL import Image

from . import db, events, llm
from .actor_rig import infer_actor_spec
from .asset_cutout import run_graph, upload_png
from .asset_proof import digest, image_details, write_json
from .asset_variant import (
    choose_ipadapter_models,
    dual_character_variant_graph,
    variant_graph,
)
from .comfyui import ComfyUI
from .config import OUTPUT_DIR, env
from .location_assets import scene_needs_interior_variant
from .story_worker import worker_lock

KEYFRAME_WIDTH = 768
KEYFRAME_HEIGHT = 1344
REF_SIZE = 1024

STYLE_POSITIVE = (
    "Pixar Disney 3D animated movie still, cinematic 3D character animation, "
    "expressive living characters, natural anatomical hands with five fingers, "
    "soft volumetric warm lighting, shallow depth of field, "
    "cohesive storybook color grading, single full-bleed cinema frame"
)

STYLE_NEGATIVE = (
    "split screen, two panels, diptych, horizontal white line, white border, frame border, "
    "collage, multiple views, figurine, miniature, chess piece, pedestal, statue, doll, "
    "mannequin, toy base, 2D flat cartoon, stick figure, line art, anime, text, subtitles, "
    "speech bubble, watermark, logo, laptop, computer, monitor, tablet, smartphone, screen, "
    "extra arms, extra hands, three hands, fused arms, merged hands, fused fingers, "
    "mutated hands, malformed fingers, deformed hands, extra fingers, extra limbs, "
    "floating hands, disconnected limb, unnatural arm pose, bad anatomy, crossed eyes, blurry"
)

PROMPT_SYSTEM = """You are a Pixar 3D animated film cinematographer writing ONE concise English SDXL prompt.
Input is story scene data (may be Indonesian or English). Return ONLY valid JSON:
{
  "prompt": "vivid concise ENGLISH description of ONE single film frame, 32..60 words",
  "negative": "optional extra negative English words, 0..10 words"
}

Strict rules:
1. Output MUST be 100% pure English (translate all Indonesian actions, clothes, props, and settings). Never leave any Indonesian words in prompt.
2. Describe ONE single continuous cinema frame (never split frames or multiple panels).
3. Match spoken_text and action strictly: show the exact prop or background event being spoken about (e.g., open paper sketchbook with pencil drawings NEVER a laptop, patched blue backpack when talking about stitching/backpack, whispering children in background when narration mentions teasing).
4. Preserve exact species, ages, consistent facial features/hair, and exact clothing (e.g., Indonesian white shirt and red shorts school uniform).
5. CRITICAL FOR DIALOGUE CONTINUITY:
   - If shot_kind is "two_shot": place left_character on the left and right_character on the right standing naturally side by side facing each other, relaxed posture, NO tangled overlapping arms or hands on shoulders.
   - If shot_kind is "ots_two_shot": frame an over-the-shoulder two-shot where the addressee's shoulder and partial back of head stay visible in the foreground edge while focus_character faces and talks warmly TO them (never alone staring at camera!).
   - If shot_kind is "closeup": frame focus_character closely with clear emotion.
6. ANATOMY SAFETY: Always describe simple, clear, natural hand and arm poses (relaxed at sides, gently holding a backpack strap, holding a pencil on paper). NEVER describe overlapping hands or arms touching each other's body.
7. Respect is_interior strictly: if true, frame INSIDE a warm room and NEVER an exterior house roof.
8. No text, no speech bubbles, no laptop/computer, no miniature/toy/figurine words.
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
    return max(6.0, words / 2.2 + 2.4)


def _split_sentences(text):
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if p.strip()]
    return parts if parts else ([text.strip()] if (text or "").strip() else [])


def _group_speaker_turns(lines):
    """Kelompokkan baris dialog berurutan dengan pembicara sama menjadi turn."""
    turns = []
    for idx, ln in enumerate(lines):
        sp = ln.get("speaker")
        txt = (ln.get("text") or "").strip()
        if not txt:
            continue
        if turns and turns[-1]["speaker"] == sp:
            turns[-1]["line_indices"].append(idx)
            turns[-1]["texts"].append(txt)
        else:
            turns.append({"speaker": sp, "line_indices": [idx], "texts": [txt]})
    return turns


def plan_scene_shots(scene, video, *, duration_sec=None, max_shots=3):
    """Rencanakan shot sinematik yang sinkron langsung dengan giliran dialog & alur narasi."""
    sc_num = int(scene.get("id", 1))
    visual = scene.get("visual") or {}
    vis_actors = [a for a in visual.get("actors", []) if a.get("visible", True)]
    # Urutkan aktor berdasarkan posisi x (kiri ke kanan) untuk konsistensi regional IPAdapter
    sorted_actors = sorted(vis_actors, key=lambda a: float(a.get("x", 0.5)))
    actor_ids = [
        a["asset_id"].split(":")[1] if ":" in a["asset_id"] else a["asset_id"]
        for a in sorted_actors
    ]
    lines = [ln for ln in (scene.get("lines") or []) if (ln.get("text") or "").strip()]
    est_dur = float(duration_sec) if duration_sec else _estimate_scene_seconds(scene)

    primary_char = actor_ids[0] if actor_ids else None
    left_char = actor_ids[0] if len(actor_ids) >= 1 else None
    right_char = actor_ids[1] if len(actor_ids) >= 2 else None

    action_text = str(scene.get("action") or "")
    action_low = action_text.lower()
    all_text = " ".join(str(ln.get("text") or "") for ln in lines).strip()
    total_words = len(all_text.split())

    is_sleeping = any(k in action_low for k in ("tertidur", "tidur lelap", "kepala bersandar"))
    is_walking = (not is_sleeping) and any(k in action_low for k in ("berjalan", "menyusuri", "melangkah menuju"))
    is_writing = (not is_sleeping) and any(k in action_low for k in ("menggambar", "menorehkan", "menuliskan", "menulis"))

    turns = _group_speaker_turns(lines)
    distinct_speakers = [t["speaker"] for t in turns if t["speaker"]]

    shots = []

    # KASUS 1: Dialog multi-pembicara (>= 2 giliran tokoh berbicara!) -> 1 shot per giliran
    if len(turns) >= 2 and len(set(distinct_speakers)) >= 2 and max_shots >= 2:
        # Gabungkan turn ekstra jika > max_shots
        merged_turns = list(turns[:max_shots])
        if len(turns) > max_shots:
            for extra in turns[max_shots:]:
                merged_turns[-1]["line_indices"].extend(extra["line_indices"])
                merged_turns[-1]["texts"].extend(extra["texts"])

        turn_words = [max(4, len(" ".join(t["texts"]).split())) for t in merged_turns]
        sum_w = sum(turn_words)

        for idx_t, turn in enumerate(merged_turns):
            sp = turn["speaker"] or primary_char
            # Tentukan lawan bicara (addressee) yang hadir di scene agar TIDAK pernah lenyap!
            other_chars = [c for c in actor_ids if c != sp]
            addressee = other_chars[0] if other_chars else None
            spoken = " ".join(turn["texts"])

            if idx_t == 0:
                shot_kind = "two_shot" if len(actor_ids) >= 2 else "single"
                framing = (
                    "medium two-shot showing both characters facing each other warmly"
                    if len(actor_ids) >= 2
                    else "medium establishing shot"
                )
                cam = "slow_push_in"
            else:
                # Over-the-shoulder two-shot: pembicara menghadap lawan bicara yg bahunya tetap tampak!
                shot_kind = "ots_two_shot" if addressee else "closeup"
                framing = (
                    "warm over-the-shoulder two-shot looking past the listener's foreground shoulder "
                    "toward the speaking character who faces and speaks warmly to them"
                    if addressee
                    else "emotional medium close-up portrait"
                )
                cam = "gentle_drift" if idx_t % 2 == 1 else "slow_pull_out"

            shots.append({
                "shot_index": idx_t + 1,
                "shot_id": f"s{sc_num:02d}_shot{idx_t + 1:02d}",
                "weight_share": round(turn_words[idx_t] / sum_w, 3),
                "line_indices": list(turn["line_indices"]),
                "framing": framing,
                "shot_kind": shot_kind,
                "camera_preset": cam,
                "focus_character_id": sp,
                "addressee_character_id": addressee,
                "left_character_id": left_char,
                "right_character_id": right_char,
                "spoken_text": spoken,
                "beat_note": f"{action_text} | Dialog: {spoken}",
            })
        return shots

    # KASUS 2: Adegan 1 pembicara / narator yang cukup kaya (>= 2 kalimat atau >= 12 kata) -> 2 shot sinematik!
    sentences = _split_sentences(all_text)
    can_split_two = (
        max_shots >= 2
        and (not is_sleeping)
        and (total_words >= 12 or len(sentences) >= 2 or est_dur >= 9.0)
    )
    if can_split_two:
        if len(sentences) >= 2:
            mid = max(1, len(sentences) // 2)
            part1 = " ".join(sentences[:mid])
            part2 = " ".join(sentences[mid:])
        else:
            words = all_text.split()
            half = max(1, len(words) // 2)
            part1 = " ".join(words[:half])
            part2 = " ".join(words[half:])

        w1 = max(4, len(part1.split()))
        w2 = max(4, len(part2.split()))
        share1 = round(w1 / (w1 + w2), 3)
        share2 = round(1.0 - share1, 3)

        if is_writing and len(actor_ids) == 1:
            shots.append({
                "shot_index": 1,
                "shot_id": f"s{sc_num:02d}_shot01",
                "weight_share": share1,
                "line_indices": None,
                "framing": "medium three-quarter shot at a wooden desk showing the character and open paper sketchbook",
                "shot_kind": "single",
                "camera_preset": "slow_push_in",
                "focus_character_id": primary_char,
                "addressee_character_id": None,
                "left_character_id": left_char,
                "right_character_id": right_char,
                "spoken_text": part1,
                "beat_note": f"{action_text} | {part1}",
            })
            shots.append({
                "shot_index": 2,
                "shot_id": f"s{sc_num:02d}_shot02",
                "weight_share": share2,
                "line_indices": None,
                "framing": "intimate medium close-up looking up warmly with hopeful determined eyes above the open paper sketchbook",
                "shot_kind": "closeup",
                "camera_preset": "gentle_drift",
                "focus_character_id": primary_char,
                "addressee_character_id": None,
                "left_character_id": left_char,
                "right_character_id": right_char,
                "spoken_text": part2,
                "beat_note": f"Ekspresi harapan & tekad: {part2}",
            })
        elif is_walking:
            shots.append({
                "shot_index": 1,
                "shot_id": f"s{sc_num:02d}_shot01",
                "weight_share": share1,
                "line_indices": None,
                "framing": "wide establishing tracking shot down the village lane showing the character and surroundings",
                "shot_kind": "single",
                "camera_preset": "pan_right",
                "focus_character_id": primary_char,
                "addressee_character_id": None,
                "left_character_id": left_char,
                "right_character_id": right_char,
                "spoken_text": part1,
                "beat_note": f"{action_text} | {part1}",
            })
            shots.append({
                "shot_index": 2,
                "shot_id": f"s{sc_num:02d}_shot02",
                "weight_share": share2,
                "line_indices": None,
                "framing": "medium front-angle tracking shot showing determined face and backpack straps while walking forward",
                "shot_kind": "single",
                "camera_preset": "slow_push_in",
                "focus_character_id": primary_char,
                "addressee_character_id": None,
                "left_character_id": left_char,
                "right_character_id": right_char,
                "spoken_text": part2,
                "beat_note": f"Langkah tegap penuh tekad: {part2}",
            })
        else:
            is_two = len(actor_ids) >= 2
            shots.append({
                "shot_index": 1,
                "shot_id": f"s{sc_num:02d}_shot01",
                "weight_share": share1,
                "line_indices": None,
                "framing": "medium two-shot showing both characters together naturally" if is_two else "medium establishing shot",
                "shot_kind": "two_shot" if is_two else "single",
                "camera_preset": "slow_push_in",
                "focus_character_id": primary_char,
                "addressee_character_id": right_char if is_two else None,
                "left_character_id": left_char,
                "right_character_id": right_char,
                "spoken_text": part1,
                "beat_note": f"{action_text} | {part1}",
            })
            shots.append({
                "shot_index": 2,
                "shot_id": f"s{sc_num:02d}_shot02",
                "weight_share": share2,
                "line_indices": None,
                "framing": (
                    "closer emotional two-shot highlighting both characters' heartfelt expressions"
                    if is_two
                    else "expressive medium close-up portrait capturing heartfelt emotion"
                ),
                "shot_kind": "two_shot" if is_two else "closeup",
                "camera_preset": "slow_pull_out" if sc_num % 2 == 0 else "gentle_drift",
                "focus_character_id": primary_char,
                "addressee_character_id": right_char if is_two else None,
                "left_character_id": left_char,
                "right_character_id": right_char,
                "spoken_text": part2,
                "beat_note": part2,
            })
        return shots

    # KASUS 3: Adegan tenang / pendek (misal tertidur pulas) -> 1 shot sinematik penuh
    framing = (
        "medium tracking walking shot"
        if is_walking
        else "intimate medium shot"
        if is_sleeping
        else "medium two-shot showing both characters naturally"
        if len(actor_ids) >= 2
        else "medium establishing shot"
    )
    cam = "pan_right" if is_walking else ("slow_pull_out" if is_sleeping else "slow_push_in")
    shots.append({
        "shot_index": 1,
        "shot_id": f"s{sc_num:02d}_shot01",
        "weight_share": 1.0,
        "line_indices": list(range(len(lines))) if lines else None,
        "framing": framing,
        "shot_kind": "two_shot" if len(actor_ids) >= 2 else "single",
        "camera_preset": cam,
        "focus_character_id": primary_char,
        "addressee_character_id": right_char if len(actor_ids) >= 2 else None,
        "left_character_id": left_char,
        "right_character_id": right_char,
        "spoken_text": all_text,
        "beat_note": action_text,
    })
    return shots


def _translate_emotion_en(text):
    low = (text or "").lower()
    if any(k in low for k in ("menangis haru", "berbuah manis", "bersyukur dan bangga")):
        return "tears of joy, deeply proud and happy smile"
    if any(k in low for k in ("tertidur", "terlelap", "pulas")):
        return "peacefully fast asleep with closed eyes"
    if any(k in low for k in ("sedih", "maaf", "kecewa", "rendah", "lesu", "lelah")):
        return "gentle apologetic tender expression"
    if any(k in low for k in ("bahagia", "gembira", "ceria", "bangga", "berseri", "senyum")):
        return "warm radiant heartfelt smile"
    if any(k in low for k in ("fokus", "tekad", "tegap", "gigih", "serius", "pantang")):
        return "determined focused confident expression"
    return "warm natural expressive face"


def _character_identity_anchor_en(spec):
    """Jangkar identitas visual konsisten per tokoh (dipakai di potret referensi & tiap shot)."""
    if spec.get("species") == "fish":
        return "a cute expressive blue animated fish character with bright round eyes and flowing fins"
    age = spec.get("age", "adult")
    fem = spec.get("is_female", False)
    if age == "child":
        if fem:
            return "a 9-year-old Indonesian girl with warm tan skin, dark brown hair, expressive dark brown eyes"
        return "a 9-year-old Indonesian boy with neat side-parted dark brown hair, warm tan skin, expressive dark brown eyes"
    if age == "elder":
        if fem:
            return "a kind elderly Indonesian grandmother with silver hair tied neatly in a bun and warm tan skin"
        return "a kind elderly Indonesian grandfather with short grey hair and warm tan skin"
    if fem:
        return "a gentle Indonesian mother in her 40s with dark hair tied neatly in a low bun, warm tan skin, kind brown eyes"
    return "a kind Indonesian adult man in his 40s with neat short black hair and warm tan skin"


def _describe_character_en(cid, cdef, sdef, sid, expr_text, *, include_outfit=True):
    spec = infer_actor_spec(
        cid,
        cdef.get("name", cid),
        cdef.get("description", ""),
        sdef.get("description", ""),
        sid,
    )
    emo = _translate_emotion_en(expr_text)
    who = _character_identity_anchor_en(spec)
    if spec.get("species") == "fish":
        return f"{who}, {emo}"

    extras = []
    if include_outfit:
        if spec.get("outfit_style") == "uniform":
            extras.append("wearing crisp white collared shirt and red shorts Indonesian elementary school uniform")
        elif spec.get("outfit_style") == "formal":
            extras.append("wearing a neat collared batik or button-up shirt")
        elif spec.get("is_female", False):
            extras.append("wearing a simple modest light olive cotton blouse")
        else:
            extras.append("wearing a simple casual beige cotton t-shirt")

    if spec.get("glasses_style"):
        extras.append("wearing round glasses")
    if spec.get("hair_style") == "hijab":
        extras.append("wearing modest hijab")

    extra_s = (" " + ", ".join(extras)) if extras else ""
    return f"{who}{extra_s}, {emo}"


def _translate_action_en(action_text, props, spoken_text="", shot_kind="single", shot_index=1):
    low = (action_text or "").lower()
    spoken_low = (spoken_text or "").lower()
    prop_low = " ".join(str(p).lower() for p in (props or []))
    combined = f"{low} {spoken_low}"

    # KASUS OVER-THE-SHOULDER DIALOG: jaga kesinambungan lawan bicara & properti yang disebut!
    if shot_kind == "ots_two_shot":
        prop_bit = ""
        if any(k in spoken_low for k in ("tas", "ransel", "jahitan")) or "ransel" in prop_low:
            prop_bit = " holding his worn patched blue fabric backpack gently with both hands"
        elif any(k in spoken_low for k in ("surat", "beasiswa", "formulir")):
            prop_bit = " holding a crisp paper letter gently"
        elif any(k in spoken_low for k in ("buku", "catatan")):
            prop_bit = " holding an open paper sketchbook"
        return (
            f"looking up and speaking warmly to the other person facing them{prop_bit}, "
            "natural relaxed posture, clear well-formed hands"
        )

    if any(k in low for k in ("tertidur", "tidur lelap", "kepala bersandar")):
        return (
            "sleeping peacefully with head resting on folded arms over an open paper exercise book "
            "on a humble wooden desk beside a small glowing oil lamp"
        )
    if any(k in low for k in ("menggambar", "gedung tinggi")):
        if shot_kind == "closeup":
            return (
                "looking up with hopeful inspired eyes above an open paper sketchbook showing pencil drawings "
                "of tall skyscrapers on a wooden desk, holding a wooden pencil naturally"
            )
        return (
            "sitting at a humble wooden desk drawing tall dream skyscrapers on an open paper sketchbook "
            "with a wooden pencil in hand, a worn patched blue backpack resting beside the chair"
        )
    if any(k in low for k in ("menorehkan", "menuliskan", "menulis", "mengisi lembar", "ujian")):
        return "writing carefully with a wooden pencil on white paper sheets on a wooden desk, clear natural hands"
    if any(k in low for k in ("berjalan", "menyusuri", "melangkah")):
        bag = " wearing a worn patched blue fabric backpack on his shoulders" if ("ransel" in prop_low or "tas" in combined) else ""
        if shot_index == 1 and any(k in spoken_low for k in ("ejekan", "mengejek", "usang")):
            return (
                f"walking forward steadily down a sunlit Indonesian village cobblestone lane{bag}, "
                "while two village children whisper and point subtly in the softly blurred background, "
                "relaxed natural swinging arms"
            )
        return (
            f"walking forward purposefully with chin held high down a sunlit Indonesian village lane{bag}, "
            "natural walking stride, relaxed arms"
        )
    if any(k in low for k in ("memeluk", "peluk")):
        letter = " holding an official paper scholarship letter" if ("surat" in combined or "beasiswa" in combined) else ""
        return f"standing close side by side smiling with tears of joy{letter}, warm affectionate moment, clear natural hands"
    if any(k in low for k in ("mengelus", "menjahit")) or shot_kind == "two_shot":
        bag = " with a worn patched blue fabric backpack visible beside them" if ("ransel" in prop_low or "tas" in combined) else ""
        return (
            f"standing side by side warmly facing each other in heartfelt conversation{bag}, "
            "relaxed natural posture, arms resting naturally with clear well-formed hands"
        )
    if any(k in low for k in ("memasang bingkai", "etalase", "toko")):
        return "standing proudly inside a bright cozy small family stationery shop filled with books and notebooks, relaxed posture"
    if any(k in low for k in ("berenang", "terumbu", "karang")):
        return "swimming gracefully through a colorful sunlit coral reef"
    if any(k in low for k in ("mendampingi", "latihan", "kelas", "olimpiade")):
        return "talking encouragingly beside a wooden school desk with paper workbook in a warm classroom, clear natural posture"
    return "having a warm heartfelt conversation with relaxed natural posture and clear hands"


def _fallback_english_prompt(scene, shot, video):
    """Penyusun prompt 100% bahasa Inggris ringkas, konsisten wajah, aman anatomi, sinkron narasi."""
    bible = video.get("story_bible") or {}
    script = video.get("script") or {}
    char_defs = {c["id"]: c for c in bible.get("characters", [])}
    loc_defs = {loc["id"]: loc for loc in bible.get("locations", [])}
    state_defs = {st["id"]: st for st in script.get("character_states", [])}
    visual = scene.get("visual") or {}
    lighting = (visual.get("lighting") or {}).get("mode", "warm")

    vis_actors = sorted(
        [a for a in visual.get("actors", []) if a.get("visible", True)],
        key=lambda a: float(a.get("x", 0.5)),
    )
    focus_cid = shot.get("focus_character_id")
    addressee_cid = shot.get("addressee_character_id")
    shot_kind = shot.get("shot_kind", "single")

    actor_by_cid = {}
    for act in vis_actors:
        aid = act["asset_id"]
        parts = aid.split(":")
        cid = parts[1] if len(parts) >= 2 else aid
        actor_by_cid[cid] = (act, parts[2] if len(parts) >= 3 else "")

    def desc_cid(cid):
        act, sid = actor_by_cid.get(cid, ({}, ""))
        return _describe_character_en(
            cid,
            char_defs.get(cid, {}),
            state_defs.get(sid, {}),
            sid,
            str(act.get("expression") or ""),
        )

    if shot_kind == "ots_two_shot" and focus_cid and addressee_cid:
        speaker_desc = desc_cid(focus_cid)
        addr_spec = infer_actor_spec(
            addressee_cid,
            char_defs.get(addressee_cid, {}).get("name", addressee_cid),
            char_defs.get(addressee_cid, {}).get("description", ""),
            "",
            "",
        )
        addr_role = (
            "his mother in her 40s with dark hair in a low bun"
            if (addr_spec.get("is_female") and addr_spec.get("age") != "child")
            else "the 9-year-old boy"
            if addr_spec.get("age") == "child"
            else "the adult listener"
        )
        subjects = (
            f"{speaker_desc}, seen over the foreground shoulder and partial side profile of {addr_role} "
            "who stands warmly facing them"
        )
    elif shot_kind == "two_shot" and len(vis_actors) >= 2:
        cids = list(actor_by_cid.keys())
        subjects = f"on the left {desc_cid(cids[0])}, and on the right {desc_cid(cids[1])}"
    elif focus_cid and focus_cid in actor_by_cid:
        subjects = desc_cid(focus_cid)
    elif vis_actors:
        first_cid = next(iter(actor_by_cid.keys()))
        subjects = desc_cid(first_cid)
    else:
        subjects = "an atmospheric storybook setting"

    loc_id = scene.get("location", "")
    loc_def = loc_defs.get(loc_id, {})
    loc_low = f"{loc_id} {loc_def.get('name', '')}".lower()
    is_interior = scene_needs_interior_variant(scene, loc_def.get("name", loc_id))

    if any(k in loc_low for k in ("terumbu", "laut", "karang")):
        setting = "underwater vibrant coral reef with dappled sunlight"
    elif any(k in loc_low for k in ("sekolah", "kelas")):
        setting = "inside a warm sunlit Indonesian village classroom with wooden desks and arched windows"
    elif any(k in loc_low for k in ("jalan", "gang")):
        setting = "on a sunlit tropical Indonesian village cobblestone lane lined with colorful clay houses"
    elif any(k in loc_low for k in ("toko", "warung")):
        setting = "inside a bright cozy small family stationery shop filled with books and notebooks"
    elif is_interior:
        setting = "inside a humble cozy Indonesian wooden house room with warm wooden walls and a small window"
    else:
        setting = "on the cozy wooden front porch of a modest Indonesian village house"

    lighting_map = {
        "warm": "warm golden cinematic light",
        "day": "bright soft morning sunlight",
        "dusk": "soft warm sunset glow",
        "night": "cozy night room lit by a warm glowing oil lamp, blue moonlight outside window",
        "dark": "dramatic midnight light with a warm glowing desk lamp",
    }
    light_desc = lighting_map.get(lighting, "warm cinematic lighting")

    action_en = _translate_action_en(
        scene.get("action") or "",
        scene.get("props") or [],
        spoken_text=shot.get("spoken_text") or "",
        shot_kind=shot_kind,
        shot_index=int(shot.get("shot_index", 1)),
    )
    prompt = f"{shot['framing']} of {subjects}, {action_en}, {setting}, {light_desc}, {STYLE_POSITIVE}"

    negative = STYLE_NEGATIVE
    if shot_kind == "closeup" and not addressee_cid:
        negative = "two people, multiple people, crowd, extra person, " + negative
    if is_interior:
        negative = "exterior house, outside roof, outdoor building facade, street view, " + negative
    return prompt, negative, is_interior


def compose_shot_prompt(scene, shot, video, *, cache_dir=None, use_llm=True):
    """Susun prompt SDXL 100% bahasa Inggris (LLM + cache v3 terpisah + fallback Inggris)."""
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
        "shot_index": shot.get("shot_index", 1),
        "shot_framing": shot["framing"],
        "shot_kind": shot.get("shot_kind", "single"),
        "focus_character_id": shot.get("focus_character_id"),
        "addressee_character_id": shot.get("addressee_character_id"),
        "left_character_id": shot.get("left_character_id"),
        "right_character_id": shot.get("right_character_id"),
        "spoken_text": shot.get("spoken_text", ""),
        "beat_note": shot.get("beat_note", ""),
        "action": scene.get("action", ""),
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

    cache_key = digest({"v": 3, **payload})[:16]
    cache_file = (cache_dir / f"{shot['shot_id']}-{cache_key}.prompt.json") if cache_dir else None
    if cache_file and cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached.get("prompt") and cached.get("negative"):
                if (not use_llm) or cached.get("source") == "llm":
                    return cached["prompt"], cached["negative"], is_interior
        except (OSError, ValueError):
            pass

    if use_llm:
        try:
            raw = llm.chat(
                PROMPT_SYSTEM,
                json.dumps(payload, ensure_ascii=False),
                temperature=0.25,
                max_tokens=260,
                timeout=60,
            )
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
            parsed = json.loads(cleaned)
            base_prompt = str(parsed.get("prompt") or "").strip()
            extra_neg = str(parsed.get("negative") or "").strip()
            if base_prompt and len(base_prompt.split()) >= 10:
                # Bersihkan kata 'notebook' agar SDXL tidak menggambar laptop
                base_prompt = re.sub(r"\bnotebook\b", "open paper sketchbook", base_prompt, flags=re.I)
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
            pass

    prompt, negative, is_interior = _fallback_english_prompt(scene, shot, video)
    if cache_file:
        write_json(cache_file, {"prompt": prompt, "negative": negative, "source": "deterministic"})
    return prompt, negative, is_interior


def _create_face_crop(src_png, dst_png):
    """Potong ketat area wajah/kepala (72% atas) dari potret 3D agar IPAdapter mengunci wajah tanpa membocorkan baju."""
    if dst_png.exists() and dst_png.stat().st_size > 1000:
        return dst_png
    with Image.open(src_png) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        crop_s = int(min(w, h) * 0.72)
        left = max(0, (w - crop_s) // 2)
        top = 0
        cropped = rgb.crop((left, top, left + crop_s, top + crop_s)).resize((768, 768), Image.Resampling.LANCZOS)
        tmp = dst_png.with_suffix(".tmp")
        cropped.save(tmp, format="PNG")
        tmp.replace(dst_png)
    return dst_png


def _ensure_regional_masks(refs_dir, width=KEYFRAME_WIDTH, height=KEYFRAME_HEIGHT):
    """Buat mask kiri & kanan bergradasi halus untuk regional IPAdapter 2 tokoh."""
    left_path = refs_dir / f"mask_left_{width}x{height}.png"
    right_path = refs_dir / f"mask_right_{width}x{height}.png"
    if left_path.exists() and right_path.exists():
        return left_path, right_path

    # Gradasi lembut di rentang 42%..58% lebar agar transisi tengah alami tanpa garis keras
    x0 = int(width * 0.42)
    x1 = int(width * 0.58)
    span = max(1, x1 - x0)

    left_img = Image.new("RGB", (width, height), (0, 0, 0))
    right_img = Image.new("RGB", (width, height), (0, 0, 0))
    left_row = []
    right_row = []
    for x in range(width):
        if x <= x0:
            lv, rv = 255, 0
        elif x >= x1:
            lv, rv = 0, 255
        else:
            t = (x - x0) / span
            lv = int(round((1.0 - t) * 255))
            rv = int(round(t * 255))
        left_row.append((lv, lv, lv))
        right_row.append((rv, rv, rv))
    left_img.putdata(left_row * height)
    right_img.putdata(right_row * height)
    left_img.save(left_path, format="PNG")
    right_img.save(right_path, format="PNG")
    return left_path, right_path


def ensure_character_references(video_id, video, client, checkpoint, refs_dir, *, seed=43):
    """Render potret referensi 3D 1024x1024 + face-crop per tokoh (latar netral, anti bocor baju)."""
    refs_dir.mkdir(parents=True, exist_ok=True)
    bible = video.get("story_bible") or {}
    ref_paths = {}

    for char in bible.get("characters", []):
        cid = char["id"]
        name = char.get("name", cid)
        safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", cid)
        ref_png = refs_dir / f"ref3d_{safe}.png"
        face_png = refs_dir / f"ref3d_{safe}_face.png"

        if not (ref_png.exists() and ref_png.stat().st_size > 1000):
            char_en = _describe_character_en(cid, char, {}, "", "warm gentle smile", include_outfit=False)
            prompt = (
                f"close-up head and shoulders character portrait of {char_en}, "
                f"facing slightly three-quarter front, plain soft neutral warm studio backdrop, "
                f"clear facial features, {STYLE_POSITIVE}"
            )
            ref_seed = int(digest([video_id, "char_ref_3d_v3", cid, seed])[:16], 16)
            print(f"  Merender potret referensi 3D 1024x1024: {name} ({cid})...", flush=True)
            client.generate(
                prompt,
                ref_png,
                seed=ref_seed,
                negative_prompt="backpack, bag straps, complex background, hands, " + STYLE_NEGATIVE,
                width=REF_SIZE,
                height=REF_SIZE,
                steps=26,
                cfg=6.5,
            )
        _create_face_crop(ref_png, face_png)
        ref_paths[cid] = face_png

    return ref_paths


def discover_storybook_keyframes(video_id):
    """Muat daftar keyframe (dan video Wan 2.2 jika sudah dianimasikan) dari manifest.json."""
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
                entry = {**sh, "abs_path": p}
                vf = sh.get("video_file")
                if vf:
                    vp = base / vf
                    if vp.exists() and vp.stat().st_size > 10_000:
                        entry["video_abs_path"] = vp
                valid_shots.append(entry)
        if valid_shots:
            by_scene[sid] = valid_shots
    return by_scene


def ensure_storybook_keyframes(
    video_id,
    *,
    scenes_limit=None,
    seed=43,
    weight=0.56,
    use_llm=True,
    plan_only=False,
    animate=False,
    emit_events=True,
):
    """Render semua keyframe 3D Storybook v3 (sinkron dialog + konsisten wajah + aman anatomi)."""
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
            "version": 3,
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

    ipadapter_cfg = None
    has_image_to_mask = False
    try:
        nodes = client.call("/object_info")
        ip_model, clip_model, _, _ = choose_ipadapter_models(nodes)
        ipadapter_cfg = (ip_model, clip_model)
        has_image_to_mask = "ImageToMask" in nodes
        print(
            f"IPAdapter aktif (face-lock v3, regional={'YA' if has_image_to_mask else 'TIDAK'}): "
            f"{ip_model} + {clip_model}",
            flush=True,
        )
    except ValueError as exc:
        print(f"Catatan: IPAdapter tidak aktif ({exc}); memakai SDXL standar.", flush=True)

    if emit_events:
        events.emit(
            "bayu",
            "say",
            f"Memulai render {total_shots} keyframe 3D Storybook v3 ({len(scene_plans)} scene, {KEYFRAME_WIDTH}x{KEYFRAME_HEIGHT}) untuk {video_id}...",
            video_id=video_id,
        )

    ref_paths = {}
    uploaded_refs = {}
    uploaded_masks = None
    if ipadapter_cfg:
        ref_paths = ensure_character_references(video_id, video, client, checkpoint, refs_dir, seed=seed)
        if has_image_to_mask:
            left_m, right_m = _ensure_regional_masks(refs_dir, KEYFRAME_WIDTH, KEYFRAME_HEIGHT)
            uploaded_masks = (upload_png(client, left_m), upload_png(client, right_m))

    done_count = 0
    manifest_scenes = []
    for sp in scene_plans:
        sc_num = sp["scene_id"]
        rendered_shots = []
        for sh in sp["shots"]:
            done_count += 1
            shot_id = sh["shot_id"]
            shot_kind = sh.get("shot_kind", "single")
            focus_cid = sh.get("focus_character_id")
            left_cid = sh.get("left_character_id")
            right_cid = sh.get("right_character_id")

            # Pilih mode IPAdapter:
            # - two_shot dengan 2 ref + mask regional -> dual regional IPAdapter (kedua wajah konsisten!)
            # - single / closeup / ots_two_shot -> IPAdapter face-crop pada focus_character_id!
            use_dual = bool(
                ipadapter_cfg
                and uploaded_masks
                and shot_kind == "two_shot"
                and left_cid in ref_paths
                and right_cid in ref_paths
                and left_cid != right_cid
            )
            use_single = bool(
                (not use_dual)
                and ipadapter_cfg
                and focus_cid
                and focus_cid in ref_paths
            )

            ref_sig = None
            if use_dual:
                ref_sig = [
                    image_details(ref_paths[left_cid])["sha256"],
                    image_details(ref_paths[right_cid])["sha256"],
                ]
            elif use_single:
                ref_sig = image_details(ref_paths[focus_cid])["sha256"]

            shot_seed = int(digest([video_id, "v3", shot_id, seed])[:16], 16)
            eff_weight = round(weight * 0.84, 3) if use_dual else (weight if use_single else 0.0)
            cache_sig = digest({
                "v": 3,
                "w": KEYFRAME_WIDTH,
                "h": KEYFRAME_HEIGHT,
                "prompt": sh["prompt"],
                "negative": sh["negative"],
                "seed": shot_seed,
                "checkpoint": checkpoint,
                "ref_sig": ref_sig,
                "mode": "dual" if use_dual else ("single" if use_single else "none"),
                "weight": eff_weight,
            })[:12]
            out_png = folder / f"{shot_id}-{cache_sig}.png"
            meta_file = out_png.with_suffix(".meta.json")

            if out_png.exists() and meta_file.exists():
                print(f"[{done_count}/{total_shots}] Pakai keyframe tersimpan: {out_png.name}", flush=True)
            else:
                mode_label = "DUAL-IPAdapter" if use_dual else ("IPAdapter-Face" if use_single else "SDXL")
                if emit_events:
                    events.emit(
                        "bayu",
                        "say",
                        f"Merender keyframe {shot_id} ({done_count}/{total_shots}, {mode_label})...",
                        video_id=video_id,
                    )
                print(
                    f"[{done_count}/{total_shots}] Merender ComfyUI {KEYFRAME_WIDTH}x{KEYFRAME_HEIGHT}: "
                    f"{shot_id} ({shot_kind}, {mode_label})...",
                    flush=True,
                )
                if use_dual:
                    for cid in (left_cid, right_cid):
                        if cid not in uploaded_refs:
                            uploaded_refs[cid] = upload_png(client, ref_paths[cid])
                    graph = dual_character_variant_graph(
                        checkpoint=checkpoint,
                        ipadapter_model=ipadapter_cfg[0],
                        clip_vision_model=ipadapter_cfg[1],
                        left_reference_image=uploaded_refs[left_cid],
                        right_reference_image=uploaded_refs[right_cid],
                        left_mask_image=uploaded_masks[0],
                        right_mask_image=uploaded_masks[1],
                        prompt=sh["prompt"],
                        negative_prompt=sh["negative"],
                        seed=shot_seed,
                        weight=eff_weight,
                        start_at=0.0,
                        end_at=0.76,
                        weight_type="ease in-out",
                        width=KEYFRAME_WIDTH,
                        height=KEYFRAME_HEIGHT,
                        steps=28,
                        cfg=6.5,
                    )
                    run_graph(client, graph, out_png)
                elif use_single:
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
                        weight=eff_weight,
                        start_at=0.0,
                        end_at=0.80,
                        weight_type="ease in-out",
                        width=KEYFRAME_WIDTH,
                        height=KEYFRAME_HEIGHT,
                        steps=28,
                        cfg=6.5,
                    )
                    run_graph(client, graph, out_png)
                else:
                    client.generate(
                        sh["prompt"],
                        out_png,
                        seed=shot_seed,
                        negative_prompt=sh["negative"],
                        width=KEYFRAME_WIDTH,
                        height=KEYFRAME_HEIGHT,
                        steps=28,
                        cfg=6.5,
                    )
                write_json(meta_file, {
                    "video_id": video_id,
                    "scene_id": sc_num,
                    "shot_id": shot_id,
                    "seed": shot_seed,
                    "size": [KEYFRAME_WIDTH, KEYFRAME_HEIGHT],
                    "shot_kind": shot_kind,
                    "focus_character_id": focus_cid,
                    "addressee_character_id": sh.get("addressee_character_id"),
                    "ipadapter_mode": "dual" if use_dual else ("single" if use_single else "none"),
                    "spoken_text": sh.get("spoken_text", ""),
                    "prompt": sh["prompt"],
                    "negative": sh["negative"],
                    "image": image_details(out_png),
                })

            rendered_shots.append({
                "shot_id": shot_id,
                "shot_index": sh["shot_index"],
                "file": out_png.name,
                "weight_share": sh["weight_share"],
                "line_indices": sh.get("line_indices"),
                "shot_kind": shot_kind,
                "framing": sh["framing"],
                "camera_preset": sh["camera_preset"],
                "focus_character_id": focus_cid,
                "addressee_character_id": sh.get("addressee_character_id"),
                "spoken_text": sh.get("spoken_text", ""),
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
        "version": 3,
        "video_id": video_id,
        "bible_revision": video.get("bible_revision"),
        "script_revision": (video.get("script") or {}).get("script_revision"),
        "total_shots": total_shots,
        "scenes": manifest_scenes,
    })

    if animate:
        from .wan_animator import animate_storybook_shots
        animate_storybook_shots(
            video_id,
            scenes_limit=scenes_limit,
            seed=seed,
            emit_events=emit_events,
        )

    return manifest_path, manifest_scenes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID pekerjaan (misal 2026-w47-03)")
    parser.add_argument("--scenes", type=int, help="Batasi jumlah scene (misal 3 untuk uji cepat)")
    parser.add_argument("--seed", type=int, default=43)
    parser.add_argument("--weight", type=float, default=0.56, help="Bobot IPAdapter face-lock (default 0.56)")
    parser.add_argument("--no-llm", action="store_true", help="Susun prompt Inggris deterministik tanpa LLM")
    parser.add_argument("--plan-only", action="store_true", help="Hanya susun rencana shot & prompt tanpa ComfyUI")
    parser.add_argument("--animate", action="store_true", help="Sekaligus hidupkan tiap keyframe menjadi MP4 bergerak via Wan 2.2 TI2V")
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
                animate=args.animate,
            )
        label = "RENCANA KEYFRAME" if args.plan_only else "KEYFRAME STORYBOOK v3 SIAP"
        print(f"{label} ({len(result)} scene): {path}")
    except Exception as exc:
        raise SystemExit(f"Keyframe storybook gagal: {exc}") from None


if __name__ == "__main__":
    main()
