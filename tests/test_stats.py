import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from studio import core
from studio.auto import stats


class MathTest(unittest.TestCase):
    def test_iso_duration(self):
        self.assertEqual(stats.iso_duration_seconds("PT45S"), 45)
        self.assertEqual(stats.iso_duration_seconds("PT1M5S"), 65)
        self.assertEqual(stats.iso_duration_seconds("PT1H"), 3600)
        self.assertEqual(stats.iso_duration_seconds(""), 0)

    def test_projection_decays_and_skips_past(self):
        daily = [1000, 600, 360, 216]  # 하루에 0.6배씩
        p = stats.project_views(2176, daily, days_since=4)
        self.assertGreater(p["d7"], 2176)
        self.assertLess(p["d7"], 2176 + 3 * 600)  # 최근 평균을 그대로 더한 것보다 작다
        self.assertGreaterEqual(p["d30"], p["d7"])
        self.assertIsNone(stats.project_views(5000, daily, days_since=10)["d7"])  # 이미 지남
        self.assertEqual(stats.project_views(0, [], 1), {"d7": None, "d30": None})


def fake_clients(views=1234):
    youtube, analytics = mock.MagicMock(), mock.MagicMock()
    youtube.videos.return_value.list.return_value.execute.return_value = {"items": [{
        "statistics": {"viewCount": str(views), "likeCount": "56", "commentCount": "7"},
        "contentDetails": {"duration": "PT32S"}}]}
    totals = {"columnHeaders": [{"name": n} for n in stats.ANALYTICS_METRICS],
              "rows": [[views, 400, 21.5, 67.2, 56, 7, 3, 2]]}
    daily = {"columnHeaders": [{"name": "day"}, {"name": "views"}],
             "rows": [["2026-11-27", 800], ["2026-11-28", 300], ["2026-11-29", 134]]}
    analytics.reports.return_value.query.return_value.execute.side_effect = [totals, daily]
    return youtube, analytics


class CollectTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        for name, value in (("ROOT", root), ("PROJECTS", root / "projects")):
            p = mock.patch.object(core, name, value); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(stats, "SUMMARY", root / "stats" / "summary.json"); p.start(); self.addCleanup(p.stop)
        self.root = root
        self.folder = core.create_project("중력의 힘", today=date(2026, 11, 27))
        meta = core.read_meta(self.folder)
        meta.update(status="published", youtube_id="abc", published_at="2026-11-27T09:00:00+00:00",
                    links={"youtube": "https://youtube.com/shorts/abc"}, title="중력의 힘")
        core.write_meta(self.folder, meta)

    def tearDown(self):
        self.tmp.cleanup()

    def test_collect_writes_summary_for_app(self):
        with mock.patch.object(stats, "_clients", return_value=fake_clients()):
            out = stats.collect(today=date(2026, 11, 29), log=lambda *_: None)
        self.assertEqual(len(out), 1)
        data = json.loads((self.root / "stats" / "summary.json").read_text(encoding="utf-8"))
        v = data["videos"][0]
        self.assertEqual((v["views"], v["likes"], v["length_sec"], v["avg_view_sec"], v["avg_view_pct"]),
                         (1234, 56, 32, 21.5, 67.2))
        self.assertEqual([d["views"] for d in v["daily"]], [800, 300, 134])
        self.assertEqual(v["days_since"], 2)
        self.assertGreater(v["projected"]["d7"], 1234)
        self.assertTrue((self.folder / "stats.json").is_file())

    def test_missing_analytics_scope_still_gives_views(self):
        from googleapiclient.errors import HttpError

        youtube, analytics = fake_clients()
        analytics.reports.return_value.query.return_value.execute.side_effect = HttpError(
            mock.Mock(status=403), b"insufficient scope")
        with mock.patch.object(stats, "_clients", return_value=(youtube, analytics)):
            out = stats.collect(today=date(2026, 11, 29), log=lambda *_: None)
        self.assertEqual(out[0]["views"], 1234)
        self.assertIsNone(out[0]["avg_view_sec"])
        self.assertIn("다시 연결", out[0]["note"])


if __name__ == "__main__":
    unittest.main()
