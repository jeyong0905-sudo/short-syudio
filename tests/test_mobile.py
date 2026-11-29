import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import core, mobile
from tests.test_auto import ProjectFlowBase

FORM = """### 주제

출근길 5분

### 이야기

매일 지하철에서 5분씩 썼어요. 처음엔 한 줄도 못 썼습니다. 석 달 뒤 노트가 두 권이 됐어요.

### 길이

15초

### Claude가 다듬기

아니요 (내 이야기 그대로)

### 목소리

남성
"""


class FakeGitHub:
    def __init__(self):
        self.comments, self.closed, self.assets = [], [], {}

    def comment(self, issue, body):
        self.comments.append((issue, body))

    def close(self, issue):
        self.closed.append(issue)

    def upload_preview(self, path):
        self.assets[path.name] = path.read_bytes()
        return f"https://example/{path.name}"

    def download_preview(self, name, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.assets[name])


class ParseTest(unittest.TestCase):
    def test_form(self):
        req = mobile.parse_request(FORM)
        self.assertEqual((req.topic, req.duration, req.polish, req.voice),
                         ("출근길 5분", 15, False, "ko-KR-InJoonNeural"))
        self.assertIn("석 달 뒤", req.story)

    def test_form_errors(self):
        with self.assertRaises(ValueError):
            mobile.parse_request("### 주제\n\n_No response_\n\n### 이야기\n\n긴 이야기입니다")
        with self.assertRaises(ValueError):
            mobile.parse_request("### 주제\n\n주제\n\n### 이야기\n\n짧")

    def test_comments(self):
        self.assertEqual(mobile.classify_comment("허락"), ("allow", ""))
        self.assertEqual(mobile.classify_comment("  허락합니다! "), ("allow", ""))
        self.assertEqual(mobile.classify_comment("다시\n첫 줄을 바꿔요"), ("redo", "첫 줄을 바꿔요"))
        self.assertEqual(mobile.classify_comment("다시: 짧게"), ("redo", "짧게"))
        self.assertEqual(mobile.classify_comment("허락하지 마세요")[0], "note")
        self.assertEqual(mobile.classify_comment("마크느낌\n"), ("note", "마크느낌"))
        self.assertEqual(mobile.classify_comment("   ")[0], "none")
        self.assertEqual(mobile.classify_comment("만들기"), ("start", ""))

    def test_detect_issue_without_label(self):
        self.assertTrue(mobile.is_shorts_issue({"body": FORM, "labels": []}))
        self.assertFalse(mobile.is_shorts_issue({"body": "버그 제보", "labels": []}))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg 필요")
class MobileFlowTest(ProjectFlowBase):
    def setUp(self):
        super().setUp()
        self.gh = FakeGitHub()
        silent = mock.patch("studio.auto.tts.synthesize",
                            side_effect=lambda text, out, engine="edge", voice="": __import__(
                                "studio.auto.tts", fromlist=["silent"]).silent(text, out))
        silent.start()
        self.addCleanup(silent.stop)

    def event(self, comment=None, labels=("쇼츠",), body=FORM):
        data = {"issue": {"number": 7, "body": body, "labels": [{"name": l} for l in labels]}}
        if comment is not None:
            data["comment"] = {"body": comment}
        path = self.root / f"event-{len(self.gh.comments)}.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def test_open_redo_allow(self):
        quiet = lambda *_: None  # noqa: E731
        self.assertEqual(mobile.handle(self.event(labels=(), body="그냥 이슈"), self.gh, quiet), "skip")

        self.assertEqual(mobile.handle(self.event(), self.gh, quiet), "make")
        folder = mobile.find_project(7)
        self.assertEqual(core.read_meta(folder)["status"], "review")
        self.assertIn("영상 보기](https://example/issue-7-v1.mp4)", self.gh.comments[-1][1])

        self.assertEqual(mobile.handle(self.event("다시\n아침마다 썼어요. 노트가 세 권이 됐습니다."), self.gh, quiet), "redo")
        self.assertIn("issue-7-v2.mp4", self.gh.comments[-1][1])
        self.assertIn("세 권", (folder / "script.md").read_text(encoding="utf-8"))

        # GitHub Actions처럼 영상 파일이 없는 상태에서 허락 → 미리보기 영상을 받아 승인
        (self.root / core.read_meta(folder)["output"]).unlink()
        self.assertEqual(mobile.handle(self.event("허락"), self.gh, quiet), "allow")
        self.assertEqual(core.read_meta(folder)["status"], "approved")
        self.assertIn("YouTube가 아직 연결되지 않아", self.gh.comments[-1][1])

    def test_start_comment_on_skipped_issue(self):
        quiet = lambda *_: None  # noqa: E731
        self.assertEqual(mobile.handle(self.event("만들기", labels=()), self.gh, quiet), "make")
        self.assertIsNotNone(mobile.find_project(7))
        with self.assertRaises(ValueError):  # 이미 있으면 '다시'로 안내
            mobile.handle(self.event("만들기", labels=()), self.gh, quiet)

    def test_note_comment_before_video_becomes_style(self):
        quiet = lambda *_: None  # noqa: E731
        with mock.patch("studio.auto.pipeline.draft_project", wraps=__import__(
                "studio.auto.pipeline", fromlist=["draft_project"]).draft_project) as draft:
            self.assertEqual(mobile.handle(self.event("마크느낌", labels=()), self.gh, quiet), "make")
        self.assertEqual(draft.call_args.kwargs["tone"], "마크느낌")

    def test_note_after_video_needs_claude_or_uses_it(self):
        quiet = lambda *_: None  # noqa: E731
        mobile.handle(self.event(), self.gh, quiet)
        with self.assertRaises(ValueError):  # 키 없음 → 안내
            mobile.handle(self.event("더 짧게"), self.gh, quiet)
        self.assertIn("Claude 또는 Higgsfield 키", self.gh.comments[-1][1])

        from tests.test_auto import sample_script
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "x"}), \
                mock.patch("studio.auto.script.revise_script", return_value=sample_script()) as rev:
            self.assertEqual(mobile.handle(self.event("더 짧게"), self.gh, quiet), "note")
        self.assertEqual(rev.call_args.args[1], "더 짧게")
        self.assertIn("v2.mp4", self.gh.comments[-1][1])

    def test_error_is_reported_on_issue(self):
        with self.assertRaises(ValueError):
            mobile.handle(self.event("허락"), self.gh, lambda *_: None)
        self.assertIn("만들지 못했어요", self.gh.comments[-1][1])


if __name__ == "__main__":
    unittest.main()
