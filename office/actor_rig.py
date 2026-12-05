"""Rig aktor Storybook 2.5D HD (bervariasi, konsisten, siap animasi).

Menurunkan DNA visual tokoh secara deterministik dari story_bible dan
character_states: bentuk wajah, postur, warna kulit, hidung, gaya rambut/hijab,
penutup kepala, kumis/jenggot, kacamata, dan lapisan pakaian (rompi/celemek/
seragam/kemeja), serta spesies non-manusia seperti ikan.
"""

import argparse
import hashlib
import html
import math
import re

from PIL import Image, ImageDraw, ImageFilter

from . import db
from .config import OUTPUT_DIR

OUTLINE = (44, 34, 30, 255)


def _clamp(value, low=0, high=255):
    return max(low, min(high, int(round(value))))


def _tint(rgb, factor):
    return tuple(_clamp(channel * factor) for channel in rgb[:3])


def _mix(a, b, t):
    return tuple(_clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _hash_pick(key, salt, options):
    digest = hashlib.sha256(f"{key}:{salt}".encode("utf-8")).digest()
    return options[digest[0] % len(options)]


def _contains_any(text, keywords):
    low = text.lower()
    return any(word in low for word in keywords)


SKIN_PALETTE = [
    (238, 198, 166),  # kuning langsat hangat
    (226, 178, 140),  # sawo matang terang
    (210, 158, 118),  # sawo matang
    (244, 210, 182),  # terang hangat
    (194, 140, 102),  # cokelat hangat
    (222, 182, 148),  # zaitun hangat
]


def infer_actor_spec(character_id, name, base_desc="", state_desc="", state_id=""):
    """Turunkan DNA visual deterministik dari deskripsi bible + state."""
    base_text = f"{name} {base_desc}".lower()
    state_text = f"{state_id} {state_desc}".lower()
    full_text = f"{base_text} {state_text}"

    # --- Spesies non-manusia (cerita ikan tidak dipaksa jadi manusia) ---
    if _contains_any(
        base_text, ("ikan", "fish", "hiu", "paus", "lumba", "koi", "nemo")
    ):
        body_color = _hash_pick(
            character_id,
            "fish_color",
            [
                (70, 162, 224),
                (242, 136, 70),
                (236, 186, 66),
                (78, 184, 156),
                (222, 104, 124),
            ],
        )
        if _contains_any(full_text, ("biru", "blue")):
            body_color = (70, 162, 224)
        elif _contains_any(full_text, ("oranye", "jingga", "orange")):
            body_color = (242, 134, 68)
        elif _contains_any(full_text, ("emas", "kuning", "gold", "yellow")):
            body_color = (238, 188, 66)
        elif _contains_any(full_text, ("merah", "red")):
            body_color = (224, 92, 84)
        return {
            "species": "fish",
            "character_id": character_id,
            "state_id": state_id,
            "name": name,
            "body_color": body_color,
            "belly_color": _mix(body_color, (255, 248, 232), 0.65),
            "fin_color": _tint(body_color, 0.80),
        }

    # --- Usia ---
    if _contains_any(state_text, ("lanjut usia", "tua", "nenek", "kakek", "elder")):
        age = "elder"
    elif _contains_any(
        state_text,
        (
            "dewasa",
            "pemuda",
            "paruh baya",
            "guru",
            "ibu",
            "ayah",
            "pak ",
            "bu ",
            "pedagang",
            "montir",
        ),
    ):
        age = "adult"
    elif _contains_any(
        state_text,
        ("anak", "sepuluh tahun", "kecil", "sd", "murid", "child", "boy", "girl"),
    ):
        age = "child"
    elif _contains_any(base_text, ("lanjut usia", "tua", "nenek", "kakek")):
        age = "elder"
    elif _contains_any(base_text, ("anak", "sepuluh tahun", "kecil", "murid")):
        age = "child"
    else:
        age = "adult"

    # --- Gender ---
    is_female = _contains_any(
        full_text,
        (
            "perempuan",
            "wanita",
            "ibu",
            "bu ",
            "mama",
            "nenek",
            "gadis",
            "putri",
            "hijab",
            "kerudung",
            "jilbab",
            "woman",
            "mother",
            "girl",
        ),
    )

    # --- DNA bentuk wajah, postur, hidung, mata (stabil per character_id) ---
    if age == "child":
        face_shape = _hash_pick(character_id, "face_c", ["round", "chubby", "oval"])
        body_build = (
            "slim"
            if _contains_any(full_text, ("kurus", "kecil"))
            else _hash_pick(character_id, "build_c", ["slim", "regular"])
        )
        nose_style = _hash_pick(character_id, "nose_c", ["button", "small"])
        eye_style = "wide"
    else:
        if is_female:
            face_shape = _hash_pick(character_id, "face_f", ["oval", "round", "chubby"])
            eye_style = "gentle"
            nose_style = _hash_pick(character_id, "nose_f", ["small", "button"])
        else:
            face_shape = _hash_pick(
                character_id, "face_m", ["square", "oval", "round", "chubby"]
            )
            eye_style = "classic"
            nose_style = _hash_pick(character_id, "nose_m", ["button", "long", "small"])

        if _contains_any(full_text, ("gemuk", "gempal", "berisi", "besar")):
            body_build = "sturdy"
        elif _contains_any(full_text, ("kurus", "ramping")):
            body_build = "slim"
        else:
            body_build = _hash_pick(
                character_id, "build_a", ["regular", "slim", "sturdy"]
            )

    # --- Warna & gaya rambut / hijab ---
    if (
        _contains_any(
            full_text,
            (
                "beruban",
                "uban",
                "rambut putih",
                "rambut abu",
                "gray hair",
                "grey hair",
                "silver hair",
            ),
        )
        or age == "elder"
    ):
        hair_color = (182, 184, 192)
    elif _contains_any(full_text, ("pirang", "blonde")):
        hair_color = (210, 170, 92)
    elif _contains_any(full_text, ("rambut cokelat", "rambut coklat", "brown hair")):
        hair_color = (112, 76, 52)
    else:
        hair_color = _hash_pick(
            character_id, "hair_col", [(44, 37, 36), (56, 44, 38), (36, 33, 35)]
        )

    hijab_color = None
    if _contains_any(full_text, ("hijab", "kerudung", "jilbab")):
        hair_style = "hijab"
        hijab_color = _hash_pick(
            character_id,
            "hijab",
            [
                (186, 118, 108),
                (110, 152, 146),
                (176, 144, 102),
                (138, 126, 168),
                (198, 156, 134),
            ],
        )
    elif is_female:
        if _contains_any(full_text, ("terikat", "diikat", "konde", "bun")):
            hair_style = "bun"
        elif _contains_any(full_text, ("bob", "pendek")):
            hair_style = "bob"
        elif _contains_any(full_text, ("ikal", "keriting")):
            hair_style = "curly"
        else:
            hair_style = _hash_pick(character_id, "hair_f", ["bun", "bob", "ponytail"])
    else:
        if _contains_any(full_text, ("keriting", "ikal", "curly")):
            hair_style = "curly"
        elif _contains_any(full_text, ("botak", "plontos")):
            hair_style = "balding"
        elif (
            _contains_any(state_text, ("tersisir rapi", "formal", "guru"))
            and age != "child"
        ):
            hair_style = "side_part"
        elif _contains_any(full_text, ("berantakan", "messy")):
            hair_style = "messy"
        else:
            hair_style = _hash_pick(
                character_id, "hair_m", ["neat", "side_part", "messy", "curly"]
            )

    # --- Penutup kepala (peci, topi, ikat kepala) ---
    headwear = None
    if _contains_any(full_text, ("peci", "kopiah", "songkok")):
        headwear = "peci"
    elif _contains_any(full_text, ("topi", "montir", "cap")):
        headwear = "cap"
    elif _contains_any(full_text, ("ikat kepala", "bandana")):
        headwear = "headband"

    # --- Kumis / jenggot ---
    facial_hair = None
    if not is_female and age != "child":
        if _contains_any(full_text, ("berjenggot", "jenggot", "kakek")):
            facial_hair = "goatee"
        elif _contains_any(full_text, ("kumis tebal", "pak rt", "satpam", "mandor")):
            facial_hair = "mustache_thick"
        elif _contains_any(full_text, ("berkumis", "kumis")):
            facial_hair = "mustache_thin"

    # --- Kacamata ---
    glasses_style = None
    if _contains_any(full_text, ("kacamata", "berkacamata", "glasses")):
        glasses_style = "square" if face_shape == "square" else "round"

    # --- Warna kulit hangat ---
    skin = _hash_pick(character_id, "skin", SKIN_PALETTE)

    # --- Pakaian & lapisan (state selalu menang atas deskripsi dasar) ---
    outfit_layer = None
    accent_color = _hash_pick(
        character_id,
        "accent",
        [
            (188, 92, 68),
            (74, 134, 128),
            (196, 148, 72),
            (104, 118, 152),
            (144, 104, 88),
        ],
    )

    if _contains_any(state_text, ("seragam", "uniform", "sekolah dasar")):
        outfit_style = "uniform"
        shirt_color = (246, 245, 240)
        pants_color = (
            (168, 56, 54)
            if _contains_any(state_text, ("merah", "sd", "sekolah dasar"))
            else (86, 94, 108)
        )
        shorts = True
        shoe_color = (48, 48, 54)
        socks = True
    elif _contains_any(state_text, ("kemeja putih", "formal", "guru")):
        outfit_style = "formal"
        shirt_color = (246, 247, 249)
        pants_color = (64, 70, 82)
        shorts = False
        shoe_color = (56, 44, 38)
        socks = False
    elif (
        _contains_any(state_text, ("kemeja", "jas", "usaha", "toko")) and not is_female
    ):
        outfit_style = "formal"
        shirt_color = (214, 228, 238)
        pants_color = (72, 78, 92)
        shorts = False
        shoe_color = (74, 54, 42)
        socks = False
        if _contains_any(full_text, ("rompi", "toko", "usaha", "vest")):
            outfit_layer = "vest"
    elif _contains_any(full_text, ("hoodie", "sweater", "jaket", "kaos", "engineer", "developer", "programmer", "mahasiswa")):
        outfit_style = "home"
        if _contains_any(full_text, ("biru", "blue", "cyan", "navy")):
            shirt_color = (52, 124, 232)
            pants_color = (48, 56, 74)
        elif _contains_any(full_text, ("hijau", "green", "teal", "toska")):
            shirt_color = (34, 156, 126)
            pants_color = (46, 56, 68)
        elif _contains_any(full_text, ("ungu", "violet", "purple")):
            shirt_color = (128, 92, 224)
            pants_color = (52, 54, 72)
        elif _contains_any(full_text, ("merah", "red", "marun", "oranye", "orange")):
            shirt_color = (218, 88, 72)
            pants_color = (54, 58, 72)
        elif _contains_any(full_text, ("kuning", "yellow", "emas", "amber")):
            shirt_color = (232, 174, 48)
            pants_color = (54, 60, 74)
        elif _contains_any(full_text, ("abu", "hitam", "gelap", "dark", "slate")):
            shirt_color = (82, 102, 146) if is_female else (68, 78, 98)
            pants_color = (42, 48, 62)
        else:
            shirt_color = (122, 94, 214) if is_female else (56, 130, 236)
            pants_color = (52, 58, 74)
        shorts = False
        shoe_color = (44, 48, 60)
        socks = False
    else:
        outfit_style = "home"
        if is_female:
            shirt_color = _hash_pick(
                f"{character_id}:{state_id}",
                "shirt_f",
                [(224, 178, 156), (196, 212, 202), (218, 194, 154), (194, 186, 212)],
            )
            pants_color = (118, 96, 88)
        else:
            shirt_color = _hash_pick(
                f"{character_id}:{state_id}",
                "shirt_m",
                [(238, 224, 198), (196, 214, 206), (226, 198, 172), (192, 206, 224)],
            )
            pants_color = (102, 104, 112)
        shorts = False
        shoe_color = (122, 92, 72)
        socks = False

    if _contains_any(full_text, ("celemek", "warung", "pedagang", "koki", "penjual")):
        outfit_layer = "apron"
    elif _contains_any(full_text, ("rompi", "vest", "montir")):
        outfit_layer = "vest"
    elif _contains_any(full_text, ("syal", "scarf")):
        outfit_layer = "scarf"
    elif (
        outfit_style == "home"
        and not is_female
        and _contains_any(full_text, ("garis", "belang"))
    ):
        outfit_layer = "stripe"

    return {
        "species": "humanoid",
        "character_id": character_id,
        "state_id": state_id,
        "name": name,
        "age": age,
        "is_female": is_female,
        "face_shape": face_shape,
        "body_build": body_build,
        "skin": skin,
        "nose_style": nose_style,
        "eye_style": eye_style,
        "hair_color": hair_color,
        "hair_style": hair_style,
        "hijab_color": hijab_color,
        "headwear": headwear,
        "facial_hair": facial_hair,
        "glasses_style": glasses_style,
        "outfit_style": outfit_style,
        "outfit_layer": outfit_layer,
        "accent_color": accent_color,
        "shirt_color": shirt_color,
        "pants_color": pants_color,
        "shorts": shorts,
        "shoe_color": shoe_color,
        "socks": socks,
    }


def _shaded_shape(size, draw_mask_fn, base_rgb, outline_width=6, shadow_strength=0.22):
    """Buat bentuk 2.5D matte dengan soft ambient shadow + outline halus."""
    w, h = size
    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    draw_mask_fn(mdraw, 255)

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fill = Image.new("RGBA", (w, h), (*base_rgb, 255))
    layer.paste(fill, (0, 0), mask)

    bbox = mask.getbbox()
    if bbox is not None:
        x0, y0, x1, y1 = bbox
        sw = max(1, x1 - x0)
        sh = max(1, y1 - y0)
        offset_x = max(4, int(sw * 0.14))
        offset_y = max(4, int(sh * 0.14))
        shifted = Image.new("L", (w, h), 0)
        shifted.paste(mask, (-offset_x, -offset_y))
        crescent = Image.composite(Image.new("L", (w, h), 0), mask, shifted)
        blur_r = max(4, int(min(sw, sh) * 0.08))
        crescent = crescent.filter(ImageFilter.GaussianBlur(blur_r))
        crescent = Image.composite(crescent, Image.new("L", (w, h), 0), mask)
        shadow_rgb = _tint(base_rgb, 1.0 - shadow_strength)
        shadow_img = Image.new("RGBA", (w, h), (*shadow_rgb, 165))
        shadow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        shadow_layer.paste(shadow_img, (0, 0), crescent)
        layer = Image.alpha_composite(layer, shadow_layer)

        light_shift = Image.new("L", (w, h), 0)
        light_shift.paste(mask, (int(sw * 0.16), int(sh * 0.16)))
        rim = Image.composite(Image.new("L", (w, h), 0), mask, light_shift)
        rim = rim.filter(ImageFilter.GaussianBlur(max(4, blur_r)))
        rim = Image.composite(rim, Image.new("L", (w, h), 0), mask)
        light_rgb = _mix(base_rgb, (255, 250, 240), 0.32)
        light_img = Image.new("RGBA", (w, h), (*light_rgb, 50))
        light_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        light_layer.paste(light_img, (0, 0), rim)
        layer = Image.alpha_composite(layer, light_layer)

    if outline_width > 0:
        dilated = mask.filter(ImageFilter.GaussianBlur(outline_width * 0.65)).point(
            lambda p: 255 if p > 12 else 0
        )
        border_mask = Image.composite(Image.new("L", (w, h), 0), dilated, mask)
        outline_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        outline_layer.paste(Image.new("RGBA", (w, h), OUTLINE), (0, 0), border_mask)
        layer = Image.alpha_composite(outline_layer, layer)

    return layer


def _draw_thick_limb(draw, pts, width, fill_rgb, outline_px=5):
    outer = width + outline_px * 2
    for i in range(len(pts) - 1):
        draw.line([pts[i], pts[i + 1]], fill=OUTLINE, width=outer)
    for x, y in pts:
        r = outer / 2
        draw.ellipse((x - r, y - r, x + r, y + r), fill=OUTLINE)
    for i in range(len(pts) - 1):
        draw.line([pts[i], pts[i + 1]], fill=(*fill_rgb, 255), width=width)
    for x, y in pts:
        r = width / 2
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(*fill_rgb, 255))


def _render_fish(spec, canvas_size, expression="happy", mouth="smile", phase=0.0):
    w, h = canvas_size
    cx, cy = w * 0.50, h * 0.54
    rx, ry = w * 0.28, h * 0.19
    wag = math.sin(phase * math.tau) * (h * 0.03)

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    tail = _shaded_shape(
        (w, h),
        lambda d, c: d.polygon(
            [
                (cx + rx * 0.78, cy),
                (cx + rx * 1.48, cy - ry * 0.78 + wag),
                (cx + rx * 1.32, cy + wag * 0.5),
                (cx + rx * 1.48, cy + ry * 0.78 + wag),
            ],
            fill=c,
        ),
        spec["fin_color"],
        outline_width=5,
    )
    img = Image.alpha_composite(img, tail)

    dorsal = _shaded_shape(
        (w, h),
        lambda d, c: d.polygon(
            [
                (cx - rx * 0.25, cy - ry * 0.85),
                (cx + rx * 0.15, cy - ry * 1.38),
                (cx + rx * 0.45, cy - ry * 0.75),
            ],
            fill=c,
        ),
        spec["fin_color"],
        outline_width=5,
    )
    img = Image.alpha_composite(img, dorsal)

    body = _shaded_shape(
        (w, h),
        lambda d, c: d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=c),
        spec["body_color"],
        outline_width=6,
    )
    img = Image.alpha_composite(img, body)

    draw = ImageDraw.Draw(img)
    ex, ey = cx - rx * 0.42, cy - ry * 0.18
    er = rx * 0.20
    draw.ellipse(
        (ex - er, ey - er, ex + er, ey + er),
        fill=(255, 255, 255, 255),
        outline=OUTLINE,
        width=5,
    )
    pr = er * 0.52
    draw.ellipse((ex - pr * 1.15, ey - pr, ex + pr * 0.85, ey + pr), fill=OUTLINE)
    draw.ellipse(
        (ex - pr * 0.9, ey - pr * 0.8, ex - pr * 0.35, ey - pr * 0.25),
        fill=(255, 255, 255, 240),
    )

    mx, my = cx - rx * 0.78, cy + ry * 0.25
    if mouth in ("open_small", "open_wide"):
        mr = rx * (0.09 if mouth == "open_small" else 0.13)
        draw.ellipse(
            (mx - mr, my - mr, mx + mr, my + mr),
            fill=(180, 68, 72, 255),
            outline=OUTLINE,
            width=4,
        )
    else:
        draw.arc((mx - 18, my - 18, mx + 34, my + 20), 10, 155, fill=OUTLINE, width=5)

    fin = _shaded_shape(
        (w, h),
        lambda d, c: d.ellipse(
            (
                cx - rx * 0.05,
                cy + ry * 0.05 + wag * 0.3,
                cx + rx * 0.42,
                cy + ry * 0.58 + wag * 0.3,
            ),
            fill=c,
        ),
        spec["belly_color"],
        outline_width=4,
    )
    img = Image.alpha_composite(img, fin)
    return img, {"hand": (int(cx - rx), int(cy))}


def _render_humanoid(
    spec,
    canvas_size,
    pose="idle",
    expression="happy",
    mouth="smile",
    blink=False,
    facing="right",
    phase=0.0,
    ground_shadow=True,
    gaze="front",
    head_nod=0.0,
    sparkle=False,
    seated=False,
):
    w, h = canvas_size
    cx = w * 0.50

    age = spec["age"]
    build_scale = {"slim": 0.90, "regular": 1.00, "sturdy": 1.16}[spec["body_build"]]
    if age == "child":
        head_r = w * 0.242
        head_cy = h * 0.305 + head_nod * (h * 0.018)
        torso_w = w * 0.245 * build_scale
        torso_h = h * 0.242
        leg_len = h * 0.220
    else:
        head_r = w * 0.212
        head_cy = h * 0.252 + head_nod * (h * 0.018)
        torso_w = w * 0.275 * build_scale
        torso_h = h * 0.275
        leg_len = h * 0.268

    neck_y = head_cy + head_r * 0.94
    torso_top = neck_y + h * 0.015 - head_nod * (h * 0.010)
    torso_bot = torso_top + torso_h
    hip_y = torso_bot - h * 0.015
    foot_y = hip_y + leg_len

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    # --- 0. Bayangan jatuh lembut di lantai (disembunyikan bila duduk di balik meja) ---
    if ground_shadow and not seated:
        sh_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(sh_layer)
        srx = torso_w * 0.72
        sry = h * 0.022
        sy = foot_y + h * 0.020
        sdraw.ellipse((cx - srx, sy - sry, cx + srx, sy + sry), fill=(58, 44, 36, 48))
        sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(8))
        img = Image.alpha_composite(img, sh_layer)

    # --- 1. Rambut belakang / hijab belakang ---
    if spec["hair_style"] == "bun":
        bun_r = head_r * 0.36
        bun_x = cx - head_r * 0.88
        bun_y = head_cy - head_r * 0.22
        bun = _shaded_shape(
            (w, h),
            lambda d, c: d.ellipse(
                (bun_x - bun_r, bun_y - bun_r, bun_x + bun_r, bun_y + bun_r), fill=c
            ),
            spec["hair_color"],
            outline_width=5,
        )
        img = Image.alpha_composite(img, bun)
    elif spec["hair_style"] == "ponytail":
        pt = _shaded_shape(
            (w, h),
            lambda d, c: d.ellipse(
                (
                    cx - head_r * 1.18,
                    head_cy - head_r * 0.35,
                    cx - head_r * 0.65,
                    head_cy + head_r * 0.75,
                ),
                fill=c,
            ),
            spec["hair_color"],
            outline_width=5,
        )
        img = Image.alpha_composite(img, pt)
    elif spec["hair_style"] == "bob":
        bob = _shaded_shape(
            (w, h),
            lambda d, c: d.rounded_rectangle(
                (
                    cx - head_r * 1.10,
                    head_cy - head_r * 0.85,
                    cx + head_r * 1.10,
                    head_cy + head_r * 0.92,
                ),
                radius=int(head_r * 0.55),
                fill=c,
            ),
            spec["hair_color"],
            outline_width=5,
        )
        img = Image.alpha_composite(img, bob)
    elif spec["hair_style"] == "hijab":
        h_col = spec["hijab_color"] or (166, 128, 120)
        hijab_back = _shaded_shape(
            (w, h),
            lambda d, c: d.rounded_rectangle(
                (
                    cx - head_r * 1.18,
                    head_cy - head_r * 1.12,
                    cx + head_r * 1.18,
                    torso_top + torso_h * 0.42,
                ),
                radius=int(head_r * 0.85),
                fill=c,
            ),
            h_col,
            outline_width=6,
        )
        img = Image.alpha_composite(img, hijab_back)

    # --- 2. Kaki & sepatu ---
    limb_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(limb_layer)
    leg_w = int(w * (0.044 if age == "child" else 0.048) * (0.94 + 0.08 * build_scale))
    hip_dx = torso_w * 0.25

    stride = (
        math.sin(phase * math.tau) * (w * 0.09) if pose in ("walk_a", "walk_b") else 0.0
    )
    if pose == "walk_a":
        stride = w * 0.075
    elif pose == "walk_b":
        stride = -w * 0.075

    left_hip = (cx - hip_dx, hip_y)
    right_hip = (cx + hip_dx, hip_y)
    left_knee = (cx - hip_dx - stride * 0.45, hip_y + leg_len * 0.50)
    right_knee = (cx + hip_dx + stride * 0.45, hip_y + leg_len * 0.50)
    left_foot = (cx - hip_dx - stride, foot_y)
    right_foot = (cx + hip_dx + stride, foot_y)

    if spec["shorts"]:
        for hip, knee, foot in (
            (left_hip, left_knee, left_foot),
            (right_hip, right_knee, right_foot),
        ):
            sock_top = (
                knee[0] + (foot[0] - knee[0]) * 0.42,
                knee[1] + (foot[1] - knee[1]) * 0.42,
            )
            _draw_thick_limb(
                ldraw, [hip, knee, sock_top], leg_w, spec["skin"], outline_px=5
            )
            _draw_thick_limb(
                ldraw,
                [sock_top, foot],
                leg_w,
                (246, 246, 246) if spec["socks"] else spec["skin"],
                outline_px=5,
            )
    else:
        for hip, knee, foot in (
            (left_hip, left_knee, left_foot),
            (right_hip, right_knee, right_foot),
        ):
            _draw_thick_limb(
                ldraw, [hip, knee, foot], leg_w + 4, spec["pants_color"], outline_px=5
            )

    shoe_rx = w * 0.068
    shoe_ry = h * 0.025
    for fx, fy in (left_foot, right_foot):
        ldraw.rounded_rectangle(
            (
                fx - shoe_rx * 0.72,
                fy - shoe_ry * 0.85,
                fx + shoe_rx * 1.15,
                fy + shoe_ry * 0.95,
            ),
            radius=int(shoe_ry * 0.85),
            fill=(*spec["shoe_color"], 255),
            outline=OUTLINE,
            width=5,
        )
    img = Image.alpha_composite(img, limb_layer)

    # --- 3. Lengan belakang (gerak kontinu mengikuti phase) ---
    arm_w = int(w * (0.036 if age == "child" else 0.039))
    sh_y = torso_top + torso_h * 0.22
    l_sh = (cx - torso_w * 0.46, sh_y)
    r_sh = (cx + torso_w * 0.46, sh_y)
    sway = math.sin(phase * math.tau)
    sway2 = math.cos(phase * math.tau)

    if pose == "wave":
        l_pts = [
            l_sh,
            (l_sh[0] - w * 0.08, sh_y + h * 0.09),
            (l_sh[0] - w * 0.05 + sway * w * 0.015, sh_y + h * 0.19),
        ]
        r_pts = [
            r_sh,
            (r_sh[0] + w * 0.12, sh_y - h * 0.03 + sway * h * 0.012),
            (
                r_sh[0] + w * 0.14 + sway * w * 0.045,
                sh_y - h * 0.14 + sway2 * h * 0.018,
            ),
        ]
    elif pose == "write":
        l_pts = [
            l_sh,
            (l_sh[0] - w * 0.04, sh_y + h * 0.10),
            (cx - w * 0.06, sh_y + h * 0.15),
        ]
        r_pts = [
            r_sh,
            (
                r_sh[0] + w * 0.05 + sway * w * 0.018,
                sh_y + h * 0.09 + sway2 * h * 0.010,
            ),
            (cx + w * 0.08 + sway * w * 0.040, sh_y + h * 0.14 + sway2 * h * 0.016),
        ]
    elif pose == "promise":
        l_pts = [
            l_sh,
            (l_sh[0] - w * 0.06, sh_y + h * 0.10),
            (l_sh[0] - w * 0.03, sh_y + h * 0.19),
        ]
        r_pts = [
            r_sh,
            (r_sh[0] + w * 0.09, sh_y + h * 0.06 + sway * h * 0.010),
            (cx + w * 0.04 + sway * w * 0.015, sh_y + h * 0.02 + sway * h * 0.014),
        ]
    elif pose == "talk":
        l_pts = [
            l_sh,
            (l_sh[0] - w * 0.08, sh_y + h * 0.08 + sway * h * 0.012),
            (
                l_sh[0] - w * 0.11 - sway2 * w * 0.025,
                sh_y + h * 0.03 + sway * h * 0.022,
            ),
        ]
        r_pts = [
            r_sh,
            (r_sh[0] + w * 0.09, sh_y + h * 0.08 - sway * h * 0.012),
            (
                r_sh[0] + w * 0.13 + sway * w * 0.030,
                sh_y + h * 0.01 - sway2 * h * 0.022,
            ),
        ]
    elif pose == "hold":
        l_pts = [
            l_sh,
            (l_sh[0] - w * 0.04, sh_y + h * 0.11),
            (cx + w * 0.02, sh_y + h * 0.13 + sway * h * 0.008),
        ]
        r_pts = [
            r_sh,
            (r_sh[0] + w * 0.09, sh_y + h * 0.08),
            (cx + w * 0.11, sh_y + h * 0.12 + sway * h * 0.008),
        ]
    elif pose == "sad":
        l_pts = [
            l_sh,
            (l_sh[0] - w * 0.03, sh_y + h * 0.11),
            (l_sh[0] - w * 0.01, sh_y + h * 0.22),
        ]
        r_pts = [
            r_sh,
            (r_sh[0] + w * 0.03, sh_y + h * 0.11),
            (r_sh[0] + w * 0.01, sh_y + h * 0.22),
        ]
    else:
        arm_swing = stride * 0.7 + sway * w * 0.012
        l_pts = [
            l_sh,
            (l_sh[0] - w * 0.06 + arm_swing * 0.5, sh_y + h * 0.095),
            (l_sh[0] - w * 0.04 + arm_swing, sh_y + h * 0.195),
        ]
        r_pts = [
            r_sh,
            (r_sh[0] + w * 0.06 - arm_swing * 0.5, sh_y + h * 0.095),
            (r_sh[0] + w * 0.04 - arm_swing, sh_y + h * 0.195),
        ]

    back_arm = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(back_arm)
    _draw_thick_limb(bdraw, l_pts, arm_w, spec["skin"], outline_px=5)
    img = Image.alpha_composite(img, back_arm)

    # --- 4. Celana pendek (bila shorts) ---
    if spec["shorts"]:
        shorts_top = torso_bot - h * 0.045
        shorts_bot = hip_y + leg_len * 0.44
        shorts_mid = hip_y + leg_len * 0.14

        def draw_shorts(d, c):
            d.rounded_rectangle(
                (cx - torso_w * 0.46, shorts_top, cx + torso_w * 0.46, shorts_mid),
                radius=int(w * 0.02),
                fill=c,
            )
            d.rounded_rectangle(
                (cx - torso_w * 0.46, shorts_top, cx - torso_w * 0.04, shorts_bot),
                radius=int(w * 0.025),
                fill=c,
            )
            d.rounded_rectangle(
                (cx + torso_w * 0.04, shorts_top, cx + torso_w * 0.46, shorts_bot),
                radius=int(w * 0.025),
                fill=c,
            )

        shorts_layer = _shaded_shape(
            (w, h), draw_shorts, spec["pants_color"], outline_width=5
        )
        img = Image.alpha_composite(img, shorts_layer)

    # --- 5. Torso & lapisan pakaian ---
    torso_layer = _shaded_shape(
        (w, h),
        lambda d, c: d.rounded_rectangle(
            (cx - torso_w * 0.50, torso_top, cx + torso_w * 0.50, torso_bot),
            radius=int(torso_w * 0.34),
            fill=c,
        ),
        spec["shirt_color"],
        outline_width=6,
    )
    tdraw = ImageDraw.Draw(torso_layer)

    if spec["outfit_layer"] == "stripe":
        for frac in (0.36, 0.58, 0.78):
            sy = torso_top + torso_h * frac
            tdraw.line(
                [(cx - torso_w * 0.44, sy), (cx + torso_w * 0.44, sy)],
                fill=(*spec["accent_color"], 210),
                width=12,
            )

    if spec["outfit_layer"] == "vest":
        vcol = (*spec["accent_color"], 255)
        tdraw.rounded_rectangle(
            (
                cx - torso_w * 0.48,
                torso_top + torso_h * 0.05,
                cx - torso_w * 0.06,
                torso_bot - h * 0.008,
            ),
            radius=16,
            fill=vcol,
            outline=OUTLINE,
            width=4,
        )
        tdraw.rounded_rectangle(
            (
                cx + torso_w * 0.06,
                torso_top + torso_h * 0.05,
                cx + torso_w * 0.48,
                torso_bot - h * 0.008,
            ),
            radius=16,
            fill=vcol,
            outline=OUTLINE,
            width=4,
        )

    if spec["outfit_layer"] == "apron":
        acol = (*spec["accent_color"], 255)
        tdraw.rounded_rectangle(
            (
                cx - torso_w * 0.34,
                torso_top + torso_h * 0.24,
                cx + torso_w * 0.34,
                torso_bot + h * 0.02,
            ),
            radius=16,
            fill=acol,
            outline=OUTLINE,
            width=4,
        )
        tdraw.line(
            [
                (cx - torso_w * 0.24, torso_top + h * 0.02),
                (cx - torso_w * 0.24, torso_top + torso_h * 0.28),
            ],
            fill=OUTLINE,
            width=5,
        )
        tdraw.line(
            [
                (cx + torso_w * 0.24, torso_top + h * 0.02),
                (cx + torso_w * 0.24, torso_top + torso_h * 0.28),
            ],
            fill=OUTLINE,
            width=5,
        )

    if spec["outfit_style"] in ("uniform", "formal"):
        collar_y = torso_top + h * 0.008
        collar_h = h * 0.042
        collar_w = torso_w * 0.24
        tdraw.polygon(
            [
                (cx, collar_y + collar_h * 0.72),
                (cx - collar_w, collar_y),
                (cx - collar_w * 0.3, collar_y + collar_h),
            ],
            fill=(252, 252, 252, 255),
            outline=OUTLINE,
            width=4,
        )
        tdraw.polygon(
            [
                (cx, collar_y + collar_h * 0.72),
                (cx + collar_w, collar_y),
                (cx + collar_w * 0.3, collar_y + collar_h),
            ],
            fill=(252, 252, 252, 255),
            outline=OUTLINE,
            width=4,
        )
        if spec["outfit_layer"] is None:
            tdraw.line(
                [(cx, collar_y + collar_h * 0.75), (cx, torso_bot - h * 0.02)],
                fill=(*(_tint(spec["shirt_color"], 0.75)), 220),
                width=3,
            )
        if spec["outfit_style"] == "uniform":
            px0 = cx + torso_w * 0.12
            py0 = torso_top + torso_h * 0.28
            pw = torso_w * 0.20
            ph = torso_h * 0.20
            tdraw.rounded_rectangle(
                (px0, py0, px0 + pw, py0 + ph),
                radius=6,
                fill=(242, 240, 236, 255),
                outline=OUTLINE,
                width=3,
            )
            tdraw.rectangle(
                (px0 + pw * 0.22, py0 + ph * 0.26, px0 + pw * 0.78, py0 + ph * 0.62),
                fill=(196, 62, 58, 255),
            )
    else:
        tdraw.arc(
            (
                cx - torso_w * 0.22,
                torso_top - h * 0.015,
                cx + torso_w * 0.22,
                torso_top + h * 0.045,
            ),
            10,
            170,
            fill=OUTLINE,
            width=5,
        )

    if spec["outfit_layer"] == "scarf":
        tdraw.rounded_rectangle(
            (
                cx - torso_w * 0.34,
                torso_top - h * 0.012,
                cx + torso_w * 0.34,
                torso_top + h * 0.045,
            ),
            radius=18,
            fill=(*spec["accent_color"], 255),
            outline=OUTLINE,
            width=5,
        )

    img = Image.alpha_composite(img, torso_layer)

    # --- 6. Lengan depan + potongan lengan baju ---
    front_arm = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(front_arm)
    _draw_thick_limb(fdraw, r_pts, arm_w, spec["skin"], outline_px=5)
    for sh, elbow in ((l_sh, l_pts[1]), (r_sh, r_pts[1])):
        sleeve_end = (
            sh[0] + (elbow[0] - sh[0]) * 0.55,
            sh[1] + (elbow[1] - sh[1]) * 0.55,
        )
        _draw_thick_limb(
            fdraw, [sh, sleeve_end], arm_w + 10, spec["shirt_color"], outline_px=5
        )
    img = Image.alpha_composite(img, front_arm)

    # --- 7. Leher ---
    neck_w = w * 0.052
    neck_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ndraw = ImageDraw.Draw(neck_layer)
    ndraw.rounded_rectangle(
        (
            cx - neck_w * 0.5,
            head_cy + head_r * 0.72,
            cx + neck_w * 0.5,
            torso_top + h * 0.025,
        ),
        radius=int(neck_w * 0.4),
        fill=(*_tint(spec["skin"], 0.92), 255),
        outline=OUTLINE,
        width=5,
    )
    img = Image.alpha_composite(img, neck_layer)

    # --- 8. Telinga (disembunyikan bila berhijab) + Kepala bervariasi ---
    if spec["hair_style"] != "hijab":
        ear_r = head_r * 0.18
        ear_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        edraw = ImageDraw.Draw(ear_layer)
        ear_x_off = head_r * (1.02 if spec["face_shape"] == "chubby" else 0.94)
        for sign in (-1, 1):
            ex = cx + sign * ear_x_off
            ey = head_cy + head_r * 0.08
            edraw.ellipse(
                (ex - ear_r, ey - ear_r, ex + ear_r, ey + ear_r),
                fill=(*spec["skin"], 255),
                outline=OUTLINE,
                width=5,
            )
        img = Image.alpha_composite(img, ear_layer)

    def draw_head_shape(d, c):
        shape = spec["face_shape"]
        if shape == "oval":
            d.ellipse(
                (
                    cx - head_r * 0.90,
                    head_cy - head_r * 1.03,
                    cx + head_r * 0.90,
                    head_cy + head_r * 1.01,
                ),
                fill=c,
            )
        elif shape == "square":
            d.rounded_rectangle(
                (
                    cx - head_r * 0.95,
                    head_cy - head_r * 0.98,
                    cx + head_r * 0.95,
                    head_cy + head_r * 0.98,
                ),
                radius=int(head_r * 0.55),
                fill=c,
            )
        elif shape == "chubby":
            d.ellipse(
                (
                    cx - head_r * 1.02,
                    head_cy - head_r * 0.94,
                    cx + head_r * 1.02,
                    head_cy + head_r * 0.96,
                ),
                fill=c,
            )
            d.ellipse(
                (
                    cx - head_r * 1.06,
                    head_cy - head_r * 0.10,
                    cx + head_r * 1.06,
                    head_cy + head_r * 0.98,
                ),
                fill=c,
            )
        else:
            d.ellipse(
                (
                    cx - head_r,
                    head_cy - head_r * 0.98,
                    cx + head_r,
                    head_cy + head_r * 0.98,
                ),
                fill=c,
            )

    head = _shaded_shape((w, h), draw_head_shape, spec["skin"], outline_width=6)
    img = Image.alpha_composite(img, head)

    # --- 9. Wajah (pipi, mata, hidung, alis, kumis/jenggot, kacamata, mulut) ---
    face = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(face)
    eye_dx = head_r * 0.33
    eye_y = head_cy + head_r * 0.01

    cheek_r = head_r * 0.15
    for sign in (-1, 1):
        chx = cx + sign * head_r * 0.50
        chy = eye_y + head_r * 0.25
        fdraw.ellipse(
            (chx - cheek_r, chy - cheek_r * 0.65, chx + cheek_r, chy + cheek_r * 0.65),
            fill=(235, 128, 118, 58),
        )

    eye_scale = 1.12 if spec["eye_style"] == "wide" else 0.96
    eye_r = head_r * 0.120 * eye_scale
    gaze_dx = {"left": -0.22, "right": 0.22}.get(gaze, 0.0) * eye_r
    gaze_dy = {"up": -0.22, "down": 0.28}.get(gaze, 0.0) * eye_r
    for sign in (-1, 1):
        ex = cx + sign * eye_dx
        if blink or expression == "sleep":
            fdraw.arc(
                (ex - eye_r, eye_y - eye_r * 0.5, ex + eye_r, eye_y + eye_r * 0.7),
                15,
                165,
                fill=OUTLINE,
                width=6,
            )
        elif expression == "happy":
            fdraw.arc(
                (ex - eye_r, eye_y - eye_r * 0.7, ex + eye_r, eye_y + eye_r * 0.8),
                195,
                345,
                fill=OUTLINE,
                width=7,
            )
        else:
            px, py = ex + gaze_dx, eye_y + gaze_dy
            fdraw.ellipse(
                (px - eye_r * 0.82, py - eye_r, px + eye_r * 0.82, py + eye_r),
                fill=OUTLINE,
            )
            cr = eye_r * (0.34 if sparkle else 0.28)
            fdraw.ellipse(
                (
                    px - eye_r * 0.36,
                    py - eye_r * 0.55,
                    px - eye_r * 0.36 + cr * 2,
                    py - eye_r * 0.55 + cr * 2,
                ),
                fill=(255, 255, 255, 245),
            )
            if sparkle:
                sr = eye_r * 0.16
                fdraw.ellipse(
                    (
                        px + eye_r * 0.14,
                        py + eye_r * 0.12,
                        px + eye_r * 0.14 + sr * 2,
                        py + eye_r * 0.12 + sr * 2,
                    ),
                    fill=(255, 245, 210, 230),
                )
            if spec["eye_style"] == "gentle":
                lx = ex + sign * eye_r * 0.78
                fdraw.line(
                    [
                        (lx, eye_y - eye_r * 0.35),
                        (lx + sign * 10, eye_y - eye_r * 0.72),
                    ],
                    fill=OUTLINE,
                    width=4,
                )
        brow_y = eye_y - eye_r * 1.72
        brow_w = 8 if spec["facial_hair"] == "mustache_thick" else 6
        if expression in ("sad", "tired"):
            fdraw.line(
                [(ex - eye_r, brow_y + sign * 8), (ex + eye_r, brow_y - sign * 8)],
                fill=OUTLINE,
                width=brow_w,
            )
        elif expression == "focused":
            fdraw.line(
                [(ex - eye_r, brow_y - sign * 6), (ex + eye_r, brow_y + sign * 6)],
                fill=OUTLINE,
                width=brow_w,
            )
        else:
            fdraw.arc(
                (ex - eye_r, brow_y - 10, ex + eye_r, brow_y + 18),
                200,
                340,
                fill=OUTLINE,
                width=brow_w,
            )

    ny = eye_y + head_r * 0.22
    nose_shade = (*_tint(spec["skin"], 0.80), 210)
    if spec["nose_style"] == "button":
        nr = head_r * 0.085
        fdraw.ellipse(
            (cx - nr, ny - nr * 0.75, cx + nr, ny + nr * 0.75), fill=nose_shade
        )
    elif spec["nose_style"] == "long":
        fdraw.arc((cx - 10, ny - 18, cx + 14, ny + 14), 300, 140, fill=OUTLINE, width=4)
    else:
        fdraw.arc((cx - 11, ny - 6, cx + 11, ny + 10), 15, 165, fill=OUTLINE, width=4)

    if spec["glasses_style"]:
        gr = head_r * 0.24
        for sign in (-1, 1):
            gx = cx + sign * eye_dx
            if spec["glasses_style"] == "square":
                fdraw.rounded_rectangle(
                    (gx - gr, eye_y - gr * 0.78, gx + gr, eye_y + gr * 0.78),
                    radius=12,
                    fill=None,
                    outline=OUTLINE,
                    width=5,
                )
            else:
                fdraw.ellipse(
                    (gx - gr, eye_y - gr * 0.88, gx + gr, eye_y + gr * 0.88),
                    fill=None,
                    outline=OUTLINE,
                    width=5,
                )
        fdraw.line(
            [(cx - eye_dx + gr, eye_y), (cx + eye_dx - gr, eye_y)],
            fill=OUTLINE,
            width=5,
        )

    my = head_cy + head_r * 0.48
    mw = head_r * 0.26
    if mouth == "open_wide":
        fdraw.chord(
            (cx - mw, my - mw * 0.52, cx + mw, my + mw * 0.75),
            0,
            180,
            fill=(148, 48, 56, 255),
            outline=OUTLINE,
            width=5,
        )
        fdraw.chord(
            (cx - mw * 0.62, my + mw * 0.05, cx + mw * 0.62, my + mw * 0.70),
            0,
            180,
            fill=(232, 114, 114, 255),
        )
    elif mouth == "open_small":
        fdraw.ellipse(
            (cx - mw * 0.42, my - mw * 0.26, cx + mw * 0.42, my + mw * 0.34),
            fill=(148, 48, 56, 255),
            outline=OUTLINE,
            width=5,
        )
    elif mouth == "sad" or expression == "sad":
        fdraw.arc(
            (cx - mw * 0.75, my, cx + mw * 0.75, my + mw * 0.65),
            200,
            340,
            fill=OUTLINE,
            width=6,
        )
    elif mouth == "neutral" or expression == "focused":
        fdraw.line(
            [(cx - mw * 0.55, my + 6), (cx + mw * 0.55, my + 6)], fill=OUTLINE, width=6
        )
    else:
        fdraw.arc(
            (cx - mw * 0.82, my - mw * 0.42, cx + mw * 0.82, my + mw * 0.52),
            15,
            165,
            fill=OUTLINE,
            width=6,
        )

    fh = spec["facial_hair"]
    fh_col = (*spec["hair_color"], 255)
    if fh == "mustache_thick":
        fdraw.rounded_rectangle(
            (
                cx - head_r * 0.34,
                my - head_r * 0.14,
                cx + head_r * 0.34,
                my + head_r * 0.04,
            ),
            radius=14,
            fill=fh_col,
            outline=OUTLINE,
            width=4,
        )
    elif fh == "mustache_thin":
        fdraw.arc(
            (
                cx - head_r * 0.28,
                my - head_r * 0.16,
                cx + head_r * 0.28,
                my + head_r * 0.06,
            ),
            195,
            345,
            fill=fh_col,
            width=9,
        )
    elif fh == "goatee":
        fdraw.arc(
            (
                cx - head_r * 0.26,
                my - head_r * 0.15,
                cx + head_r * 0.26,
                my + head_r * 0.05,
            ),
            195,
            345,
            fill=fh_col,
            width=8,
        )
        fdraw.chord(
            (
                cx - head_r * 0.28,
                my + head_r * 0.14,
                cx + head_r * 0.28,
                head_cy + head_r * 1.02,
            ),
            0,
            180,
            fill=fh_col,
            outline=OUTLINE,
            width=4,
        )

    img = Image.alpha_composite(img, face)

    # --- 10. Rambut depan / Hijab depan ---
    if spec["hair_style"] == "hijab":
        h_col = spec["hijab_color"] or (166, 128, 120)

        def draw_hijab_top(d, c):
            d.chord(
                (
                    cx - head_r * 1.12,
                    head_cy - head_r * 1.14,
                    cx + head_r * 1.12,
                    head_cy + head_r * 0.05,
                ),
                185,
                355,
                fill=c,
            )

        hijab_top = _shaded_shape(
            (w, h), draw_hijab_top, h_col, outline_width=6, shadow_strength=0.16
        )
        img = Image.alpha_composite(img, hijab_top)
    else:

        def draw_hair(d, c):
            top_y = head_cy - head_r * 1.14
            hs = spec["hair_style"]
            if hs == "messy":
                d.chord(
                    (
                        cx - head_r * 1.04,
                        top_y,
                        cx + head_r * 1.04,
                        head_cy + head_r * 0.15,
                    ),
                    185,
                    355,
                    fill=c,
                )
                d.polygon(
                    [
                        (cx - head_r * 0.55, head_cy - head_r * 0.78),
                        (cx - head_r * 0.18, head_cy - head_r * 1.24),
                        (cx + head_r * 0.22, head_cy - head_r * 0.85),
                    ],
                    fill=c,
                )
                d.polygon(
                    [
                        (cx + head_r * 0.05, head_cy - head_r * 0.88),
                        (cx + head_r * 0.48, head_cy - head_r * 1.18),
                        (cx + head_r * 0.75, head_cy - head_r * 0.65),
                    ],
                    fill=c,
                )
                d.ellipse(
                    (
                        cx - head_r * 0.92,
                        head_cy - head_r * 0.78,
                        cx + head_r * 0.20,
                        head_cy - head_r * 0.25,
                    ),
                    fill=c,
                )
            elif hs == "curly":
                for ox, oy, rr in (
                    (-0.78, -0.58, 0.34),
                    (-0.42, -0.84, 0.38),
                    (0.0, -0.92, 0.40),
                    (0.42, -0.84, 0.38),
                    (0.78, -0.58, 0.34),
                ):
                    d.ellipse(
                        (
                            cx + head_r * (ox - rr),
                            head_cy + head_r * (oy - rr),
                            cx + head_r * (ox + rr),
                            head_cy + head_r * (oy + rr),
                        ),
                        fill=c,
                    )
            elif hs == "balding":
                d.ellipse(
                    (
                        cx - head_r * 1.04,
                        head_cy - head_r * 0.52,
                        cx - head_r * 0.58,
                        head_cy - head_r * 0.05,
                    ),
                    fill=c,
                )
                d.ellipse(
                    (
                        cx + head_r * 0.58,
                        head_cy - head_r * 0.52,
                        cx + head_r * 1.04,
                        head_cy - head_r * 0.05,
                    ),
                    fill=c,
                )
            elif hs == "side_part":
                d.chord(
                    (
                        cx - head_r * 1.03,
                        top_y + head_r * 0.04,
                        cx + head_r * 1.03,
                        head_cy + head_r * 0.12,
                    ),
                    185,
                    355,
                    fill=c,
                )
                d.ellipse(
                    (
                        cx - head_r * 0.94,
                        head_cy - head_r * 0.92,
                        cx + head_r * 0.38,
                        head_cy - head_r * 0.32,
                    ),
                    fill=c,
                )
                d.ellipse(
                    (
                        cx + head_r * 0.25,
                        head_cy - head_r * 0.88,
                        cx + head_r * 0.96,
                        head_cy - head_r * 0.42,
                    ),
                    fill=c,
                )
            elif hs in ("bun", "ponytail", "bob"):
                d.chord(
                    (
                        cx - head_r * 1.03,
                        top_y + head_r * 0.06,
                        cx + head_r * 1.03,
                        head_cy + head_r * 0.12,
                    ),
                    185,
                    355,
                    fill=c,
                )
                d.ellipse(
                    (
                        cx - head_r * 0.98,
                        head_cy - head_r * 0.88,
                        cx + head_r * 0.10,
                        head_cy - head_r * 0.26,
                    ),
                    fill=c,
                )
                d.ellipse(
                    (
                        cx - head_r * 0.05,
                        head_cy - head_r * 0.88,
                        cx + head_r * 0.98,
                        head_cy - head_r * 0.28,
                    ),
                    fill=c,
                )
            else:
                d.chord(
                    (
                        cx - head_r * 1.03,
                        top_y + head_r * 0.05,
                        cx + head_r * 1.03,
                        head_cy + head_r * 0.12,
                    ),
                    185,
                    355,
                    fill=c,
                )
                d.ellipse(
                    (
                        cx - head_r * 0.88,
                        head_cy - head_r * 0.92,
                        cx + head_r * 0.85,
                        head_cy - head_r * 0.34,
                    ),
                    fill=c,
                )

        hair = _shaded_shape(
            (w, h), draw_hair, spec["hair_color"], outline_width=6, shadow_strength=0.18
        )
        img = Image.alpha_composite(img, hair)

    # --- 11. Penutup kepala (peci / topi / ikat kepala) ---
    if spec["headwear"] == "peci":
        peci = _shaded_shape(
            (w, h),
            lambda d, c: d.rounded_rectangle(
                (
                    cx - head_r * 0.78,
                    head_cy - head_r * 1.38,
                    cx + head_r * 0.78,
                    head_cy - head_r * 0.68,
                ),
                radius=24,
                fill=c,
            ),
            (36, 36, 40),
            outline_width=6,
            shadow_strength=0.28,
        )
        img = Image.alpha_composite(img, peci)
    elif spec["headwear"] == "cap":
        cap = _shaded_shape(
            (w, h),
            lambda d, c: (
                d.chord(
                    (
                        cx - head_r * 0.96,
                        head_cy - head_r * 1.28,
                        cx + head_r * 0.96,
                        head_cy - head_r * 0.20,
                    ),
                    180,
                    360,
                    fill=c,
                ),
                d.rounded_rectangle(
                    (
                        cx - head_r * 0.30,
                        head_cy - head_r * 0.82,
                        cx + head_r * 1.32,
                        head_cy - head_r * 0.56,
                    ),
                    radius=16,
                    fill=c,
                ),
            ),
            spec["accent_color"],
            outline_width=6,
        )
        img = Image.alpha_composite(img, cap)
    elif spec["headwear"] == "headband":
        hb = _shaded_shape(
            (w, h),
            lambda d, c: d.rounded_rectangle(
                (
                    cx - head_r * 0.98,
                    head_cy - head_r * 0.74,
                    cx + head_r * 0.98,
                    head_cy - head_r * 0.48,
                ),
                radius=14,
                fill=c,
            ),
            spec["accent_color"],
            outline_width=5,
        )
        img = Image.alpha_composite(img, hb)

    hand_anchor = (int(r_pts[-1][0]), int(r_pts[-1][1]))
    if facing == "left":
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        hand_anchor = (w - hand_anchor[0], hand_anchor[1])
    return img, {"hand": hand_anchor}


def render_actor(
    spec,
    width=420,
    height=680,
    *,
    pose="idle",
    expression="happy",
    mouth="smile",
    blink=False,
    facing="right",
    phase=0.0,
    ground_shadow=True,
    gaze="front",
    head_nod=0.0,
    sparkle=False,
    seated=False,
    supersample=2,
):
    """Render aktor RGBA dengan 2x supersampling agar tepi halus & HD."""
    hi = (width * supersample, height * supersample)
    if spec.get("species") == "fish":
        canvas, anchors = _render_fish(spec, hi, expression=expression, mouth=mouth, phase=phase)
    else:
        canvas, anchors = _render_humanoid(
            spec,
            hi,
            pose=pose,
            expression=expression,
            mouth=mouth,
            blink=blink,
            facing=facing,
            phase=phase,
            ground_shadow=ground_shadow,
            gaze=gaze,
            head_nod=head_nod,
            sparkle=sparkle,
            seated=seated,
        )
    image = canvas.resize((width, height), Image.Resampling.LANCZOS)
    scaled = {
        key: (int(val[0] / supersample), int(val[1] / supersample))
        for key, val in anchors.items()
    }
    return image, scaled


def build_actor_preview(video_id, include_crowd_demo=False):
    """Render pratinjau HD untuk semua state tokoh cerita (+ opsional demo warga)."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError("ID pekerjaan tidak valid.")
    video = db.get_video(video_id)
    if not video:
        raise ValueError(f"Pekerjaan {video_id} tidak ditemukan.")
    bible = video.get("story_bible") or {}
    script = video.get("script") or {}
    characters = {c["id"]: c for c in bible.get("characters", [])}
    states = script.get("character_states", [])

    folder = OUTPUT_DIR / video_id / "actor-rig-preview"
    folder.mkdir(parents=True, exist_ok=True)

    if states:
        items = [
            (
                st["character_id"],
                characters.get(st["character_id"], {}).get("name", st["character_id"]),
                characters.get(st["character_id"], {}).get("description", ""),
                st["description"],
                st["id"],
            )
            for st in states
        ]
    else:
        items = [
            (c["id"], c["name"], c.get("description", ""), "", c["id"])
            for c in bible.get("characters", [])
        ]

    if not items:
        raise ValueError("Cerita belum memiliki daftar tokoh pada story bible.")

    demo_styles = [
        ("wave", "happy", "open_wide"),
        ("idle", "normal", "smile"),
        ("hold", "focused", "smile"),
        ("idle", "happy", "smile"),
        ("sad", "sad", "sad"),
        ("write", "focused", "neutral"),
    ]

    def render_cards(entries, prefix=""):
        out_cards = []
        for idx, (cid, name, base_desc, state_desc, state_id) in enumerate(entries):
            spec = infer_actor_spec(cid, name, base_desc, state_desc, state_id)
            pose, expr, mouth = demo_styles[idx % len(demo_styles)]
            img, _ = render_actor(
                spec, width=420, height=680, pose=pose, expression=expr, mouth=mouth
            )
            filename = f"{prefix}{cid}-{state_id}.png"
            img.save(folder / filename, format="PNG")
            traits = (
                spec["species"]
                if spec["species"] != "humanoid"
                else f"{spec['face_shape']}, {spec['hair_style']}"
                + (f", {spec['headwear']}" if spec["headwear"] else "")
                + (f", {spec['facial_hair']}" if spec["facial_hair"] else "")
                + (f", {spec['outfit_layer']}" if spec["outfit_layer"] else "")
            )
            out_cards.append(
                "<article>"
                f"<h2>{html.escape(name)}</h2>"
                f"<p><code>{html.escape(state_id)}</code><br>{html.escape(traits)}</p>"
                f'<img src="{html.escape(filename, quote=True)}" alt="{html.escape(name)}">'
                "</article>"
            )
        return "".join(out_cards)

    main_cards = render_cards(items)
    crowd_section = ""
    if include_crowd_demo:
        crowd = [
            (
                "pak_rt",
                "Pak RT",
                "Bapak paruh baya berkumis tebal memakai peci dan kemeja",
                "Bapak paruh baya memakai peci",
                "pak_rt",
            ),
            (
                "bu_siti",
                "Bu Siti Warung",
                "Ibu pedagang warung ramah memakai hijab dan celemek",
                "Ibu pedagang memakai hijab dan celemek",
                "bu_siti",
            ),
            (
                "kakek_darma",
                "Kakek Darma",
                "Kakek tua berjenggot, rambut beruban, memakai syal hangat",
                "Kakek tua berjenggot",
                "kakek_darma",
            ),
            (
                "bang_joko",
                "Bang Joko Montir",
                "Pemuda montir memakai topi dan rompi kerja",
                "Montir memakai topi dan rompi",
                "bang_joko",
            ),
            (
                "bima_teman",
                "Bima",
                "Anak kecil berambut keriting memakai kaus garis",
                "Anak kecil keriting kaus garis",
                "bima",
            ),
            (
                "kiko_ikan",
                "Kiko (Cerita Ikan)",
                "Seekor ikan biru kecil mencari kelompoknya",
                "",
                "kiko",
            ),
        ]
        crowd_section = (
            "<h2>Contoh Variasi Warga Kampung &amp; Non-Manusia</h2>"
            "<main>" + render_cards(crowd, prefix="demo-") + "</main>"
        )

    title = html.escape(str(bible.get("title", video_id)))
    doc = (
        '<!doctype html><html lang="id"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Pratinjau Aktor Storybook 2.5D — {title}</title><style>"
        "body{font:16px system-ui;background:#f7eddc;color:#40332d;margin:24px}"
        "main{display:flex;flex-wrap:wrap;gap:20px;margin-bottom:28px}"
        "article{background:white;padding:16px;border-radius:14px;width:265px;"
        "box-shadow:0 4px 16px rgba(64,51,45,.08)}"
        "h2{font-size:18px;margin:0 0 6px}p{font-size:12px;margin:0 0 12px;color:#6e5b52;line-height:1.4}"
        "img{width:100%;height:auto;border-radius:10px;"
        "background:repeating-conic-gradient(#eee 0 25%,#fff 0 50%) 0/18px 18px}"
        "</style>"
        f"<h1>Pratinjau Aktor Storybook 2.5D — {title}</h1>"
        "<p>Setiap tokoh punya DNA visual unik (bentuk wajah, hidung, rambut/hijab, "
        "penutup kepala, kumis, lapisan pakaian, dan bayangan lantai).</p>"
        f"<main>{main_cards}</main>{crowd_section}</html>"
    )
    index = folder / "index.html"
    index.write_text(doc, encoding="utf-8")
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="ID pekerjaan (misal 2026-w47-03)")
    parser.add_argument(
        "--demo-crowd",
        action="store_true",
        help="Tampilkan juga contoh 6 variasi warga kampung & ikan.",
    )
    args = parser.parse_args()
    try:
        result = build_actor_preview(args.id, include_crowd_demo=args.demo_crowd)
        print(f"PRATINJAU AKTOR HD: {result}")
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"GAGAL: {exc}\n")


if __name__ == "__main__":
    main()
