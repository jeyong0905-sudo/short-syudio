import shutil
import time
import unittest

from studio import core
from studio.app import server
from tests.test_auto import ProjectFlowBase


def wait(job):
    for _ in range(600):
        if job.state != "running":
            return job
        time.sleep(0.1)
    raise TimeoutError(job.log)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg 필요")
class AppFlowTest(ProjectFlowBase):
    settings = {"tts": "silent"}

    def test_topic_story_length_then_allow(self):
        payload = {"topic": "출근길 5분", "story": "첫 문장입니다. 둘째 문장. 셋째 문장입니다!",
                   "duration": 15, "polish": False}
        job = wait(server.make_video(payload, self.settings))
        self.assertEqual(job.state, "done", job.error)
        detail = job.as_dict()["detail"]
        self.assertEqual(detail["status"], "review")
        self.assertTrue(detail["video"])
        self.assertNotIn("python -m studio", " ".join(job.log))

        # 같은 날 같은 주제도 따로 만들어진다
        again = wait(server.make_video(payload, self.settings))
        self.assertNotEqual(again.project, job.project)

        allowed = wait(server.allow(job.project, {"upload": True}))
        self.assertEqual(allowed.state, "done", allowed.error)
        self.assertTrue(allowed.result.get("upload_skipped"))  # YouTube 미연결
        self.assertEqual(core.read_meta(core.PROJECTS / job.project)["status"], "approved")

    def test_validation(self):
        with self.assertRaises(ValueError):
            server.make_video({"topic": "", "story": "이야기입니다"}, self.settings)
        with self.assertRaises(ValueError):
            server.make_video({"topic": "주제", "story": "짧"}, self.settings)
        with self.assertRaises(ValueError):
            server.project_folder("../etc")

    def test_discard(self):
        server.discard(self.folder.name)
        self.assertFalse(self.folder.exists())


if __name__ == "__main__":
    unittest.main()
