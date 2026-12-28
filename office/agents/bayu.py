"""Bayu - Visual Director: menghasilkan scene_timeline.json (1 base_world konsisten + beat_actions 3D)."""
from .. import llm

CAMERA_PRESETS = (
    "isometric_front",
    "isometric_side",
    "top_down_tilt",
    "low_angle_hero",
    "close_up",
)

OBJECT_TYPES = (
    "parametric_house",
    "parametric_house_l",
    "parametric_roof_overhang",
    "parametric_pool",
    "parametric_wall",
    "parametric_road",
    "parametric_block",
    "prefab_tree_cluster",
    "prefab_chibi",
    "prefab_furniture",
    "prefab_car",
    "prefab_cloud",
    "prefab_lamp",
    "prefab_bench",
    "prefab_solar_panel",
)

ANIMATION_ACTIONS = (
    "drop_in",
    "move_to",
    "scale_to",
    "rotate_to",
    "morph_to_l",
    "highlight_pulse",
    "show",
    "hide",
)

OVERLAY_TYPES = (
    "cross_mark",
    "check_mark",
    "arrow_wind",
    "arrow_sun",
    "heat_glow",
    "rain_zone",
    "dimension_tag",
)

SYSTEM = (
    "Kamu Bayu, Visual Director 3D Isometric Explainer untuk Three.js / Remotion.\n"
    "PENTING: JANGAN membuat prompt gambar terpisah per scene! Definisikan SATU dunia dasar "
    "(`base_world`) yang konsisten secara spasial, lalu gerakkan/ubah objeknya secara bertahap "
    "lewat `beat_actions` untuk setiap `beat_id`.\n"
    "Gunakan koordinat 3D [x, y, z] yang proporsional dengan `ground_size` [width, depth] (tanah berpusat di [0, 0, 0]).\n"
    f"Tipe objek valid: {list(OBJECT_TYPES)}\n"
    f"Preset kamera valid: {list(CAMERA_PRESETS)}\n"
    f"Aksi animasi valid: {list(ANIMATION_ACTIONS)}\n"
    f"Tipe overlay 3D valid: {list(OVERLAY_TYPES)}"
)


def _mock_timeline(script):
    beats = script.get("beats") or []
    base_world = {
        "ground_size": [15, 20],
        "ground_color": "#86EFAC",
        "sky_color": "#E0F2FE",
        "camera_preset": "isometric_front",
        "objects": [
            {
                "id": "house_main",
                "type": "parametric_house",
                "pos": [0.0, 0.0, 0.0],
                "size": [7.5, 3.8, 9.0],
                "color": "#F8FAFC",
                "roof_color": "#EA580C",
                "visible": True,
            },
            {
                "id": "house_wing",
                "type": "parametric_house",
                "pos": [-2.8, 0.0, -5.0],
                "size": [4.8, 3.4, 4.4],
                "color": "#F1F5F9",
                "roof_color": "#EA580C",
                "visible": False,
            },
            {
                "id": "roof_overhang",
                "type": "parametric_roof_overhang",
                "pos": [1.8, 3.8, -3.5],
                "size": [9.2, 0.45, 7.6],
                "color": "#C2410C",
                "visible": False,
            },
            {
                "id": "garden_pool",
                "type": "parametric_pool",
                "pos": [-2.6, 0.05, 3.8],
                "size": [4.2, 0.25, 3.2],
                "color": "#38BDF8",
                "visible": False,
            },
            {
                "id": "trees",
                "type": "prefab_tree_cluster",
                "pos": [-5.2, 0.0, 6.2],
                "scale": [1.0, 1.0, 1.0],
                "visible": True,
            },
            {
                "id": "host_chibi",
                "type": "prefab_chibi",
                "pos": [4.6, 0.0, 6.5],
                "scale": [1.0, 1.0, 1.0],
                "visible": True,
            },
            {
                "id": "cloud_sky",
                "type": "prefab_cloud",
                "pos": [-4.0, 7.8, -6.0],
                "scale": [1.2, 1.0, 1.0],
                "visible": True,
            },
        ],
    }

    beat_actions = []
    for beat in beats:
        bid = beat["beat_id"]
        btype = beat.get("type", "solution")
        text_low = (beat.get("text") or "").lower()

        if bid == 1 or btype == "hook":
            beat_actions.append(
                {
                    "beat_id": bid,
                    "camera": "top_down_tilt",
                    "atmosphere": "clear",
                    "animations": [
                        {"target": "house_main", "action": "drop_in", "duration_sec": 0.65},
                    ],
                    "overlays": [
                        {"type": "cross_mark", "world_pos": [-5.5, 1.2, 0.0], "color": "danger"},
                        {"type": "cross_mark", "world_pos": [5.5, 1.2, 0.0], "color": "danger"},
                        {"type": "cross_mark", "world_pos": [0.0, 1.2, 7.5], "color": "danger"},
                        {"type": "cross_mark", "world_pos": [0.0, 1.2, -7.5], "color": "danger"},
                    ],
                }
            )
        elif btype == "problem" and any(k in text_low for k in ("hujan", "tampias", "basah")):
            beat_actions.append(
                {
                    "beat_id": bid,
                    "camera": "isometric_side",
                    "atmosphere": "rain",
                    "animations": [
                        {"target": "house_main", "action": "highlight_pulse", "color": "danger", "duration_sec": 0.8},
                    ],
                    "overlays": [
                        {"type": "rain_zone", "world_pos": [0.0, 5.5, 0.0], "color": "danger"},
                        {"type": "cross_mark", "world_pos": [1.5, 1.8, 1.2], "color": "danger"},
                    ],
                }
            )
        elif btype == "problem":
            beat_actions.append(
                {
                    "beat_id": bid,
                    "camera": "isometric_front",
                    "atmosphere": "sun_heat",
                    "animations": [
                        {"target": "house_main", "action": "move_to", "to": [2.4, 0.0, -4.0], "duration_sec": 0.8},
                        {"target": "house_main", "action": "highlight_pulse", "color": "danger", "duration_sec": 0.9},
                    ],
                    "overlays": [
                        {"type": "heat_glow", "world_pos": [2.4, 2.5, -4.0], "color": "danger"},
                        {"type": "arrow_sun", "world_pos": [4.5, 5.2, -2.0], "color": "danger"},
                    ],
                }
            )
        elif btype == "solution" and any(k in text_low for k in ("tritisan", "ventilasi", "angin", "jendela")):
            beat_actions.append(
                {
                    "beat_id": bid,
                    "camera": "isometric_side",
                    "atmosphere": "wind",
                    "animations": [
                        {"target": "roof_overhang", "action": "show", "duration_sec": 0.5},
                        {"target": "roof_overhang", "action": "drop_in", "duration_sec": 0.6},
                    ],
                    "overlays": [
                        {"type": "arrow_wind", "world_pos": [-2.2, 2.2, 2.0], "color": "solution"},
                        {"type": "arrow_wind", "world_pos": [2.2, 2.2, -3.0], "color": "solution"},
                        {"type": "check_mark", "world_pos": [2.0, 4.8, -3.2], "color": "solution"},
                    ],
                }
            )
        elif btype == "solution":
            beat_actions.append(
                {
                    "beat_id": bid,
                    "camera": "isometric_front",
                    "atmosphere": "clear",
                    "animations": [
                        {"target": "house_main", "action": "move_to", "to": [2.6, 0.0, -3.8], "duration_sec": 0.75},
                        {"target": "house_wing", "action": "show", "duration_sec": 0.45},
                        {"target": "house_wing", "action": "drop_in", "duration_sec": 0.6},
                        {"target": "garden_pool", "action": "show", "duration_sec": 0.5},
                    ],
                    "overlays": [
                        {"type": "check_mark", "world_pos": [-2.5, 1.8, 3.8], "color": "solution"},
                    ],
                }
            )
        elif btype == "payoff":
            beat_actions.append(
                {
                    "beat_id": bid,
                    "camera": "low_angle_hero",
                    "atmosphere": "clear",
                    "animations": [
                        {"target": "trees", "action": "scale_to", "scale": [1.2, 1.25, 1.2], "duration_sec": 0.7},
                        {"target": "host_chibi", "action": "move_to", "to": [-1.2, 0.0, 5.2], "duration_sec": 0.8},
                    ],
                    "overlays": [
                        {"type": "check_mark", "world_pos": [0.0, 4.5, 0.0], "color": "solution"},
                        {"type": "arrow_wind", "world_pos": [-1.5, 2.4, 1.5], "color": "solution"},
                    ],
                }
            )
        else:  # cta
            beat_actions.append(
                {
                    "beat_id": bid,
                    "camera": "isometric_front",
                    "atmosphere": "clear",
                    "animations": [
                        {"target": "host_chibi", "action": "highlight_pulse", "color": "highlight", "duration_sec": 0.8},
                    ],
                    "overlays": [],
                }
            )

    return {"base_world": base_world, "beat_actions": beat_actions}


def _normalize_timeline(video_id, pack, script, raw):
    fallback = _mock_timeline(script)
    base_world = raw.get("base_world") if isinstance(raw, dict) else None
    if not isinstance(base_world, dict) or not isinstance(base_world.get("objects"), list) or not base_world["objects"]:
        base_world = fallback["base_world"]

    ground_size = base_world.get("ground_size")
    if not (isinstance(ground_size, list) and len(ground_size) == 2):
        ground_size = [15, 20]
    cam_default = base_world.get("camera_preset")
    if cam_default not in CAMERA_PRESETS:
        cam_default = "isometric_front"

    clean_objects = []
    valid_ids = set()
    for idx, obj in enumerate(base_world["objects"], start=1):
        if not isinstance(obj, dict):
            continue
        oid = str(obj.get("id") or f"obj_{idx}").strip()
        if not oid or oid in valid_ids:
            oid = f"obj_{idx}"
        valid_ids.add(oid)
        otype = str(obj.get("type") or "parametric_block").strip()
        if otype not in OBJECT_TYPES:
            otype = "parametric_block"
        pos = obj.get("pos") if isinstance(obj.get("pos"), list) and len(obj["pos"]) == 3 else [0.0, 0.0, 0.0]
        item = {
            "id": oid,
            "type": otype,
            "pos": [float(p) for p in pos],
            "visible": bool(obj.get("visible", True)),
        }
        if isinstance(obj.get("size"), list) and len(obj["size"]) == 3:
            item["size"] = [float(v) for v in obj["size"]]
        if isinstance(obj.get("scale"), list) and len(obj["scale"]) == 3:
            item["scale"] = [float(v) for v in obj["scale"]]
        if obj.get("color"):
            item["color"] = str(obj["color"])
        if obj.get("roof_color"):
            item["roof_color"] = str(obj["roof_color"])
        clean_objects.append(item)

    if not clean_objects:
        clean_objects = fallback["base_world"]["objects"]
        valid_ids = {o["id"] for o in clean_objects}

    clean_base = {
        "ground_size": [float(ground_size[0]), float(ground_size[1])],
        "ground_color": str(base_world.get("ground_color") or "#86EFAC"),
        "sky_color": str(base_world.get("sky_color") or "#E0F2FE"),
        "camera_preset": cam_default,
        "objects": clean_objects,
    }

    raw_actions = raw.get("beat_actions") if isinstance(raw, dict) and isinstance(raw.get("beat_actions"), list) else []
    by_bid = {
        int(a["beat_id"]): a
        for a in raw_actions
        if isinstance(a, dict) and str(a.get("beat_id", "")).isdigit()
    }
    first_obj_id = clean_objects[0]["id"]

    clean_actions = []
    for beat in script.get("beats") or []:
        bid = int(beat["beat_id"])
        act = by_bid.get(bid) or {}
        cam = str(act.get("camera") or cam_default)
        if cam not in CAMERA_PRESETS:
            cam = cam_default
        atmosphere = str(act.get("atmosphere") or "clear")
        if atmosphere not in ("clear", "sun_heat", "rain", "wind"):
            atmosphere = "clear"

        anims = []
        for anim in act.get("animations") or []:
            if not isinstance(anim, dict):
                continue
            target = str(anim.get("target") or "").strip()
            if target not in valid_ids:
                target = first_obj_id
            action = str(anim.get("action") or "drop_in").strip()
            if action not in ANIMATION_ACTIONS:
                action = "highlight_pulse"
            entry = {
                "target": target,
                "action": action,
                "duration_sec": max(0.2, min(2.5, float(anim.get("duration_sec") or 0.65))),
            }
            if isinstance(anim.get("to"), list) and len(anim["to"]) == 3:
                entry["to"] = [float(v) for v in anim["to"]]
            if isinstance(anim.get("scale"), list) and len(anim["scale"]) == 3:
                entry["scale"] = [float(v) for v in anim["scale"]]
            if isinstance(anim.get("rotation"), list) and len(anim["rotation"]) == 3:
                entry["rotation"] = [float(v) for v in anim["rotation"]]
            if anim.get("color"):
                entry["color"] = str(anim["color"])
            anims.append(entry)

        overlays = []
        for ov in act.get("overlays") or []:
            if not isinstance(ov, dict):
                continue
            otype = str(ov.get("type") or "cross_mark").strip()
            if otype not in OVERLAY_TYPES:
                continue
            wpos = ov.get("world_pos") if isinstance(ov.get("world_pos"), list) and len(ov["world_pos"]) == 3 else [0.0, 1.5, 0.0]
            ov_entry = {
                "type": otype,
                "world_pos": [float(v) for v in wpos],
                "color": str(ov.get("color") or ("danger" if otype in ("cross_mark", "heat_glow") else "solution")),
            }
            if ov.get("label"):
                ov_entry["label"] = str(ov["label"])[:32]
            overlays.append(ov_entry)

        clean_actions.append(
            {
                "beat_id": bid,
                "camera": cam,
                "atmosphere": atmosphere,
                "animations": anims,
                "overlays": overlays,
            }
        )

    return {
        "schema": "isometric_timeline_v1",
        "video_id": video_id,
        "aspect": "9:16",
        "fps": int(pack.get("fps", 30)),
        "visual_style": pack.get("visual_style", {}).get("style_block", "3D low-poly isometric diorama, bright daylight, soft shadows"),
        "base_world": clean_base,
        "beat_actions": clean_actions,
    }


def build_scene_timeline(video_id, pack, script):
    """Susun scene_timeline.json dengan satu base_world konsisten + beat_actions per beat."""
    beats = script.get("beats") or []
    beats_summary = "\n".join(
        f"- beat_id={b['beat_id']} ({b['type']}): {b['text']} [callout={b.get('callout')}]"
        for b in beats
    )
    user = (
        f"Judul: {script.get('title', '')}\n"
        f"Gaya visual terkunci: {pack.get('visual_style', {}).get('style_block', '')}\n\n"
        f"Daftar beats:\n{beats_summary}\n\n"
        "Hasilkan JSON `scene_timeline` dengan tepat SATU `base_world` (ground_size, camera_preset, objects) "
        "dan `beat_actions` yang jumlah serta beat_id-nya persis sama dengan daftar beats di atas.\n"
        "Setiap `target` di dalam `animations` WAJIB merujuk `id` yang didefinisikan di `base_world.objects`."
    )
    raw = llm.ask_json(SYSTEM, user, mock=lambda: _mock_timeline(script), max_tokens=3500)
    return _normalize_timeline(video_id, pack, script, raw)
