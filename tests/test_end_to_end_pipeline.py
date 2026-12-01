"""Tes otomatis untuk render_worker, approval Telegram, dan aktor HD."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from office import actor_rig, db, intake, location_assets, remotion_bridge, render_worker, scene_render, story_worker, telegram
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
            report = render_worker.process_next(
                source="telegram",
                use_comfyui=True,
                send_to_telegram=True,
                engine="pillow",
            )

        self.assertIsNotNone(report)
        self.assertEqual(report["video_id"], self.video_id)
        self.assertEqual(report["engine"], "pillow")
        self.assertEqual(report["status"], "awaiting_approval")
        self.assertTrue(report["telegram_sent"])
        m_loc.assert_called_once()
        m_sc.assert_called_once_with(self.video_id, scene_number=1)
        m_cat.assert_called_once()
        m_tg.assert_called_once()
        self.assertEqual(db.get_video(self.video_id)["status"], "awaiting_approval")

    def test_render_worker_remotion_engine_delivers_to_telegram(self):
        fake_bg = Path(self.tmp.name) / "terumbu.png"
        fake_bg.write_bytes(b"fake-png")

        def fake_remotion(video_id, out_mp4, *, scenes_limit=None, crf=20, timeout=1800, visual_mode="toon3d"):
            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
            Path(out_mp4).write_bytes(b"remotion-mp4-bytes")
            return Path(out_mp4), {"scenes": [{}]}

        fake_qc = {
            "has_video": True,
            "has_audio": True,
            "width": 1080,
            "height": 1920,
            "duration_sec": 7.5,
            "size_bytes": 102400,
        }

        with (
            patch.object(render_worker, "ensure_locations", return_value={"location:terumbu": fake_bg}) as m_loc,
            patch.object(render_worker, "render_with_remotion", side_effect=fake_remotion) as m_rem,
            patch.object(render_worker, "probe_video", return_value=fake_qc),
            patch.object(render_worker.telegram, "configured", return_value=True),
            patch.object(render_worker.telegram, "send_video", return_value={"message_id": 100}) as m_tg,
        ):
            report = render_worker.process_next(
                source="telegram",
                use_comfyui=True,
                send_to_telegram=True,
                engine="remotion",
                visual_mode="rig",
            )

        self.assertIsNotNone(report)
        self.assertEqual(report["engine"], "remotion")
        self.assertEqual(report["visual_mode"], "rig")
        self.assertEqual(report["status"], "awaiting_approval")
        self.assertTrue(report["telegram_sent"])
        m_loc.assert_called_once()
        m_rem.assert_called_once()
        m_tg.assert_called_once()

    def test_remotion_bridge_exports_universal_scene_flags(self):
        root = Path(self.tmp.name)
        fake_wav = root / "scene1.wav"
        fake_wav.write_bytes(b"RIFF0000WAVEfmt ")

        board = _sample_board()
        # Tambah scene tidur untuk memastikan show_notebook_insert selalu False saat tidur
        board["scenes"].append({
            "id": 2,
            "beat_id": "beat_2",
            "location": "terumbu",
            "action": "Nori tertidur lelap di dekat karang dengan buku catatannya.",
            "lines": [{"speaker": "narrator", "text": "Malam pun tiba."}],
            "asset_refs": {
                "actors": ["character:ikan_biru:nori_default"],
                "props": [],
                "background": "location:terumbu",
            },
            "visual": {
                "shot": "medium",
                "camera": {"motion": "static"},
                "lighting": {"mode": "night"},
                "actors": [
                    {
                        "asset_id": "character:ikan_biru:nori_default",
                        "x": 0.5,
                        "y": 0.6,
                        "scale": 0.8,
                        "facing": "right",
                        "visible": True,
                        "expression": "tenang",
                    }
                ],
                "props": [],
                "actions": [],
            },
        })
        db.update_video(self.video_id, scenes=board)

        with (
            patch.object(remotion_bridge, "OUTPUT_DIR", root / "output"),
            patch.object(remotion_bridge, "RENDERER_DIR", root / "renderer"),
            patch.object(remotion_bridge, "PUBLIC_JOBS_DIR", root / "renderer" / "public" / "jobs"),
            patch.object(remotion_bridge, "_discover_saved_assets", return_value={}),
            patch.object(
                remotion_bridge,
                "_prepare_audio_timeline",
                return_value=(fake_wav, 3.0, [], []),
            ),
            patch.object(remotion_bridge, "_audio_rms_per_frame", return_value=[0.0] * 90),
        ):
            bundle_path, bundle = remotion_bridge.export_remotion_bundle(self.video_id)

        self.assertTrue(bundle_path.exists())
        self.assertEqual(len(bundle["scenes"]), 2)
        self.assertEqual(bundle["scenes"][0]["actors"][0]["spec"]["species"], "fish")
        self.assertTrue(bundle["scenes"][1]["is_sleeping"])
        self.assertFalse(bundle["scenes"][1]["show_notebook_insert"])
        self.assertEqual(bundle["scenes"][1]["actors"][0]["pose"], "sleep")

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

    def test_location_variant_splits_interior_vs_exterior(self):
        indoor_scene = {
            "action": "Anak tertidur lelap di meja belajar dalam rumah pada tengah malam.",
            "visual": {"composition": "dinding kayu dan lampu minyak"},
        }
        outdoor_scene = {
            "action": "Ibu dan anak berbicara di teras depan rumah.",
            "visual": {"composition": "teras kayu depan rumah"},
        }
        self.assertEqual(
            location_assets.location_variant_asset_id("location:rumah_kayu", indoor_scene, "Rumah Kayu"),
            "location:rumah_kayu__interior",
        )
        self.assertEqual(
            location_assets.location_variant_asset_id("location:rumah_kayu", outdoor_scene, "Rumah Kayu"),
            "location:rumah_kayu",
        )

    def test_emotional_tts_prosody_modulates_rate_and_pitch(self):
        base = {"voice": "id-ID-GadisNeural", "rate": "-2%", "pitch": "+0Hz"}
        sad_cfg, sad_emo, sad_gap = scene_render._apply_emotional_prosody(base, "Maafkan Ibu ya, Nak. Penghasilan Ibu belum cukup.")
        happy_cfg, happy_emo, _ = scene_render._apply_emotional_prosody(base, "Terima kasih, Bu! Aku berhasil lulus!")
        self.assertEqual(sad_emo, "sad")
        self.assertEqual(happy_emo, "excited")
        self.assertGreater(sad_gap, 0.2)
        self.assertNotEqual(sad_cfg["rate"], happy_cfg["rate"])
        self.assertNotEqual(sad_cfg["pitch"], happy_cfg["pitch"])

    def test_align_timeline_to_rms_trims_silence_and_snaps_sentence_pause(self):
        # 30 fps, 6 detik (180 frame):
        # - kalimat 1 bersuara di 1.0..2.0 dtk (frame 30..60)
        # - hening di 2.0..2.8 dtk (frame 61..83)
        # - kalimat 2 bersuara di 2.8..4.5 dtk (frame 84..135)
        # - hening ekor MP3 di 4.5..5.6 dtk
        rms = [0.0] * 180
        for f in range(30, 61):
            rms[f] = 0.08
        for f in range(84, 136):
            rms[f] = 0.09
        lines = [{
            "index": 1,
            "speaker": "ibu",
            "speaker_label": "Ibu",
            "text": "Kalimat satu. Kalimat dua.",
            "start": 0.85,
            "end": 5.6,
        }]
        cues = [
            {"start": 0.95, "end": 3.1, "speaker_label": "Ibu", "text": "Kalimat satu."},
            {"start": 3.05, "end": 5.55, "speaker_label": "Ibu", "text": "Kalimat dua."},
        ]
        a_lines, a_cues = remotion_bridge._align_timeline_to_rms(lines, cues, rms, 30)
        self.assertAlmostEqual(a_lines[0]["start"], 0.97, delta=0.06)
        self.assertAlmostEqual(a_lines[0]["end"], 4.58, delta=0.08)
        self.assertAlmostEqual(a_cues[0]["end"], 2.06, delta=0.08)
        self.assertAlmostEqual(a_cues[1]["start"], 2.78, delta=0.08)
        self.assertAlmostEqual(a_cues[1]["end"], 4.58, delta=0.08)


if __name__ == "__main__":
    unittest.main()
