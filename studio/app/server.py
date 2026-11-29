"""브라우저에서 쓰는 쇼츠 제작 앱: python -m studio app

주제 → 이야기 → 길이 → (자동) 대본·영상 → 내가 보고 허락 → 업로드
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import threading
import traceback
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from studio import core

STATIC = Path(__file__).with_name("index.html")
BRAND = core.ROOT / "assets" / "brand"
MANIFEST = {
    "name": "쇼츠 스튜디오", "short_name": "쇼츠 스튜디오", "start_url": "/", "display": "standalone",
    "background_color": "#f6f5f2", "theme_color": "#ff5a36", "lang": "ko",
    "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}],
}
RENDER_LOCK = threading.Lock()  # ffmpeg 렌더링은 한 번에 하나씩


class Job:
    def __init__(self, kind: str):
        self.id = uuid.uuid4().hex[:12]
        self.kind = kind
        self.state = "running"       # running | done | error
        self.log: list[str] = []
        self.project: str | None = None
        self.error: str | None = None
        self.result: dict = {}

    def say(self, *parts) -> None:
        line = " ".join(str(p) for p in parts)
        if "python -m studio" in line or line.startswith("대본: projects/"):
            return  # 명령줄 안내는 앱 화면에 필요 없음
        self.log.append(line.replace("검토: ", "메모: ").strip())

    def as_dict(self) -> dict:
        data = {"id": self.id, "kind": self.kind, "state": self.state, "log": self.log[-30:],
                "error": self.error, "project": self.project, **self.result}
        if self.project:
            data["detail"] = project_detail(self.project)
        return data


JOBS: dict[str, Job] = {}


def run_job(job: Job, work) -> Job:
    def target():
        try:
            work(job)
            job.state = "done"
        except Exception as err:  # 앱 화면에 그대로 보여준다
            job.state = "error"
            job.error = str(err) or err.__class__.__name__
            traceback.print_exc()

    JOBS[job.id] = job
    threading.Thread(target=target, daemon=True).start()
    return job


# ── 프로젝트 정보 ────────────────────────────────────────────────

def project_folder(name: str) -> Path:
    if not re.fullmatch(r"[^/\\\\.][^/\\\\]*", name or ""):
        raise ValueError("잘못된 프로젝트 이름")
    folder = core.PROJECTS / name
    if not (folder / "meta.json").is_file():
        raise FileNotFoundError(f"프로젝트를 찾을 수 없습니다: {name}")
    return folder


def project_detail(name: str) -> dict:
    from studio.auto.script import ShortScript

    folder = project_folder(name)
    meta = core.read_meta(folder)
    script_md = folder / "script.md"
    notes: list[str] = []
    text = ""
    if script_md.is_file():
        text = script_md.read_text(encoding="utf-8")
        try:
            notes = ShortScript.from_markdown(text).review_notes
        except ValueError:
            pass
    video = core.ROOT / meta.get("output", f"exports/{name}.mp4")
    return {
        "name": name, "title": meta["title"], "status": meta["status"],
        "duration": meta.get("duration_sec"), "script_md": text, "notes": notes,
        "video": f"/video/{name}.mp4?v={int(video.stat().st_mtime)}" if video.is_file() else None,
        "youtube": meta.get("links", {}).get("youtube"),
    }


def capabilities() -> dict:
    from studio.auto import youtube

    return {
        "claude": bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                       or (Path.home() / ".config" / "anthropic").exists()),
        "youtube": youtube.TOKEN.is_file(),
    }


# ── 작업 ─────────────────────────────────────────────────────────

def make_video(payload: dict, settings: dict) -> Job:
    """주제 + 이야기 + 길이로 프로젝트를 만들고 대본·영상까지."""
    from studio.auto.pipeline import Options, draft_project, render_project

    topic = (payload.get("topic") or "").strip()
    story = (payload.get("story") or "").strip()
    duration = int(payload.get("duration") or 30)
    polish = bool(payload.get("polish", True))
    if not topic:
        raise ValueError("주제를 적어 주세요.")
    if len(story) < 5:
        raise ValueError("이야기를 조금 더 들려주세요.")
    if not 10 <= duration <= 180:
        raise ValueError("길이는 10~180초 사이로 정해 주세요.")

    def work(job: Job):
        folder = core.create_project(topic, duration=duration, unique=True)
        job.project = folder.name
        (folder / "story.md").write_text(
            f"# {topic}\n\n> 목표 길이: {duration}초\n\n## 이야기\n{story}\n", encoding="utf-8")
        job.say("대본 만드는 중…" if polish else "이야기를 장면으로 나누는 중…")
        draft_project(folder, as_is=not polish, tone=payload.get("tone", ""), log=job.say)
        with RENDER_LOCK:
            render_project(folder, Options(log=job.say, **settings))

    return run_job(Job("make"), work)


def rerender(name: str, script_md: str, settings: dict) -> Job:
    from studio.auto.pipeline import Options, render_project
    from studio.auto.script import ShortScript

    folder = project_folder(name)
    if script_md:
        ShortScript.from_markdown(script_md)  # 형식 확인 (틀리면 바로 오류)
        (folder / "script.md").write_text(script_md, encoding="utf-8")

    def work(job: Job):
        job.project = name
        with RENDER_LOCK:
            render_project(folder, Options(log=job.say, **settings))

    return run_job(Job("render"), work)


def allow(name: str, payload: dict) -> Job:
    """내가 허락: 승인하고, YouTube가 연결돼 있으면 바로 업로드."""
    from studio.auto import youtube
    from studio.auto.pipeline import approve

    folder = project_folder(name)

    def work(job: Job):
        job.project = name
        if core.read_meta(folder)["status"] != "approved":
            approve(folder)
            job.say("허락했습니다.")
        if not payload.get("upload", True):
            return
        if not youtube.TOKEN.is_file():
            job.result["upload_skipped"] = True
            job.say("YouTube가 아직 연결되지 않아 업로드는 건너뛰었습니다. (docs/youtube.md)")
            return
        from studio.cli import parse_publish_at

        url = youtube.upload_project(folder, payload.get("privacy", "private"),
                                     parse_publish_at(payload.get("publish_at") or None), log=job.say)
        job.result["youtube"] = url

    return run_job(Job("allow"), work)


def discard(name: str) -> None:
    import shutil

    folder = project_folder(name)
    if core.read_meta(folder)["status"] == "published":
        raise ValueError("이미 올린 영상은 여기서 지울 수 없습니다.")
    video = core.ROOT / "exports" / f"{name}.mp4"
    video.unlink(missing_ok=True)
    shutil.rmtree(folder)


# ── HTTP ─────────────────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):
    settings: dict = {}

    def log_message(self, fmt, *args):  # 요청 로그는 조용히
        pass

    def _json(self, data, status=HTTPStatus.OK):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}") if length else {}

    def _guard(self, fn):
        try:
            fn()
        except (ValueError, FileNotFoundError, FileExistsError) as err:
            self._json({"error": str(err)}, HTTPStatus.BAD_REQUEST)
        except Exception as err:
            traceback.print_exc()
            self._json({"error": str(err)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_GET(self):
        path = unquote(self.path.split("?")[0])
        if path in ("/", "/index.html"):
            return self._file(STATIC, "text/html; charset=utf-8")
        if path == "/manifest.webmanifest":
            body = json.dumps(MANIFEST, ensure_ascii=False).encode()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/manifest+json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        if path in ("/icon.png", "/favicon.ico", "/apple-touch-icon.png"):
            name = {"/icon.png": "app-icon.png", "/favicon.ico": "app-icon.ico",
                    "/apple-touch-icon.png": "app-icon-180.png"}[path]
            return self._file(BRAND / name)
        if path == "/api/status":
            return self._guard(lambda: self._json(capabilities()))
        if path == "/api/projects":
            return self._guard(lambda: self._json(
                [project_detail(f.name) for f, _ in reversed(core.list_projects())]))
        m = re.fullmatch(r"/api/projects/([^/]+)", path)
        if m:
            return self._guard(lambda: self._json(project_detail(m.group(1))))
        m = re.fullmatch(r"/api/jobs/(\w+)", path)
        if m:
            job = JOBS.get(m.group(1))
            return self._json(job.as_dict()) if job else self._json({"error": "없는 작업"}, HTTPStatus.NOT_FOUND)
        m = re.fullmatch(r"/video/([^/]+)\.mp4", path)
        if m:
            return self._guard(lambda: self._file(
                core.ROOT / "exports" / f"{project_folder(m.group(1)).name}.mp4", "video/mp4"))
        self._json({"error": "없는 주소"}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        path = unquote(self.path.split("?")[0])
        s = self.settings
        if path == "/api/make":
            return self._guard(lambda: self._json(make_video(self._body(), s).as_dict()))
        m = re.fullmatch(r"/api/projects/([^/]+)/(render|allow|discard)", path)
        if not m:
            return self._json({"error": "없는 주소"}, HTTPStatus.NOT_FOUND)
        name, action = m.groups()
        if action == "render":
            return self._guard(lambda: self._json(rerender(name, self._body().get("script_md", ""), s).as_dict()))
        if action == "allow":
            return self._guard(lambda: self._json(allow(name, self._body()).as_dict()))
        return self._guard(lambda: (discard(name), self._json({"ok": True})))

    def _file(self, path: Path, content_type: str | None = None):
        if not path.is_file():
            return self._json({"error": "파일 없음"}, HTTPStatus.NOT_FOUND)
        size = path.stat().st_size
        start, end = 0, size - 1
        rng = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if rng and (rng.group(1) or rng.group(2)):  # 동영상 탐색(특히 iPhone Safari)용
            if rng.group(1):
                start = int(rng.group(1))
                end = int(rng.group(2)) if rng.group(2) else end
            else:
                start = size - int(rng.group(2))
            end = min(end, size - 1)
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with path.open("rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(1 << 16, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


def serve(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True, **settings) -> None:
    Handler.settings = settings
    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}"
    print(f"쇼츠 스튜디오 앱: {url}  (끄려면 Ctrl+C)")
    if host == "0.0.0.0":
        print("같은 Wi-Fi의 폰에서: http://<이 컴퓨터의 IP>:%d  — 비밀번호가 없으니 집 네트워크에서만 쓰세요." % port)
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n종료합니다.")
