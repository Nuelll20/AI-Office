"""Tes otomatis untuk Opsi 1 (Storybook 3D Clay keyframes, BGM/SFX, dan notif progress)."""
import json
import tempfile
import unittest
import wave
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from office import (
    db,
    intake,
    progress_notify,
    remotion_bridge,
    render_worker,
    sound_design,
    story_worker,
    storybook_keyframes,
)
from office.story_context import create_story, save_bible


def _make_png(path, color=(120, 150, 190)):
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (64, 96), color)
    img.save(path, format="PNG")
    return path


def _make_wav(path, seconds=2.0, rate=48000):
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(seconds * rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00\x00\x00" * n_frames)
    return path


def _sample_fish_bible():
    return {
        "title": "Nori di Terumbu Karang",
        "premise": "Seekor ikan biru kecil mencari kelompoknya di terumbu karang.",
        "genre": "petualangan",
        "tone": "hangat",
        "ending": "Nori bertemu kembali dengan teman-temannya.",
        "characters": [
            {"id": "nori", "name": "Nori", "description": "Seekor ikan biru kecil pemberani."}
        ],
        "locations": [
            {"id": "terumbu", "name": "Terumbu Karang", "description": "Terumbu karang cerah di dasar laut."},
            {"id": "rumah_kayu", "name": "Rumah Kayu", "description": "Pondok kayu hangat di tepi pantai."},
        ],
        "props": [],
        "beats": [
            {"id": "beat_1", "action": "Nori berenang.", "characters": ["nori"], "location": "terumbu", "props": []},
            {"id": "beat_2", "action": "Tidur di dalam rumah.", "characters": ["nori"], "location": "rumah_kayu", "props": []},
        ],
        "continuity_rules": ["Nori tetap seekor ikan biru."],
    }


def _sample_board():
    return {
        "schema_version": 3,
        "title": "Nori di Terumbu Karang",
        "bible_revision": 1,
        "script_revision": 1,
        "assets": {
            "character:nori:default": {
                "kind": "character",
                "name": "Nori",
                "character_id": "nori",
                "state_id": "default",
                "reference_asset_id": None,
            },
            "location:terumbu": {"kind": "location", "name": "Terumbu Karang"},
            "location:rumah_kayu": {"kind": "location", "name": "Rumah Kayu"},
        },
        "scenes": [
            {
                "id": 1,
                "beat_id": "beat_1",
                "location": "terumbu",
                "action": "Nori berenang gembira di antara karang yang cerah.",
                "lines": [
                    {"speaker": "nori", "text": "Aku pasti menemukan teman-temanku di balik karang ini!"},
                    {"speaker": "nori", "text": "Lihat, cahaya matahari menembus air laut yang biru."},
                    {"speaker": "nori", "text": "Ayo terus berenang tanpa takut dan pantang menyerah!"},
                ],
                "asset_refs": {
                    "actors": ["character:nori:default"],
                    "props": [],
                    "background": "location:terumbu",
                },
                "visual": {
                    "shot": "medium",
                    "camera": {"motion": "push_in"},
                    "lighting": {"mode": "day"},
                    "actors": [{
                        "asset_id": "character:nori:default",
                        "x": 0.5, "y": 0.6, "scale": 0.8,
                        "facing": "right", "visible": True, "expression": "ceria",
                    }],
                    "props": [],
                    "actions": [],
                },
            },
            {
                "id": 2,
                "beat_id": "beat_2",
                "location": "rumah_kayu",
                "action": "Anak tertidur lelap di meja belajar dalam rumah saat hujan malam.",
                "lines": [{"speaker": None, "text": "Malam pun tenang ditemani lampu minyak."}],
                "asset_refs": {
                    "actors": ["character:nori:default"],
                    "props": [],
                    "background": "location:rumah_kayu",
                },
                "visual": {
                    "shot": "medium",
                    "camera": {"motion": "static"},
                    "lighting": {"mode": "night"},
                    "actors": [{
                        "asset_id": "character:nori:default",
                        "x": 0.5, "y": 0.6, "scale": 0.8,
                        "facing": "right", "visible": True, "expression": "tenang",
                    }],
                    "props": [],
                    "actions": [],
                },
            },
        ],
    }


class Opsi1StorybookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir()
        (self.root / "output").mkdir()
        (self.root / "renderer" / "public" / "jobs").mkdir(parents=True)

        for mod, attr, val in (
            (db, "DB_PATH", self.root / "data" / "office.db"),
            (story_worker, "DATA_DIR", self.root / "data"),
            (storybook_keyframes, "OUTPUT_DIR", self.root / "output"),
            (render_worker, "OUTPUT_DIR", self.root / "output"),
            (remotion_bridge, "OUTPUT_DIR", self.root / "output"),
            (remotion_bridge, "RENDERER_DIR", self.root / "renderer"),
            (remotion_bridge, "PUBLIC_JOBS_DIR", self.root / "renderer" / "public" / "jobs"),
        ):
            p = patch.object(mod, attr, val)
            p.start()
            self.addCleanup(p.stop)

        intake.initialize()
        self.video_id = create_story("Seekor ikan biru mencari kelompoknya.", source="telegram")
        save_bible(self.video_id, _sample_fish_bible(), expected_revision=0)
        db.update_video(
            self.video_id,
            status="storyboard_ready",
            script={"script_revision": 1, "character_states": []},
            scenes=_sample_board(),
        )

    def test_plan_shots_and_atmosphere_universal(self):
        video = db.get_video(self.video_id)
        sc1, sc2 = video["scenes"]["scenes"]
        shots_long = storybook_keyframes.plan_scene_shots(sc1, video, duration_sec=21.0)
        shots_short = storybook_keyframes.plan_scene_shots(sc2, video, duration_sec=8.5)
        self.assertGreaterEqual(len(shots_long), 2)
        self.assertEqual(len(shots_short), 1)
        self.assertEqual(storybook_keyframes.detect_atmosphere(sc1, video["story_bible"]), "bubbles")
        self.assertEqual(storybook_keyframes.detect_atmosphere(sc2, {"premise": "rumah kayu"}), "rain")

        # Pastikan kata berakhiran -ikan ("memberikan", "menghentikan") TIDAK salah terdeteksi sebagai "ikan" (bubbles)
        human_sc = {
            "action": "Guru memberikan soal latihan untuk menghentikan keraguan siswa.",
            "lines": [{"speaker": "guru", "text": "Nilai rendah bukan akhir segalanya."}],
            "visual": {"lighting": {"mode": "day"}},
        }
        self.assertEqual(storybook_keyframes.detect_atmosphere(human_sc, {"premise": "anak kampung belajar"}), "sunbeams")
        self.assertEqual(sound_design.detect_scene_sfx(human_sc, {"premise": "anak kampung belajar"}), "day_breeze")

        prompt, neg, is_int = storybook_keyframes.compose_shot_prompt(
            sc2, shots_short[0], video, use_llm=False
        )
        self.assertTrue(is_int)
        self.assertIn("exterior house", neg.lower())
        self.assertIn("laptop", neg.lower())
        self.assertIn("extra arms", neg.lower())
        self.assertIn("3d animated", prompt.lower())
        self.assertNotIn("miniature", prompt.lower())
        self.assertNotIn("tertidur", prompt.lower())

    def test_plan_only_writes_plan_json(self):
        plan_path, plans = storybook_keyframes.ensure_storybook_keyframes(
            self.video_id, use_llm=False, plan_only=True, emit_events=False
        )
        self.assertTrue(plan_path.exists())
        self.assertEqual(len(plans), 2)
        self.assertTrue(all(len(p["shots"]) >= 1 for p in plans))

    def test_sound_design_synthesizes_real_bgm_sfx_and_mix(self):
        bgm = self.root / "bgm.wav"
        sfx = self.root / "rain.wav"
        voice = _make_wav(self.root / "voice.wav", seconds=2.5)
        mixed = self.root / "mixed.wav"

        with (
            patch.object(sound_design, "ASSETS_BGM_DIR", self.root / "no_bgm"),
            patch.object(sound_design, "ASSETS_SFX_DIR", self.root / "no_sfx"),
        ):
            sound_design.ensure_bgm_wav("warm", 4.0, bgm)
            sound_design.ensure_sfx_wav("rain", 2.5, sfx)
            sound_design.mix_voice_with_sfx(voice, sfx, mixed)

        for wav_file in (bgm, sfx, mixed):
            self.assertTrue(wav_file.exists())
            with wave.open(str(wav_file), "rb") as wf:
                self.assertEqual(wf.getframerate(), 48000)
                self.assertEqual(wf.getnchannels(), 2)
                self.assertGreater(wf.getnframes(), 48000)

    def test_export_remotion_bundle_uses_storybook_keyframes_and_bgm(self):
        kf_dir = self.root / "output" / self.video_id / "keyframes"
        shot1 = _make_png(kf_dir / "s01_shot01.png", (60, 120, 200))
        shot2 = _make_png(kf_dir / "s01_shot02.png", (80, 150, 220))
        shot3 = _make_png(kf_dir / "s02_shot01.png", (40, 35, 65))
        (kf_dir / "manifest.json").write_text(
            json.dumps({
                "purpose": "storybook_keyframes",
                "video_id": self.video_id,
                "scenes": [
                    {
                        "scene_id": 1,
                        "atmosphere": "bubbles",
                        "shots": [
                            {"shot_id": "s01_shot01", "file": shot1.name, "weight_share": 0.5, "camera_preset": "slow_push_in", "framing": "wide"},
                            {"shot_id": "s01_shot02", "file": shot2.name, "weight_share": 0.5, "camera_preset": "gentle_drift", "framing": "close-up"},
                        ],
                    },
                    {
                        "scene_id": 2,
                        "atmosphere": "rain",
                        "shots": [
                            {"shot_id": "s02_shot01", "file": shot3.name, "weight_share": 1.0, "camera_preset": "slow_pull_out", "framing": "medium"},
                        ],
                    },
                ],
            }),
            encoding="utf-8",
        )

        voice_wav = _make_wav(self.root / "v.wav", seconds=3.0)
        with (
            patch.object(sound_design, "ASSETS_BGM_DIR", self.root / "no_bgm"),
            patch.object(sound_design, "ASSETS_SFX_DIR", self.root / "no_sfx"),
            patch.object(remotion_bridge, "_discover_saved_assets", return_value={}),
            patch.object(remotion_bridge, "_prepare_audio_timeline", return_value=(voice_wav, 3.0, [], [])),
            patch.object(remotion_bridge, "_audio_rms_per_frame", return_value=[0.0] * 90),
        ):
            bundle_path, bundle = remotion_bridge.export_remotion_bundle(self.video_id)

        self.assertTrue(bundle_path.exists())
        self.assertEqual(bundle["render_mode"], "storybook")
        self.assertIsNotNone(bundle["bgm_file"])
        self.assertEqual(len(bundle["scenes"][0]["shots"]), 2)
        self.assertEqual(bundle["scenes"][0]["shots"][0]["start_frame"], 0)
        total_shot_frames = sum(sh["duration_frames"] for sh in bundle["scenes"][0]["shots"])
        self.assertEqual(total_shot_frames, bundle["scenes"][0]["duration_frames"])

    def test_render_worker_storybook_mode_and_progress_notify(self):
        # Pasang metadata telegram chat_id seperti cerita nyata dari bot Telegram
        video = db.get_video(self.video_id)
        brief = dict(video["brief"])
        brief["telegram"] = {"chat_id": "555"}
        with closing(db._conn()) as conn:
            with conn:
                conn.execute(
                    "UPDATE videos SET brief=? WHERE id=?",
                    (json.dumps(brief, ensure_ascii=False), self.video_id),
                )

        def fake_remotion(video_id, out_mp4, *, scenes_limit=None, crf=20, timeout=1800, reuse_existing_audio=False, include_bgm=True, include_sfx=True, visual_mode="toon3d"):
            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
            Path(out_mp4).write_bytes(b"storybook-mp4-bytes")
            return Path(out_mp4), {"scenes": [{}, {}]}

        fake_qc = {
            "has_video": True, "has_audio": True,
            "width": 1080, "height": 1920, "duration_sec": 12.0, "size_bytes": 204800,
        }
        with (
            patch.object(
                render_worker,
                "ensure_storybook_keyframes",
                return_value=(self.root / "manifest.json", [{"shots": [{}, {}]}, {"shots": [{}]}]),
            ) as m_kf,
            patch.object(render_worker, "render_with_remotion", side_effect=fake_remotion) as m_rem,
            patch.object(render_worker, "probe_video", return_value=fake_qc),
            patch.object(render_worker.telegram, "configured", return_value=True),
            patch.object(render_worker.telegram, "send", return_value={"message_id": 10}) as m_msg,
            patch.object(render_worker.telegram, "send_video", return_value={"message_id": 11}) as m_vid,
        ):
            report = render_worker.process_next(
                source="telegram",
                use_comfyui=True,
                send_to_telegram=True,
                engine="remotion",
                visual_mode="storybook",
            )

        self.assertEqual(report["visual_mode"], "storybook")
        self.assertEqual(report["keyframes_rendered"], 3)
        m_kf.assert_called_once()
        m_rem.assert_called_once()
        m_vid.assert_called_once()
        self.assertGreaterEqual(m_msg.call_count, 2)

    def test_progress_notify_swallows_telegram_errors(self):
        with (
            patch.object(progress_notify.telegram, "configured", return_value=True),
            patch.object(progress_notify.telegram, "send", side_effect=RuntimeError("network down")),
        ):
            ok = progress_notify.notify_stage(self.video_id, "Uji tahap", "detail", force=True)
        self.assertFalse(ok)

    def test_dialogue_ots_continuity_and_line_locked_shot_timing(self):
        from office import asset_variant, wan_animator

        dialog_scene = {
            "id": 2,
            "location": "rumah_kayu",
            "action": "Ibu mengelus pundak anak sambil menjelaskan kondisi keluarga.",
            "props": ["ransel_biru"],
            "lines": [
                {"speaker": "ibu", "text": "Maafkan Ibu ya, Nak. Ransel birumu masih harus dirawat."},
                {"speaker": "anak", "text": "Tidak apa-apa, Bu. Jahitan Ibu rapi dan tas ini nyaman kupakai."},
            ],
            "visual": {
                "lighting": {"mode": "warm"},
                "actors": [
                    {"asset_id": "character:anak:rumah", "x": 0.35, "y": 0.65, "visible": True, "expression": "tersenyum tulus"},
                    {"asset_id": "character:ibu:rumah", "x": 0.65, "y": 0.60, "visible": True, "expression": "haru dan hangat"},
                ],
            },
        }
        fake_video = {
            "story_bible": {
                "title": "Uji Dialog",
                "characters": [
                    {"id": "anak", "name": "Budi", "description": "Anak laki-laki 9 tahun yang gigih"},
                    {"id": "ibu", "name": "Ibu Budi", "description": "Ibu paruh baya yang lembut"},
                ],
                "locations": [{"id": "rumah_kayu", "name": "Rumah Kayu"}],
            },
            "script": {"character_states": []},
        }
        shots = storybook_keyframes.plan_scene_shots(dialog_scene, fake_video)
        self.assertEqual(len(shots), 2)
        self.assertEqual(shots[0]["shot_kind"], "two_shot")
        self.assertEqual(shots[0]["line_indices"], [0])
        self.assertEqual(shots[1]["shot_kind"], "ots_two_shot")
        self.assertEqual(shots[1]["focus_character_id"], "anak")
        self.assertEqual(shots[1]["addressee_character_id"], "ibu")
        self.assertEqual(shots[1]["line_indices"], [1])

        p2, neg2, _ = storybook_keyframes.compose_shot_prompt(dialog_scene, shots[1], fake_video, use_llm=False)
        self.assertIn("shoulder", p2.lower())
        self.assertIn("backpack", p2.lower())
        self.assertIn("extra arms", neg2.lower())

        # Uji regional dual IPAdapter graph
        g_dual = asset_variant.dual_character_variant_graph(
            checkpoint="sd_xl_base_1.0.safetensors",
            ipadapter_model="ip-adapter-plus_sdxl_vit-h.safetensors",
            clip_vision_model="CLIP-ViT-H-14.safetensors",
            left_reference_image="left.png",
            right_reference_image="right.png",
            left_mask_image="m_left.png",
            right_mask_image="m_right.png",
            prompt=p2,
            negative_prompt=neg2,
            seed=99,
        )
        self.assertEqual(g_dual["15"]["class_type"], "ImageToMask")
        self.assertEqual(g_dual["11"]["inputs"]["attn_mask"], ["15", 0])
        self.assertEqual(g_dual["17"]["inputs"]["attn_mask"], ["16", 0])

        # Uji Wan 2.2 TI2V graph & deteksi model
        fake_nodes = {
            "UNETLoader": {"input": {"required": {"unet_name": [["wan2.2_ti2v_5B_fp16.safetensors"]]}}},
            "CLIPLoader": {"input": {"required": {"clip_name": [["umt5_xxl_fp8_e4m3fn_scaled.safetensors"]]}}},
            "VAELoader": {"input": {"required": {"vae_name": [["wan2.2_vae.safetensors"]]}}},
            "ModelSamplingSD3": {"input": {}},
            "Wan22ImageToVideoLatent": {"input": {}},
            "CreateVideo": {"input": {}},
            "SaveVideo": {"input": {}},
        }
        wan_cfg = wan_animator.choose_wan22_models(fake_nodes)
        self.assertEqual(wan_cfg["unet"], "wan2.2_ti2v_5B_fp16.safetensors")
        motion = wan_animator.compose_motion_prompt(dialog_scene, shots[1])
        self.assertIn("Pixar", motion)
        g_wan = wan_animator.wan22_ti2v_graph(
            unet_name=wan_cfg["unet"],
            clip_name=wan_cfg["clip"],
            vae_name=wan_cfg["vae"],
            start_image="s02_shot02.png",
            prompt=motion,
            length=73,
        )
        self.assertEqual(g_wan["8"]["class_type"], "Wan22ImageToVideoLatent")
        self.assertEqual(g_wan["12"]["class_type"], "SaveVideo")
        self.assertEqual(g_wan["12"]["inputs"]["format"], "mp4")
        self.assertNotIn("codec", g_wan["12"]["inputs"])

        # Uji audio-locked shot switching + video_file bundling di remotion_bridge
        kf_dir = self.root / "output" / self.video_id / "keyframes"
        s1_png = _make_png(kf_dir / "s01_shot01.png", (50, 90, 140))
        s2_png = _make_png(kf_dir / "s01_shot02.png", (90, 140, 190))
        s1_mp4 = kf_dir / "s01_shot01.mp4"
        s1_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 12000)
        (kf_dir / "manifest.json").write_text(
            json.dumps({
                "purpose": "storybook_keyframes",
                "video_id": self.video_id,
                "scenes": [{
                    "scene_id": 1,
                    "atmosphere": "bubbles",
                    "shots": [
                        {
                            "shot_id": "s01_shot01",
                            "file": s1_png.name,
                            "video_file": s1_mp4.name,
                            "weight_share": 0.5,
                            "line_indices": [0],
                            "camera_preset": "slow_push_in",
                            "framing": "two-shot",
                        },
                        {
                            "shot_id": "s01_shot02",
                            "file": s2_png.name,
                            "weight_share": 0.5,
                            "line_indices": [1],
                            "camera_preset": "gentle_drift",
                            "framing": "ots",
                        },
                    ],
                }],
            }),
            encoding="utf-8",
        )
        voice_wav = _make_wav(self.root / "v_sync.wav", seconds=6.0)
        fake_timeline = [
            {"index": 0, "speaker": "nori", "speaker_label": "Nori", "text": "Satu", "start": 0.5, "end": 4.0},
            {"index": 1, "speaker": "nori", "speaker_label": "Nori", "text": "Dua", "start": 4.2, "end": 5.8},
        ]
        with (
            patch.object(sound_design, "ASSETS_BGM_DIR", self.root / "no_bgm"),
            patch.object(sound_design, "ASSETS_SFX_DIR", self.root / "no_sfx"),
            patch.object(remotion_bridge, "_discover_saved_assets", return_value={}),
            patch.object(remotion_bridge, "_prepare_audio_timeline", return_value=(voice_wav, 6.0, fake_timeline, [])),
            patch.object(remotion_bridge, "_audio_rms_per_frame", return_value=[0.0] * 180),
        ):
            _, bundle = remotion_bridge.export_remotion_bundle(self.video_id, scenes_limit=1)

        out_shots = bundle["scenes"][0]["shots"]
        self.assertEqual(len(out_shots), 2)
        self.assertIsNotNone(out_shots[0]["video_file"])
        self.assertTrue(out_shots[0]["video_file"].endswith(".mp4"))
        # Transisi shot harus terkunci di midpoint 4.1s (~frame 123), bukan 50% (frame 90)!
        self.assertAlmostEqual(out_shots[1]["start_frame"], 123, delta=3)

    def test_toon3d_default_mode_skips_comfyui_and_exports_toon3d_bundle(self):
        voice_wav = _make_wav(self.root / "v_toon.wav", seconds=3.0)
        with (
            patch.object(sound_design, "ASSETS_BGM_DIR", self.root / "no_bgm"),
            patch.object(sound_design, "ASSETS_SFX_DIR", self.root / "no_sfx"),
            patch.object(remotion_bridge, "_discover_saved_assets", return_value={}),
            patch.object(remotion_bridge, "_prepare_audio_timeline", return_value=(voice_wav, 3.0, [], [])),
            patch.object(remotion_bridge, "_audio_rms_per_frame", return_value=[0.0] * 90),
        ):
            _, bundle = remotion_bridge.export_remotion_bundle(self.video_id, visual_mode="toon3d")
        self.assertEqual(bundle["render_mode"], "toon3d")

        def fake_remotion(video_id, out_mp4, *, scenes_limit=None, crf=20, timeout=1800, visual_mode="toon3d"):
            self.assertEqual(visual_mode, "toon3d")
            Path(out_mp4).parent.mkdir(parents=True, exist_ok=True)
            Path(out_mp4).write_bytes(b"toon3d-mp4")
            return Path(out_mp4), {"scenes": [{}, {}]}

        fake_qc = {
            "has_video": True, "has_audio": True,
            "width": 1080, "height": 1920, "duration_sec": 12.0, "size_bytes": 120000,
        }
        with (
            patch.object(render_worker, "ensure_storybook_keyframes") as m_kf,
            patch.object(render_worker, "ensure_locations") as m_loc,
            patch.object(render_worker, "render_with_remotion", side_effect=fake_remotion) as m_rem,
            patch.object(render_worker, "probe_video", return_value=fake_qc),
        ):
            report = render_worker.process_next(
                source="telegram",
                use_comfyui=True,
                send_to_telegram=False,
                engine="remotion",
                visual_mode="auto",
            )
        self.assertEqual(report["visual_mode"], "toon3d")
        m_kf.assert_not_called()
        m_loc.assert_not_called()
        m_rem.assert_called_once()

    def test_gemini_tts_voice_assignment_and_wav_synthesis(self):
        import base64
        from office import gemini_tts

        specs = {
            "raka": {"species": "humanoid", "age": "child", "is_female": False},
            "ibu": {"species": "humanoid", "age": "adult", "is_female": True},
            "pak": {"species": "humanoid", "age": "adult", "is_female": False},
        }
        self.assertEqual(gemini_tts.voice_for_speaker(None, specs), "Enzo")
        self.assertEqual(gemini_tts.voice_for_speaker("raka", specs), "Puck")
        # Pastikan tokoh yang tumbuh dewasa di scene akhir tetap konsisten memakai suara dasarnya!
        adult_raka = {"raka": {"species": "humanoid", "age": "adult", "is_female": False}}
        self.assertEqual(gemini_tts.voice_for_speaker("raka", adult_raka, base_actor_specs=specs), "Puck")
        self.assertEqual(gemini_tts.voice_for_speaker("ibu", specs), "Sulafat")
        self.assertEqual(gemini_tts.voice_for_speaker("pak", specs), "Orus")
        self.assertIn("Indonesian", gemini_tts.style_for_emotion("sad", is_narrator=False, spec=specs["ibu"]))

        # Simulasikan respons REST Interactions API dengan PCM mentah -> harus dikonversi jadi WAV valid
        fake_pcm = b"\x00\x00" * 2400
        fake_resp = json.dumps({
            "steps": [{
                "type": "model_output",
                "content": [{
                    "type": "audio",
                    "mime_type": "audio/L16;rate=24000",
                    "data": base64.b64encode(fake_pcm).decode("ascii"),
                }],
            }],
        }).encode("utf-8")

        class _FakeHTTPResp:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return fake_resp

        out_wav = self.root / "gemini_test.wav"
        with (
            patch.object(gemini_tts, "STATE_PATH", self.root / "tts_state.json"),
            patch.object(gemini_tts.request, "urlopen", return_value=_FakeHTTPResp()),
            patch.dict("sys.modules", {"google": None, "google.genai": None}),
        ):
            gemini_tts.synthesize_wav(
                "Halo dunia",
                out_wav,
                voice="Enzo",
                api_key="test-key-only",
                min_interval_sec=0,
            )
        self.assertTrue(out_wav.exists())
        data = out_wav.read_bytes()
        self.assertTrue(data.startswith(b"RIFF"))
        self.assertIn(b"WAVE", data[:16])

        # Uji Orchestrator Failover otomatis: model 1 kena HTTP 429 -> langsung pindah ke model 2 & tandai cooldown!
        called_models = []

        def fake_call(model_name, key, input_payload, gen_config, timeout=90):
            called_models.append(model_name)
            if model_name == "gemini-3.8-flash-tts":
                raise RuntimeError("Gemini TTS HTTP 429: RESOURCE_EXHAUSTED PerDay quota exceeded")
            return fake_pcm, "audio/L16;rate=24000"

        state_file = self.root / "orch_state.json"
        out_wav_2 = self.root / "gemini_failover_1.wav"
        out_wav_3 = self.root / "gemini_failover_2.wav"
        with (
            patch.object(gemini_tts, "STATE_PATH", state_file),
            patch.object(gemini_tts, "_call_single_model", side_effect=fake_call),
        ):
            _, meta1 = gemini_tts.synthesize_wav(
                "Kalimat satu",
                out_wav_2,
                voice="Puck",
                api_key="test-key-only",
                models=["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"],
                min_interval_sec=0,
                return_meta=True,
            )
            self.assertEqual(meta1["model"], "gemini-3.8-flash-lite-tts")
            self.assertEqual(called_models, ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"])

            # Panggilan berikutnya harus langsung melewati model 1 yg sedang cooldown!
            called_models.clear()
            _, meta2 = gemini_tts.synthesize_wav(
                "Kalimat dua",
                out_wav_3,
                voice="Puck",
                api_key="test-key-only",
                models=["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"],
                min_interval_sec=0,
                return_meta=True,
            )
            self.assertEqual(meta2["model"], "gemini-3.8-flash-lite-tts")
            self.assertEqual(called_models, ["gemini-3.8-flash-lite-tts"])

    def test_cs_niche_tech_audio_voices_and_demo_episode(self):
        from office import cs_demo, gemini_tts

        cs_bible = {"title": "Cara Kerja HTTPS", "genre": "edukasi informatika", "tone": "santai", "premise": "Enkripsi TLS di jaringan internet"}
        self.assertEqual(sound_design.infer_story_bgm_mood(cs_bible), "tech")
        self.assertEqual(
            sound_design.detect_scene_sfx({"action": "Paket data melewati server dan firewall"}, cs_bible),
            "server_hum",
        )
        self.assertEqual(
            sound_design.detect_scene_sfx({"action": "Bimo sedang ngoding di depan monitor laptop"}, cs_bible),
            "keyboard_typing",
        )
        cs_specs = {
            "junior_bimo": {"species": "humanoid", "age": "adult", "is_female": False},
            "senior_nadia": {"species": "humanoid", "age": "adult", "is_female": True},
        }
        self.assertEqual(gemini_tts.voice_for_speaker("junior_bimo", cs_specs), "Puck")
        self.assertEqual(gemini_tts.voice_for_speaker("senior_nadia", cs_specs), "Sulafat")

        vid = cs_demo.seed_cs_https_episode("cs-test-01")
        row = db.get_video(vid)
        self.assertIsNotNone(row)
        self.assertEqual(len(row["scenes"]["scenes"]), 6)


if __name__ == "__main__":
    unittest.main()
