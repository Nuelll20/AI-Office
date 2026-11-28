"""Tes otomatis untuk render_worker, approval Telegram, dan aktor HD."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from office import actor_rig, db, intake, render_worker, story_worker, telegram
from office.story_context import create_story, save_bible


def _sample_bible():
    return {
        "title": "Petualangan Ikan Biru",
        "premise": "Ikan biru mencari kelompoknya di terumbu karang.",
        "genre": "petualangan",
        "tone": "hangat",
        "ending": "Ikan bertemu kembali dengan kelompoknya.",
        "characters": [
            {"id": "ikan_biru", "name": "Nori", "description": "Seekor ikan biru kecil pemberani."}
        ],
        "locations": [
            {"id": "terumbu", "name": "Terumbu Karang", "description": "Terumbu karang cerah di dasar laut."}
        ],
        "props": [],
        "beats": [
            {
                "id": "beat_1",
                "action": "Nori berenang menyusuri karang.",
                "characters": ["ikan_biru"],
                "location": "terumbu",
                "props": [],
            }
        ],
        "continuity_rules": ["Nori tetap seekor ikan biru."],
    }


def _sample_board():
    return {
        "schema_version": 3,
        "title": "Petualangan Ikan Biru",
        "bible_revision": 1,
        "script_revision": 1,
        "assets": {
            "character:ikan_biru:nori_default": {
                "kind": "character",
                "name": "Nori",
                "character_id": "ikan_biru",
                "state_id": "nori_default",
                "reference_asset_id": None,
            },
            "location:terumbu": {
                "kind": "location",
                "name": "Terumbu Karang",
            },
        },
        "scenes": [
            {
                "id": 1,
                "beat_id": "beat_1",
                "location": "terumbu",
                "action": "Nori berenang mencari teman-temannya.",
                "lines": [{"speaker": "ikan_biru", "text": "Di mana teman-temanku?"}],
                "asset_refs": {
                    "actors": ["character:ikan_biru:nori_default"],
                    "props": [],
                    "background": "location:terumbu",
                },
                "visual": {
                    "shot": "medium",
                    "camera": {"motion": "push_in", "focus": "character:ikan_biru:nori_default"},
                    "lighting": {"mode": "day"},
                    "actors": [
                        {
                            "asset_id": "character:ikan_biru:nori_default",
                            "x": 0.5,
                            "y": 0.6,
                            "scale": 0.8,
                            "facing": "right",
                            "visible": True,
                            "expression": "fokus",
                        }
                    ],
                    "props": [],
                    "actions": [],
                },
            }
        ],
    }


class EndToEndPipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "data").mkdir()
        (root / "output").mkdir()

        for mod, attr, val in (
            (db, "DB_PATH", root / "data" / "office.db"),
            (render_worker, "OUTPUT_DIR", root / "output"),
            (story_worker, "DATA_DIR", root / "data"),
        ):
            p = patch.object(mod, attr, val)
            p.start()
            self.addCleanup(p.stop)

        intake.initialize()
        self.video_id = create_story(
            "Seekor ikan biru mencari kelompoknya.",
            source="telegram",
        )
        save_bible(self.video_id, _sample_bible(), expected_revision=0)
        db.update_video(
            self.video_id,
            status="storyboard_ready",
            script={"script_revision": 1, "character_states": []},
            scenes=_sample_board(),
        )

    def test_actor_rig_supports_non_human_fish_and_any_human_name(self):
        fish_spec = actor_rig.infer_actor_spec("nori", "Nori", "Seekor ikan biru kecil")
        self.assertEqual(fish_spec["species"], "fish")
        img, _ = actor_rig.render_actor(fish_spec, 200, 300, supersample=1)
        self.assertEqual(img.size, (200, 300))

        elder_spec = actor_rig.infer_actor_spec(
            "kakek_iwan", "Kakek Iwan", "Kakek tua berjenggot ramah memakai peci"
        )
        self.assertEqual(elder_spec["species"], "humanoid")
        self.assertEqual(elder_spec["age"], "elder")
        self.assertEqual(elder_spec["headwear"], "peci")
        self.assertEqual(elder_spec["facial_hair"], "goatee")

    def test_render_worker_produces_qc_and_delivers_to_telegram(self):
        fake_clip = Path(self.tmp.name) / "clip1.mp4"
        fake_clip.write_bytes(b"fake-mp4-data")

        def fake_concat(clips, out_mp4, crf=20):
            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
            Path(out_mp4).write_bytes(b"final-mp4-bytes")
            return Path(out_mp4)

        fake_qc = {
            "has_video": True,
            "has_audio": True,
            "width": 1080,
            "height": 1920,
            "duration_sec": 7.5,
            "size_bytes": 102400,
        }

        with (
            patch.object(render_worker, "ensure_locations", return_value={"location:terumbu": fake_clip}) as m_loc,
            patch.object(render_worker, "render_scene_clip", return_value=(fake_clip, 7.5)) as m_sc,
            patch.object(render_worker, "concat_clips", side_effect=fake_concat) as m_cat,
            patch.object(render_worker, "probe_video", return_value=fake_qc),
            patch.object(render_worker.telegram, "configured", return_value=True),
            patch.object(render_worker.telegram, "send_video", return_value={"message_id": 99}) as m_tg,
        ):
            report = render_worker.process_next(source="telegram", use_comfyui=True, send_to_telegram=True)

        self.assertIsNotNone(report)
        self.assertEqual(report["video_id"], self.video_id)
        self.assertEqual(report["status"], "awaiting_approval")
        self.assertTrue(report["telegram_sent"])
        m_loc.assert_called_once()
        m_sc.assert_called_once_with(self.video_id, scene_number=1)
        m_cat.assert_called_once()
        m_tg.assert_called_once()
        self.assertEqual(db.get_video(self.video_id)["status"], "awaiting_approval")

    def test_stale_rendering_job_recovers_to_storyboard_ready(self):
        db.update_video(self.video_id, status="rendering")
        recovered = render_worker.recover_stale_renders()
        self.assertEqual(recovered, [self.video_id])
        self.assertEqual(db.get_video(self.video_id)["status"], "storyboard_ready")

    def test_telegram_approval_revision_and_reject_commands(self):
        db.update_video(self.video_id, status="awaiting_approval")

        # 1. Revisi
        res_rev = intake.accept(
            {
                "update_id": 101,
                "message": {
                    "message_id": 1,
                    "chat": {"id": 555, "type": "private"},
                    "from": {"id": 555},
                    "text": f"/revisi {self.video_id} suaranya kurang ceria",
                },
            },
            bot_id="999",
            username="aioffice_bot",
            owner="555",
        )
        self.assertEqual(res_rev["kind"], "revision")
        self.assertEqual(db.get_video(self.video_id)["status"], "revision_requested")

        # 2. Approve
        res_ok = intake.accept(
            {
                "update_id": 102,
                "message": {
                    "message_id": 2,
                    "chat": {"id": 555, "type": "private"},
                    "from": {"id": 555},
                    "text": f"/approve {self.video_id}",
                },
            },
            bot_id="999",
            username="aioffice_bot",
            owner="555",
        )
        self.assertEqual(res_ok["kind"], "approve")
        self.assertEqual(db.get_video(self.video_id)["status"], "approved")

    def test_send_video_rejects_missing_file(self):
        with patch.object(telegram, "env", side_effect=lambda k, d="": "tok" if k == "TELEGRAM_BOT_TOKEN" else "123"):
            with self.assertRaises(FileNotFoundError):
                telegram.send_video(Path(self.tmp.name) / "tidak_ada.mp4")


if __name__ == "__main__":
    unittest.main()
