import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from studio import cli
from studio.auto import queue, youtube


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.q, self.d = root / "topics.txt", root / "done.txt"
        self.q.write_text("# 주석\n물 마시기\n스트레칭\n", encoding="utf-8")
        patcher = mock.patch.multiple(queue, QUEUE=self.q, DONE=self.d)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_skips_comments(self):
        self.assertEqual(queue.read_queue(self.q), ["물 마시기", "스트레칭"])

    def test_add_dedupes_against_queue_and_done(self):
        queue.mark_done("물 마시기", "url", self.q, self.d)
        added = queue.add_topics(["물 마시기", "스트레칭", " 아침  산책 ", "아침 산책"], self.q)
        self.assertEqual(added, ["아침 산책"])
        self.assertEqual(queue.read_queue(self.q), ["스트레칭", "아침 산책"])
        self.assertEqual(queue.done_topics(self.d), ["물 마시기"])
        self.assertIn("# 주석", self.q.read_text(encoding="utf-8"))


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


if __name__ == "__main__":
    unittest.main()
