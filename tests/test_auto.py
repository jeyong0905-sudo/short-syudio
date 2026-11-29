import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from studio import core
from studio.auto import frames, script, tts


class ScriptTest(unittest.TestCase):
    def test_offline_script_roundtrip(self):
        s = script.offline_script("아침 루틴")
        self.assertGreaterEqual(len(s.scenes), 4)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "script.json"
            s.save(path)
            self.assertEqual(script.ShortScript.load(path), s)
        self.assertIn("## 장면 1", s.to_markdown())

    def _fake_client(self, response):
        client = mock.MagicMock()
        client.beta.messages.parse.return_value = response
        return client

    def test_claude_request_and_result(self):
        parsed = script.offline_script("테스트")
        client = self._fake_client(SimpleNamespace(stop_reason="end_turn", parsed_output=parsed))
        with mock.patch("anthropic.Anthropic", return_value=client):
            self.assertEqual(script.generate_with_claude("테스트", 30), parsed)
        kwargs = client.beta.messages.parse.call_args.kwargs
        self.assertEqual(kwargs["model"], "claude-opus-5-5")
        self.assertIs(kwargs["output_format"], script.ShortScript)
        self.assertEqual(kwargs["fallbacks"], "default")

    def test_claude_refusal(self):
        client = self._fake_client(SimpleNamespace(stop_reason="refusal", parsed_output=None))
        with mock.patch("anthropic.Anthropic", return_value=client):
            with self.assertRaises(script.ScriptError):
                script.generate_with_claude("테스트")


class FramesTest(unittest.TestCase):
    def test_caption_chunks_cover_text(self):
        font = frames.find_font()
        text = "오늘은 아침 루틴에 대해 딱 핵심만 알려드릴게요. 끝까지 보세요!"
        chunks = frames.caption_chunks(text, font)
        joined = " ".join(c.replace("\n", " ") for c in chunks)
        self.assertEqual(joined.split(), text.split())
        self.assertTrue(all(c.count("\n") <= 1 for c in chunks))

    def test_silent_tts_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = tts.silent("열세 글자 정도 되는 문장", Path(tmp) / "a")
            self.assertAlmostEqual(tts.audio_duration(out), tts.estimate_duration("열세 글자 정도 되는 문장"), places=1)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg 필요")
class PipelineTest(unittest.TestCase):
    def test_offline_end_to_end(self):
        from studio.auto import pipeline

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "exports").mkdir()
            with mock.patch.object(core, "ROOT", root), \
                    mock.patch.object(core, "PROJECTS", root / "projects"):
                folder, video = pipeline.make_short(
                    "테스트 주제", pipeline.Options(offline=True, tts="silent", log=lambda *_: None))
            self.assertTrue(video.is_file())
            self.assertGreater(tts.audio_duration(video), 5)
            self.assertEqual(core.read_meta(folder)["status"], "review")


if __name__ == "__main__":
    unittest.main()
