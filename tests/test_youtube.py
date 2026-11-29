import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from studio import cli
from studio import core
from studio.auto import youtube
from tests.test_auto import ProjectFlowBase, sample_script


class PublishAtTest(unittest.TestCase):
    def test_hhmm_is_next_occurrence_in_kst(self):
        now = datetime(2026, 11, 29, 9, 0, tzinfo=cli.KST)
        self.assertEqual(cli.parse_publish_at("18:00", now), datetime(2026, 11, 29, 18, 0, tzinfo=cli.KST))
        self.assertEqual(cli.parse_publish_at("08:00", now), datetime(2026, 11, 30, 8, 0, tzinfo=cli.KST))

    def test_iso_and_naive(self):
        self.assertEqual(cli.parse_publish_at("2026-12-01T18:00").tzinfo, cli.KST)
        self.assertIsNone(cli.parse_publish_at(None))


class BodyTest(unittest.TestCase):
    meta = {"title": "기본 제목", "tags": []}
    script = {"title": "물 마시는 법", "description": "하루 2리터?", "hashtags": ["#건강", "#물"]}

    def test_body(self):
        body = youtube.build_body(self.meta, self.script, "unlisted")
        self.assertEqual(body["snippet"]["title"], "물 마시는 법")
        self.assertIn("#shorts", body["snippet"]["description"])
        self.assertEqual(body["snippet"]["tags"], ["건강", "물", "shorts"])
        self.assertEqual(body["status"]["privacyStatus"], "unlisted")
        self.assertNotIn("publishAt", body["status"])

    def test_scheduled_forces_private_utc(self):
        when = datetime(2026, 12, 1, 18, 0, tzinfo=cli.KST)
        status = youtube.build_body(self.meta, self.script, "public", when)["status"]
        self.assertEqual(status["privacyStatus"], "private")
        self.assertEqual(status["publishAt"], "2026-12-01T09:00:00Z")

    def test_bad_privacy(self):
        with self.assertRaises(ValueError):
            youtube.build_body(self.meta, None, "secret")


class UploadTest(unittest.TestCase):
    def test_upload_returns_id(self):
        request = mock.MagicMock()
        request.next_chunk.side_effect = [(mock.Mock(progress=lambda: 0.5), None), (None, {"id": "abc123"})]
        service = mock.MagicMock()
        service.videos.return_value.insert.return_value = request
        with tempfile.NamedTemporaryFile(suffix=".mp4") as f, \
                mock.patch("googleapiclient.discovery.build", return_value=service), \
                mock.patch.object(youtube, "_credentials"):
            vid = youtube.upload(Path(f.name), {"snippet": {}, "status": {}}, log=lambda *_: None)
        self.assertEqual(vid, "abc123")
        self.assertEqual(service.videos.return_value.insert.call_args.kwargs["part"], "snippet,status")

    def test_missing_token(self):
        with self.assertRaises(youtube.UploadError):
            youtube._credentials(Path("/nonexistent/token.json"))


class UploadGateTest(ProjectFlowBase):
    def _approve(self):
        (self.folder / "script.md").write_text(sample_script().to_markdown(), encoding="utf-8")
        video = self.root / "exports" / f"{self.folder.name}.mp4"
        video.write_bytes(b"fake")
        meta = core.read_meta(self.folder)
        meta.update(status="review", output=str(video.relative_to(self.root)))
        core.write_meta(self.folder, meta)
        from studio.auto.pipeline import approve

        approve(self.folder)

    def test_unapproved_is_refused(self):
        with mock.patch.object(youtube, "upload") as up:
            with self.assertRaises(youtube.UploadError):
                youtube.upload_project(self.folder, log=lambda *_: None)
            up.assert_not_called()

    def test_edited_after_approval_is_refused(self):
        self._approve()
        md = self.folder / "script.md"
        md.write_text(md.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with mock.patch.object(youtube, "upload") as up:
            with self.assertRaises(youtube.UploadError):
                youtube.upload_project(self.folder, log=lambda *_: None)
            up.assert_not_called()

    def test_approved_uploads_once(self):
        self._approve()
        self.assertEqual(youtube.next_approved(), self.folder)
        with mock.patch.object(youtube, "upload", return_value="vid1"):
            url = youtube.upload_project(self.folder, log=lambda *_: None)
        self.assertEqual(url, "https://youtube.com/shorts/vid1")
        self.assertEqual(core.read_meta(self.folder)["status"], "published")
        self.assertIsNone(youtube.next_approved())
        with self.assertRaises(youtube.UploadError):
            youtube.upload_project(self.folder, log=lambda *_: None)


if __name__ == "__main__":
    unittest.main()
