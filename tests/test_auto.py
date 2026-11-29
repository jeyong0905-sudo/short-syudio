import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from studio import core
from studio.auto import frames, script, tts

STORY = """# 출근길 5분

<!-- 안내 주석 -->

## 이야기
저는 매일 지하철에서 딱 5분만 씁니다.

## 초안
처음엔 한 줄도 못 썼어요.
그래도 그냥 앉아 있었습니다.

석 달이 지나니 노트가 두 권이 됐어요.
"""


def sample_script(**kw):
    data = dict(
        title="출근길 5분",
        scenes=[script.Scene(narration="저는 매일 5분만 씁니다.", headline="5분", visual_query="subway"),
                script.Scene(narration="석 달 뒤 노트가 두 권.", headline="석 달 뒤", visual_query="notebook")],
        description="출근길에 쓰는 습관", hashtags=["#shorts", "#글쓰기"],
        review_notes=["'석 달'이 맞는지 확인"],
    )
    data.update(kw)
    return script.ShortScript(**data)


class ScriptTest(unittest.TestCase):
    def test_markdown_roundtrip(self):
        s = sample_script()
        self.assertEqual(script.ShortScript.from_markdown(s.to_markdown()), s)

    def test_markdown_accepts_user_edits(self):
        md = sample_script().to_markdown().replace("## 장면 2 — 석 달 뒤", "## 장면 — 결과") \
            + "\n## 장면 3 - 마무리\n내일도 씁니다.\n같이 해요.\n"
        parsed = script.ShortScript.from_markdown(md)
        self.assertEqual([s.headline for s in parsed.scenes], ["5분", "결과", "마무리"])
        self.assertEqual(parsed.scenes[2].narration, "내일도 씁니다. 같이 해요.")
        self.assertEqual(parsed.scenes[2].visual_query, "마무리")

    def test_markdown_without_scenes(self):
        with self.assertRaises(ValueError):
            script.ShortScript.from_markdown("# 제목\n\n그냥 글\n")

    def test_as_is_keeps_words(self):
        from studio.auto.pipeline import _story_body

        s = script.draft_as_is(_story_body(STORY), "출근길 5분")
        self.assertEqual([x.narration for x in s.scenes], [
            "저는 매일 지하철에서 딱 5분만 씁니다.",
            "처음엔 한 줄도 못 썼어요. 그래도 그냥 앉아 있었습니다.",
            "석 달이 지나니 노트가 두 권이 됐어요.",
        ])

    def _fake_client(self, response):
        client = mock.MagicMock()
        client.beta.messages.parse.return_value = response
        return client

    def test_polish_sends_draft_and_keeps_rules(self):
        parsed = sample_script()
        client = self._fake_client(SimpleNamespace(stop_reason="end_turn", parsed_output=parsed))
        with mock.patch("anthropic.Anthropic", return_value=client):
            self.assertEqual(script.polish_draft(STORY, 30), parsed)
        kwargs = client.beta.messages.parse.call_args.kwargs
        self.assertEqual(kwargs["model"], "claude-opus-5-5")
        self.assertIn("지어내지", kwargs["system"].replace("만들지 않", "지어내지"))
        self.assertIn("석 달이 지나니", kwargs["messages"][0]["content"])
        self.assertEqual(kwargs["fallbacks"], "default")

    def test_refusal(self):
        client = self._fake_client(SimpleNamespace(stop_reason="refusal", parsed_output=None))
        with mock.patch("anthropic.Anthropic", return_value=client):
            with self.assertRaises(script.ScriptError):
                script.polish_draft(STORY)


class FramesTest(unittest.TestCase):
    def test_caption_chunks_cover_text(self):
        font = frames.find_font()
        text = "오늘은 아침 루틴에 대해 딱 핵심만 알려드릴게요. 끝까지 보세요!"
        chunks = frames.caption_chunks(text, font)
        joined = " ".join(c.replace("\n", " ") for c in chunks)
        self.assertEqual(joined.split(), text.split())
        self.assertTrue(all(c.count("\n") <= 1 for c in chunks))

    def test_silent_tts_length(self):
        text = "열세 글자 정도 되는 문장"
        with tempfile.TemporaryDirectory() as tmp:
            out = tts.silent(text, Path(tmp) / "a")
            self.assertAlmostEqual(tts.audio_duration(out), tts.estimate_duration(text), places=1)


class ProjectFlowBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "exports").mkdir()
        for target, value in ((core, ("ROOT", self.root)), (core, ("PROJECTS", self.root / "projects"))):
            patcher = mock.patch.object(target, *value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.folder = core.create_project("출근길 5분")
        (self.folder / "story.md").write_text(STORY, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()


class DraftTest(ProjectFlowBase):
    def test_empty_story_rejected(self):
        from studio.auto.pipeline import draft_project

        (self.folder / "story.md").write_text("# 제목\n<!-- 안내 -->\n## 초안\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            draft_project(self.folder, as_is=True, log=lambda *_: None)

    def test_draft_does_not_overwrite_edits(self):
        from studio.auto.pipeline import draft_project

        draft_project(self.folder, as_is=True, log=lambda *_: None)
        self.assertEqual(core.read_meta(self.folder)["status"], "script")
        with self.assertRaises(FileExistsError):
            draft_project(self.folder, as_is=True, log=lambda *_: None)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg 필요")
class RenderApproveTest(ProjectFlowBase):
    def test_render_approve_and_edit_resets(self):
        from studio.auto import pipeline

        quiet = pipeline.Options(tts="silent", log=lambda *_: None)
        (self.folder / "script.md").write_text(sample_script().to_markdown(), encoding="utf-8")
        with self.assertRaises(ValueError):  # 렌더링 전에는 승인 불가
            pipeline.approve(self.folder)
        video = pipeline.render_project(self.folder, quiet)
        self.assertTrue(video.is_file())
        self.assertEqual(core.read_meta(self.folder)["status"], "review")
        pipeline.approve(self.folder)
        self.assertEqual(core.read_meta(self.folder)["status"], "approved")

        md = self.folder / "script.md"
        md.write_text(md.read_text(encoding="utf-8").replace("두 권", "세 권"), encoding="utf-8")
        pipeline.render_project(self.folder, quiet)
        self.assertEqual(core.read_meta(self.folder)["status"], "review")

    def test_upload_rerenders_missing_video_with_saved_settings(self):
        from studio.auto import pipeline, youtube

        (self.folder / "script.md").write_text(sample_script().to_markdown(), encoding="utf-8")
        video = pipeline.render_project(self.folder, pipeline.Options(tts="silent", log=lambda *_: None))
        pipeline.approve(self.folder)
        video.unlink()  # GitHub Actions처럼 영상 파일이 없는 상황
        self.assertEqual(core.read_meta(self.folder)["render"]["tts"], "silent")
        with mock.patch.object(youtube, "upload", return_value="v") as up:
            youtube.upload_project(self.folder, log=lambda *_: None)
        self.assertTrue(video.is_file())
        up.assert_called_once()
        self.assertEqual(core.read_meta(self.folder)["status"], "published")


if __name__ == "__main__":
    unittest.main()
