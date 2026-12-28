"""Tes otomatis untuk AI-Office Upgrade Blueprint (3D Isometric Explainer, 6GB VRAM, 100% Gratis)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from office import db, explainer_pipeline
from office.agents import adit, agus, bayu, rina, sari
from office.audio import aligner, tts_f5
from office.config import load_json


class IsometricBlueprintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir()
        (self.root / "output").mkdir()
        (self.root / "renderer_remotion" / "public" / "jobs").mkdir(parents=True)

        patches = [
            patch.object(db, "DB_PATH", self.root / "data" / "office.db"),
            patch.object(explainer_pipeline, "OUTPUT_DIR", self.root / "output"),
            patch.object(explainer_pipeline, "REMOTION_DIR", self.root / "renderer_remotion"),
            patch.object(
                explainer_pipeline,
                "REMOTION_PUBLIC_JOBS",
                self.root / "renderer_remotion" / "public" / "jobs",
            ),
            patch.object(tts_f5, "OUTPUT_DIR", self.root / "output"),
            patch.object(aligner, "OUTPUT_DIR", self.root / "output"),
            patch.object(sari, "OUTPUT_DIR", self.root / "output"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        db.init()

    def test_sfx_map_contains_minimum_15_required_cues(self):
        sfx_map = load_json("sfx_map.json")
        cues = sfx_map.get("cues", {})
        required = {
            "whoosh_fast",
            "slide_whoosh",
            "pop_in",
            "thud_drop",
            "flip_snap",
            "rain_loop",
            "wind_gust",
            "sizzle_heat",
            "water_splash",
            "error_buzz",
            "ding_success",
            "confetti_cheer",
            "camera_click",
            "tick_soft",
            "chime_cta",
        }
        self.assertTrue(required.issubset(set(cues.keys())))

    def test_agus_locks_3d_isometric_preset_and_ui_palette(self):
        pack = agus.make_style_pack("Kenapa rumah bentuk L lebih adem")
        self.assertEqual(pack["preset_id"], "3d_isometric_explainer")
        self.assertEqual(pack["visual_style"]["id"], "3d_isometric_explainer")
        self.assertEqual(pack["target_wps"], 2.4)
        self.assertIn("danger", pack["ui_palette"])
        self.assertIn("solution", pack["ui_palette"])
        self.assertIn("highlight", pack["ui_palette"])

    def test_rina_and_bayu_generate_valid_blueprint_schemas(self):
        idea = "Kenapa rumah bentuk L jauh lebih adem dan lega daripada rumah di tengah tanah"
        pack = agus.make_style_pack(idea)
        script = rina.write_script(idea, pack)
        timeline = bayu.build_scene_timeline("test-01", pack, script)

        self.assertEqual(script["beats"][0]["type"], "hook")
        self.assertEqual(script["target_wps"], 2.4)
        self.assertIn("base_world", timeline)
        self.assertIn("beat_actions", timeline)
        self.assertEqual(len(timeline["beat_actions"]), len(script["beats"]))

        report = sari.validate_project(script, timeline, None, pack=pack)
        self.assertTrue(report["passed"], msg=f"QC gagal: {report['errors']}")

    def test_sari_catches_wps_structure_sfx_and_safe_zone_violations(self):
        bad_script = {
            "title": "Contoh Gagal",
            "target_wps": 4.2,
            "beats": [
                {
                    "beat_id": 1,
                    "type": "problem",
                    "text": "Beat pertama bukan hook dan tidak diikuti solution.",
                    "highlight_words": [],
                    "callout": {"label": "menabrak tombol kanan", "style": "danger", "position": "bottom_right"},
                    "sfx_cue": "sfx_tidak_terdaftar",
                }
            ],
        }
        report = sari.validate_project(bad_script, None, None, strict_wps=True)
        self.assertFalse(report["passed"])
        joined = " | ".join(report["errors"])
        self.assertIn("hook", joined)
        self.assertIn("solution", joined)
        self.assertIn("sfx_map.json", joined)
        self.assertIn("safe zone", joined)
        self.assertIn("Ritme baca", joined)

    def test_full_5_stage_explainer_pipeline_mock_mode(self):
        vid = db.add_video("Kenapa rumah bentuk L jauh lebih adem dan lega daripada rumah di tengah tanah")
        bundle_path = explainer_pipeline.produce_isometric(
            vid,
            tts_backend="mock",
            align_backend="fallback",
            skip_render=True,
            isolated_subprocesses=False,
        )
        self.assertTrue(Path(bundle_path).exists())
        out_dir = self.root / "output" / vid
        for fname in ("style_pack.json", "script.json", "scene_timeline.json", "timestamps.json", "qc_report.json", "explainer_bundle.json"):
            self.assertTrue((out_dir / fname).exists(), msg=f"File wajib tidak ada: {fname}")

        qc = json.loads((out_dir / "qc_report.json").read_text(encoding="utf-8"))
        self.assertTrue(qc["passed"], msg=f"QC report gagal: {qc}")
        self.assertTrue((out_dir / "audio" / "voiceover.wav").exists())


if __name__ == "__main__":
    unittest.main()
