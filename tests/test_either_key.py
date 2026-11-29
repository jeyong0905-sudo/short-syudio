"""Claude 키와 Higgsfield 키 중 하나만 있어도 대본 다듬기와 AI 그림이 되는지."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from studio import mobile
from studio.auto import frames, pipeline, script
from tests.test_auto import STORY, sample_script

NO_KEYS = {"ANTHROPIC_API_KEY": "", "ANTHROPIC_AUTH_TOKEN": "", "HF_KEY": "", "HF_API_KEY": "", "HF_API_SECRET": ""}
CLAUDE = {**NO_KEYS, "ANTHROPIC_API_KEY": "sk-ant-x"}
HIGGS = {**NO_KEYS, "HF_KEY": "id:secret"}
BOTH = {**NO_KEYS, "ANTHROPIC_API_KEY": "sk-ant-x", "HF_KEY": "id:secret"}


class ProviderChoiceTest(unittest.TestCase):
    def test_matrix(self):
        cases = [(BOTH, "claude", "higgsfield"), (CLAUDE, "claude", "claude"),
                 (HIGGS, "higgsfield", "higgsfield"), (NO_KEYS, None, None)]
        for env, writes, paints in cases:
            with mock.patch.dict(os.environ, env):
                self.assertEqual(script.writer(), writes, env)
                self.assertEqual(pipeline.painter(), paints, env)

    def test_mobile_ai_background_with_either_key(self):
        for env in (CLAUDE, HIGGS):
            with mock.patch.dict(os.environ, env):
                self.assertEqual(mobile._visuals("ai"), "ai")
        with mock.patch.dict(os.environ, NO_KEYS):
            self.assertEqual(mobile._visuals("ai"), "gradient")
        body = "### 주제\n\n주제\n\n### 이야기\n\n이야기입니다 길게\n\n### 배경\n\nAI 그림\n"
        self.assertEqual(mobile.parse_request(body).visuals, "ai")


def fake_hf_agent(text, status="completed", error=None):
    sdk = types.ModuleType("higgsfield_client")
    for name in ("AgentError",):
        setattr(sdk, name, type(name, (Exception,), {}))
    sdk.AgentAccessDeniedError = type("AgentAccessDeniedError", (sdk.AgentError,), {})
    sdk.InsufficientCreditsError = type("InsufficientCreditsError", (sdk.AgentError,), {})
    client = mock.Mock()
    client.agents.sessions.create.return_value = SimpleNamespace(session_id="s1")
    if error:
        client.agents.sessions.run.side_effect = getattr(sdk, error)()
    else:
        client.agents.sessions.run.return_value = SimpleNamespace(status=status, text=text)
    sdk.SyncClient = mock.Mock(return_value=client)
    return sdk, client


class HiggsfieldWriterTest(unittest.TestCase):
    def test_polish_with_higgsfield_only(self):
        expected = sample_script()
        text = "다듬었어요!\n```json\n" + expected.model_dump_json() + "\n```"
        sdk, client = fake_hf_agent(text)
        with mock.patch.dict(sys.modules, {"higgsfield_client": sdk}), mock.patch.dict(os.environ, HIGGS):
            self.assertEqual(script.polish_draft(STORY, 30), expected)
        prompt = client.agents.sessions.run.call_args.args[1]
        self.assertIn("이미지나 영상을 생성하지 마세요", prompt)
        self.assertIn("석 달이 지나니", prompt)

    def test_higgsfield_errors_are_friendly(self):
        for kwargs, needle in (({"error": "AgentAccessDeniedError"}, "Agent API 권한"),
                               ({"text": "", "status": "failed"}, "끝내지 못했"),
                               ({"text": "그냥 글"}, "읽지 못했")):
            sdk, _ = fake_hf_agent(**{"text": "", **kwargs})
            with mock.patch.dict(sys.modules, {"higgsfield_client": sdk}), mock.patch.dict(os.environ, HIGGS):
                with self.assertRaises(script.ScriptError) as ctx:
                    script.polish_draft(STORY)
            self.assertIn(needle, str(ctx.exception))


SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920">'
       '<rect width="1080" height="1920" fill="#203060"/><circle cx="540" cy="700" r="200" fill="#ffcc66"/></svg>')


class ClaudeIllustrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sanitize_blocks_external_and_script(self):
        for bad in ('<svg><script>alert(1)</script></svg>', '<svg><image href="file:///etc/passwd"/></svg>',
                    '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><svg/>', '<div/>'):
            with self.assertRaises(ValueError):
                frames.sanitize_svg(bad)
        cleaned = frames.sanitize_svg('<svg><a href="https://evil.example"><rect/></a><use href="#x"/></svg>'.replace("<use", "<g"))
        self.assertNotIn("evil.example", cleaned)

    def test_render_svg_vertical(self):
        out = frames.render_svg(SVG, self.dir / "a.png")
        self.assertEqual(Image.open(out).size, (1080, 1920))

    def test_claude_only_draws_all_scenes_once(self):
        s = sample_script()
        opts = pipeline.Options(visuals="ai", log=lambda *_: None)
        fake = mock.Mock(return_value=SimpleNamespace(svgs=[SVG, "<svg><script/></svg>"]))
        with mock.patch.dict(os.environ, CLAUDE), mock.patch("studio.auto.script._ask_claude", fake):
            pipeline.prepare_illustrations(opts, s, self.dir)
            first = pipeline.make_background(opts, "q", "seed", 1, self.dir / "bg01.png")
            second = pipeline.make_background(opts, "q", "seed", 2, self.dir / "bg02.png")  # 위험한 SVG → 기본 배경
        fake.assert_called_once()
        self.assertEqual(Image.open(first).getpixel((540, 1800))[:3], Image.open(self.dir / "ai01.png").getpixel((540, 1800))[:3])
        self.assertFalse((self.dir / "ai02.png").exists())
        self.assertEqual(Image.open(second).size, (1080, 1920))


if __name__ == "__main__":
    unittest.main()
