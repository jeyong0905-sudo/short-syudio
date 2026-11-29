import os
import sys
import tempfile
import types
import unittest
from io import BytesIO
from pathlib import Path
from unittest import mock

from PIL import Image

from studio import core, mobile
from studio.auto import frames, pipeline, youtube
from tests.test_auto import ProjectFlowBase, sample_script


class RedactTest(unittest.TestCase):
    def test_secrets_never_in_comments(self):
        env = {"ANTHROPIC_API_KEY": "sk-ant-abcdefghijkl", "HF_KEY": "hfkeyid12345:hfsecret67890"}
        with mock.patch.dict(os.environ, env):
            out = mobile.redact("실패: sk-ant-abcdefghijkl / hfkeyid12345 / hfsecret67890 / 짧은값 ab")
        self.assertNotIn("sk-ant-abcdefghijkl", out)
        self.assertNotIn("hfkeyid12345", out)
        self.assertNotIn("hfsecret67890", out)
        self.assertIn("짧은값 ab", out)


class VisualsChoiceTest(unittest.TestCase):
    def test_choice_respects_keys_and_never_upgrades_to_paid(self):
        none = {"HF_KEY": "", "HF_API_KEY": "", "ANTHROPIC_API_KEY": "", "ANTHROPIC_AUTH_TOKEN": "", "PEXELS_API_KEY": ""}
        with mock.patch.dict(os.environ, {**none, "HF_KEY": "a:b"}):
            self.assertEqual(mobile._visuals("higgsfield"), "ai")  # 예전 이름도 받아 준다
            self.assertEqual(mobile._visuals(""), "gradient")  # 자동은 AI(유료)를 고르지 않는다
        with mock.patch.dict(os.environ, none):
            self.assertEqual(mobile._visuals("ai"), "gradient")

    def test_form_background(self):
        body = "### 주제\n\n주제\n\n### 이야기\n\n이야기입니다 길게\n\n### 배경\n\nAI 그림 (Higgsfield)\n"
        self.assertEqual(mobile.parse_request(body).visuals, "ai")


def fake_higgsfield(final_status, images=None):
    sdk = types.ModuleType("higgsfield_client")
    for name in ("Queued", "InProgress", "Completed", "Failed", "NSFW", "Cancelled"):
        setattr(sdk, name, type(name, (), {}))
    controller = mock.Mock()
    controller.poll_request_status.return_value = iter([sdk.Queued(), getattr(sdk, final_status)()])
    controller.get.return_value = {"images": images or []}
    sdk.submit = mock.Mock(return_value=controller)
    return sdk


def png_bytes():
    buf = BytesIO()
    Image.new("RGB", (600, 1000), (200, 50, 50)).save(buf, "PNG")
    return buf.getvalue()


class HiggsfieldTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "bg.png"

    def tearDown(self):
        self.tmp.cleanup()

    def test_completed_image_is_fitted_to_vertical(self):
        sdk = fake_higgsfield("Completed", [{"url": "https://cdn.example/x.png"}])
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = png_bytes()
        with mock.patch.dict(sys.modules, {"higgsfield_client": sdk}), \
                mock.patch.dict(os.environ, {"HF_KEY": "id:secret"}), \
                mock.patch("urllib.request.urlopen", return_value=resp):
            frames.higgsfield_background("calm lake", self.out)
        self.assertEqual(Image.open(self.out).size, (1080, 1920))
        args = sdk.submit.call_args
        self.assertEqual(args.args[0], frames.HIGGSFIELD_IMAGE_MODEL)
        self.assertEqual(args.kwargs["arguments"]["aspect_ratio"], "9:16")
        self.assertIn("no text", args.kwargs["arguments"]["prompt"])

    def test_nsfw_or_failure_raises(self):
        for status in ("NSFW", "Failed"):
            with mock.patch.dict(sys.modules, {"higgsfield_client": fake_higgsfield(status)}), \
                    mock.patch.dict(os.environ, {"HF_KEY": "id:secret"}):
                with self.assertRaises(RuntimeError):
                    frames.higgsfield_background("x", self.out)

    def test_pipeline_falls_back_to_gradient(self):
        opts = pipeline.Options(visuals="higgsfield", log=lambda *_: None)
        with mock.patch.object(frames, "higgsfield_background", side_effect=RuntimeError("NSFW")):
            pipeline.make_background(opts, "x", "seed", 1, self.out)
        self.assertEqual(Image.open(self.out).size, (1080, 1920))

    def test_cap_reuses_images(self):
        opts = pipeline.Options(visuals="higgsfield", log=lambda *_: None)
        first = self.out.with_name("bg01.png")
        Image.new("RGB", (10, 10)).save(first)
        target = self.out.with_name(f"bg{pipeline.HIGGSFIELD_MAX_IMAGES + 1:02d}.png")
        with mock.patch.object(frames, "higgsfield_background") as hf, mock.patch.dict(os.environ, {"HF_KEY": "a:b"}):
            pipeline.make_background(opts, "x", "seed", pipeline.HIGGSFIELD_MAX_IMAGES + 1, target)
        hf.assert_not_called()
        self.assertEqual(target.read_bytes(), first.read_bytes())


class NoSilentRerenderTest(ProjectFlowBase):
    def test_ai_background_is_not_redrawn_on_upload(self):
        (self.folder / "script.md").write_text(sample_script().to_markdown(), encoding="utf-8")
        meta = core.read_meta(self.folder)
        meta.update(status="approved", approved_script=pipeline.script_hash(self.folder),
                    output=f"exports/{self.folder.name}.mp4", render={"visuals": "higgsfield"})
        core.write_meta(self.folder, meta)
        with mock.patch.object(youtube, "upload") as up, mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": ""}):
            with self.assertRaises(youtube.UploadError):
                youtube.upload_project(self.folder, log=lambda *_: None)
            up.assert_not_called()


if __name__ == "__main__":
    unittest.main()
