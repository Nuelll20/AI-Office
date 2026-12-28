"""CLI utama AI-Office dengan orkestrator sekuensial ramah 6GB VRAM."""
import argparse
import re
import time

from . import db, explainer_pipeline, pipeline, server, telegram
from .agents import adit, sari
from .audio import aligner, tts_f5
from .config import env


def _default_mode():
    return env("PIPELINE_MODE", "isometric").strip().lower()


def cmd_scout(a):
    adit.run(a.n)


def cmd_pick(a):
    batch = adit.latest_batch()
    if not batch:
        print("Belum ada ide. Jalankan dulu:  python -m office.cli scout")
        return
    nums = list(a.numbers)
    if not nums:
        if not telegram.configured():
            print("Telegram belum diset. Pilih manual, contoh:  python -m office.cli pick 1 3 5")
            return
        print("Menunggu balasan di Telegram (contoh: 1 3 5)...")
        end = time.time() + a.wait
        while time.time() < end and not nums:
            txt = telegram.wait_reply(int(max(1, min(60, end - time.time()))))
            if txt:
                nums = [int(x) for x in re.findall(r"\d+", txt)]
    if not nums:
        print("Tidak ada pilihan.")
        return
    picked = []
    for i, idea in enumerate(batch, 1):
        if i in nums:
            db.run("UPDATE ideas SET status='picked' WHERE id=?", (idea["id"],))
            picked.append(idea)
        elif idea["status"] == "proposed":
            db.run("UPDATE ideas SET status='rejected' WHERE id=?", (idea["id"],))
    for idea in picked:
        vid = db.add_video(idea["text"])
        print(f"Masuk antrean: {vid}  {idea['text'][:70]}")
    telegram.send(f"✅ {len(picked)} ide masuk antrean produksi")


def cmd_idea(a):
    vid = db.add_video(a.text)
    print(f"Masuk antrean: {vid}")


def cmd_produce(a):
    mode = (a.mode or _default_mode()).strip().lower()
    if mode == "legacy":
        if a.id:
            pipeline.produce(a.id)
        elif a.all:
            while pipeline.produce_next():
                pass
        else:
            pipeline.produce_next()
        return

    kwargs = {
        "tts_backend": a.tts_backend,
        "align_backend": a.align_backend,
        "lenient_wps": a.lenient_wps,
        "skip_render": a.skip_render,
    }
    if a.id:
        explainer_pipeline.produce_isometric(a.id, **kwargs)
    elif a.all:
        while explainer_pipeline.produce_next_isometric(**kwargs):
            pass
    else:
        explainer_pipeline.produce_next_isometric(**kwargs)


def cmd_status(a):
    rows = db.query("SELECT id,status,idea FROM videos ORDER BY created_at, id")
    if not rows:
        print("Belum ada video.")
    for r in rows:
        print(f"{r['id']:<14} {r['status']:<16} {r['idea'][:60]}")


def cmd_demo(a):
    if a.legacy:
        vid = db.add_video("Penjaga mercusuar menerima surat tiap malam dari orang yang sudah meninggal 50 tahun lalu")
        pipeline.produce(vid)
        return
    vid = db.add_video("Kenapa rumah bentuk L jauh lebih adem dan lega daripada rumah di tengah tanah")
    explainer_pipeline.produce_isometric(
        vid,
        tts_backend=a.tts_backend,
        align_backend=a.align_backend,
        lenient_wps=a.lenient_wps,
        skip_render=a.skip_render,
    )


def cmd_qc(a):
    report = sari.run_qc(a.id, strict_wps=not a.lenient_wps)
    import json

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


def cmd_tts(a):
    meta = tts_f5.generate_voiceover(a.id, backend=a.backend)
    print(f"VOICEOVER SIAP: {meta['voiceover_path']} ({meta['duration_sec']:.2f} dtk, backend={meta['backend']})")


def cmd_align(a):
    ts = aligner.align_video(a.id, backend=a.backend)
    print(f"TIMESTAMPS SIAP: {len(ts['words'])} kata ({ts['duration_sec']:.2f} dtk)")


def cmd_render3d(a):
    out = explainer_pipeline.stage5_render_remotion(a.id, skip_render=a.export_only)
    print(f"REMOTION OUTPUT: {out}")


def cmd_init_assets(a):
    from scripts.generate_cc0_sfx import generate_all

    created = generate_all(force=a.force)
    print(f"Aset starter CC0 siap ({len(created)} file baru dibuat di assets/sfx/ & assets/bgm/).")


def main():
    p = argparse.ArgumentParser(prog="office")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init").set_defaults(f=lambda a: print("DB siap."))

    s = sub.add_parser("scout")
    s.add_argument("-n", type=int, default=6)
    s.set_defaults(f=cmd_scout)

    k = sub.add_parser("pick")
    k.add_argument("numbers", nargs="*", type=int)
    k.add_argument("--wait", type=int, default=600)
    k.set_defaults(f=cmd_pick)

    i = sub.add_parser("idea")
    i.add_argument("text")
    i.set_defaults(f=cmd_idea)

    r = sub.add_parser("produce")
    r.add_argument("--all", action="store_true")
    r.add_argument("--id")
    r.add_argument("--mode", choices=("isometric", "legacy"), default=None)
    r.add_argument("--tts-backend", choices=("auto", "f5", "edge", "mock"), default=None)
    r.add_argument("--align-backend", choices=("auto", "whisper", "fallback"), default="auto")
    r.add_argument("--lenient-wps", action="store_true")
    r.add_argument("--skip-render", action="store_true")
    r.set_defaults(f=cmd_produce)

    sub.add_parser("status").set_defaults(f=cmd_status)

    d = sub.add_parser("demo")
    d.add_argument("--legacy", action="store_true")
    d.add_argument("--tts-backend", choices=("auto", "f5", "edge", "mock"), default="auto")
    d.add_argument("--align-backend", choices=("auto", "whisper", "fallback"), default="auto")
    d.add_argument("--lenient-wps", action="store_true")
    d.add_argument("--skip-render", action="store_true")
    d.set_defaults(f=cmd_demo)

    u = sub.add_parser("ui")
    u.add_argument("--port", type=int, default=8000)
    u.set_defaults(f=lambda a: server.serve(a.port))

    q = sub.add_parser("qc")
    q.add_argument("--id", required=True)
    q.add_argument("--lenient-wps", action="store_true")
    q.set_defaults(f=cmd_qc)

    t = sub.add_parser("tts")
    t.add_argument("--id", required=True)
    t.add_argument("--backend", choices=("auto", "f5", "edge", "mock"), default=None)
    t.set_defaults(f=cmd_tts)

    al = sub.add_parser("align")
    al.add_argument("--id", required=True)
    al.add_argument("--backend", choices=("auto", "whisper", "fallback"), default="auto")
    al.set_defaults(f=cmd_align)

    r3 = sub.add_parser("render-3d")
    r3.add_argument("--id", required=True)
    r3.add_argument("--export-only", action="store_true")
    r3.set_defaults(f=cmd_render3d)

    ia = sub.add_parser("init-assets")
    ia.add_argument("--force", action="store_true")
    ia.set_defaults(f=cmd_init_assets)

    a = p.parse_args()
    db.init()
    a.f(a)


if __name__ == "__main__":
    main()
