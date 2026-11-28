"""Pilih satu komponen utama untuk sprite tokoh dari cutout tersimpan."""
import argparse
import html
import json
import re
from array import array
from collections import deque

from PIL import Image, ImageChops, ImageFilter

from . import db
from .asset_cutout import alpha_details, latest_proof
from .asset_proof import image_details, write_json
from .story_worker import worker_lock


def foreground_components(alpha):
    width, height = alpha.size
    pixels = alpha.point(lambda value: 255 if value > 16 else 0).tobytes()
    labels = array("I", [0]) * (width * height)
    components = []
    for start, value in enumerate(pixels):
        if not value or labels[start]:
            continue
        label = len(components) + 1
        labels[start] = label
        queue = deque([start])
        area = 0
        x0 = x1 = start % width
        y0 = y1 = start // width
        while queue:
            index = queue.popleft()
            x, y = index % width, index // width
            area += 1
            x0, x1 = min(x0, x), max(x1, x)
            y0, y1 = min(y0, y), max(y1, y)
            for ny in range(max(0, y - 1), min(height, y + 2)):
                for nx in range(max(0, x - 1), min(width, x + 2)):
                    neighbor = ny * width + nx
                    if pixels[neighbor] and not labels[neighbor]:
                        labels[neighbor] = label
                        queue.append(neighbor)
        components.append({
            "label": label,
            "area": area,
            "bbox": [x0, y0, x1 + 1, y1 + 1],
        })
    return labels, components


def isolate_character(source, output):
    with Image.open(source) as original:
        if "A" not in original.getbands():
            raise ValueError("Sumber tokoh harus memiliki kanal alpha.")
        image = original.convert("RGBA")
    alpha = image.getchannel("A")
    labels, components = foreground_components(alpha)
    if not components:
        raise ValueError("Tidak ditemukan foreground tokoh.")
    primary = max(components, key=lambda item: (
        item["area"], -item["bbox"][0], -item["bbox"][1],
    ))
    keep = {primary["label"]}
    x0, y0, x1, y1 = primary["bbox"]
    # Pertahankan fragmen kecil yang berada di dalam batas tubuh utama.
    for item in components:
        a, b, c, d = item["bbox"]
        if (item["area"] <= primary["area"] * 0.02
                and x0 <= a and y0 <= b and c <= x1 and d <= y1):
            keep.add(item["label"])
    mask = Image.frombytes("L", image.size, bytes(
        255 if label in keep else 0 for label in labels
    ))
    # Sertakan pinggiran antialias di sekitar komponen terpilih.
    mask = mask.filter(ImageFilter.MaxFilter(3))
    image.putalpha(ImageChops.multiply(alpha, mask))
    bbox = image.getchannel("A").getbbox()
    if bbox is None:
        raise ValueError("Hasil pemilihan tokoh kosong.")
    cropped = image.crop(bbox)
    padding = 12
    canvas = Image.new(
        "RGBA",
        (cropped.width + padding * 2, cropped.height + padding * 2),
        (0, 0, 0, 0),
    )
    canvas.alpha_composite(cropped, (padding, padding))
    temporary = output.with_suffix(".tmp")
    canvas.save(temporary, format="PNG")
    temporary.replace(output)
    return {
        "foreground_components": len(components),
        "retained_components": len(keep),
        "selected_bbox": primary["bbox"],
    }


def prepare_sprites(video_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError("ID pekerjaan tidak valid.")
    video = db.get_video(video_id)
    if not video:
        raise ValueError("Pekerjaan tidak ditemukan.")
    proof_folder, proof = latest_proof(video_id, video)
    candidates = []
    for path in proof_folder.glob("cutouts-*/manifest.json"):
        value = json.loads(path.read_text(encoding="utf-8"))
        if (value.get("purpose") == "cutout_proof"
                and value.get("source_proof_id") == proof["proof_id"]
                and value.get("video_id") == video_id):
            candidates.append((path.stat().st_mtime_ns, path.parent, value))
    if not candidates:
        raise ValueError("Jalankan office.asset_cutout untuk uji aset terbaru dahulu.")
    _, source_folder, manifest = max(candidates, key=lambda item: item[0])
    folder = source_folder / "single-v1"
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    for asset in manifest["assets"]:
        source = (source_folder / asset["file"]).resolve()
        if source.parent != source_folder.resolve():
            raise ValueError("Path sumber keluar dari folder cutout.")
        if image_details(source) != asset["image"]:
            raise ValueError(f"Gambar sumber berubah: {source}")
        output = folder / source.name
        if asset["kind"] == "character":
            isolation = isolate_character(source, output)
            print(
                f"{asset['name']}: {isolation['foreground_components']} komponen foreground; "
                "komponen utama dipilih.",
                flush=True,
            )
        else:
            temporary = output.with_suffix(".tmp")
            temporary.write_bytes(source.read_bytes())
            temporary.replace(output)
            isolation = None
        records.append({
            "asset_id": asset["asset_id"],
            "kind": asset["kind"],
            "name": asset["name"],
            "file": output.name,
            "source_image": asset["image"],
            "image": image_details(output),
            "isolation": isolation,
            **alpha_details(output),
        })
    write_json(folder / "manifest.json", {
        "purpose": "single_sprite_proof",
        "video_id": video_id,
        "source_proof_id": proof["proof_id"],
        "assets": records,
    })
    cards = "".join(
        '<article><h2>' + html.escape(item["name"]) + '</h2><img src="'
        + html.escape(item["file"], quote=True) + '"></article>'
        for item in records
    )
    document = (
        '<!doctype html><html lang="id"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Sprite pilihan</title><style>'
        'body{font:16px system-ui;background:#f7eddc;padding:24px}'
        'main{display:flex;flex-wrap:wrap;gap:24px}article{width:300px}'
        'img{width:100%;height:600px;object-fit:contain;'
        'background:repeating-conic-gradient(#ddd 0 25%,#fff 0 50%) 0/20px 20px}'
        '</style><h1>Pratinjau sprite pilihan</h1>'
        '<p>Periksa keutuhan tubuh dan tepi objek sebelum dipakai sebagai referensi.</p>'
        '<main>' + cards + '</main></html>'
    )
    path = folder / "index.html"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(document, encoding="utf-8")
    temporary.replace(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True)
    args = parser.parse_args()
    try:
        with worker_lock("asset-single.lock", "Bayu sprite"):
            result = prepare_sprites(args.id)
        print(f"PRATINJAU SPRITE: {result}")
    except (RuntimeError, ValueError, KeyError, OSError, TypeError) as exc:
        parser.exit(1, f"GAGAL: {exc}\n")


if __name__ == "__main__":
    main()