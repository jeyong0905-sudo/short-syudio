"""폰에서 쓰기: GitHub 이슈를 입력 화면으로, GitHub Actions를 제작 서버로 쓴다.

  이슈 열기(주제·이야기·길이) → 영상 제작 → 미리보기 링크 댓글
  댓글 "허락"          → 승인하고 YouTube 업로드 → 링크 댓글, 이슈 닫기
  댓글 "다시 …"        → 고친 이야기(또는 대본)로 다시 제작
  이슈 닫기            → 그만두기

GitHub Actions(.github/workflows/mobile-shorts.yml)가 `python -m studio mobile <event.json>`을 실행한다.
GitHub 작업(댓글, 미리보기 영상 올리기)은 Actions에 기본으로 있는 `gh` 명령으로 한다.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from studio import core

LABEL = "쇼츠"
RELEASE = "previews"
VOICES = {"여성": "ko-KR-SunHiNeural", "남성": "ko-KR-InJoonNeural"}
BACKGROUNDS = {"기본": "gradient", "사진": "pexels", "AI 그림": "ai"}
SECRET_ENV = ("ANTHROPIC_API_KEY", "HF_KEY", "HF_API_KEY", "HF_API_SECRET", "PEXELS_API_KEY", "GH_TOKEN", "GITHUB_TOKEN")


def redact(text: str) -> str:
    """댓글에 비밀 값이 절대 들어가지 않게 가린다."""
    for name in SECRET_ENV:
        value = os.environ.get(name, "")
        for part in {value, *value.split(":")}:
            if len(part) >= 8:
                text = text.replace(part, "***")
    return text
NO_RESPONSE = "_No response_"


# ── 이슈 내용 읽기 ───────────────────────────────────────────────

@dataclass
class Request:
    topic: str
    story: str
    duration: int = 30
    polish: bool = True
    voice: str = VOICES["여성"]
    tone: str = ""
    visuals: str = ""   # "" = 키에 따라 자동 | gradient | pexels | higgsfield


def parse_form(body: str) -> dict[str, str]:
    """이슈 양식 본문('### 제목' 아래 값)을 {제목: 값}으로."""
    fields: dict[str, str] = {}
    for block in re.split(r"^###\s+", body or "", flags=re.M)[1:]:
        title, _, value = block.partition("\n")
        value = value.strip()
        fields[title.strip()] = "" if value == NO_RESPONSE else value
    return fields


def parse_request(body: str) -> Request:
    f = parse_form(body)
    topic, story = f.get("주제", "").strip(), f.get("이야기", "").strip()
    if not topic:
        raise ValueError("주제가 비어 있습니다.")
    if len(story) < 5:
        raise ValueError("이야기가 너무 짧습니다. 겪은 일이나 하고 싶은 말을 조금 더 적어 주세요.")
    seconds = re.search(r"\d+", f.get("길이", ""))
    duration = min(180, max(10, int(seconds.group()))) if seconds else 30
    polish = not f.get("Claude가 다듬기", "예").startswith("아니")
    voice = VOICES.get(f.get("목소리", "여성").strip(), VOICES["여성"])
    bg = f.get("배경", "").strip()
    visuals = next((v for k, v in BACKGROUNDS.items() if bg.startswith(k)), "")
    return Request(topic, story, duration, polish, voice, f.get("분위기", "").strip(), visuals)


def is_shorts_issue(issue: dict) -> bool:
    """'쇼츠 만들기' 양식으로 연 이슈인지 (라벨 또는 양식 내용으로 판단)."""
    labels = [label["name"] for label in issue.get("labels", [])]
    fields = parse_form(issue.get("body") or "")
    return LABEL in labels or ("주제" in fields and "이야기" in fields)


def marker(kind: str, **data) -> str:
    """앱(app/)이 읽는 숨은 표시. 예: <!-- shorts:preview {"url": …} -->"""
    return f"<!-- shorts:{kind} {json.dumps(data, ensure_ascii=False)} -->"


def classify_comment(body: str) -> tuple[str, str]:
    """댓글 → (명령, 나머지). 명령: allow | start | redo | note(그 밖의 요청) | none"""
    text = (body or "").strip()
    first, _, rest = text.partition("\n")
    head = first.strip().rstrip(".!~ ")
    if head in ("허락", "허락합니다", "허락해", "올려", "올려줘", "승인", "ok", "OK"):
        return "allow", ""
    if head in ("만들기", "만들어", "만들어줘", "시작"):
        return "start", ""
    m = re.match(r"^(다시|수정)\s*:?\s*(.*)$", first.strip())
    if m:
        return "redo", (m.group(2) + "\n" + rest).strip()
    return ("note", text) if text else ("none", "")


# ── GitHub (gh 명령) ─────────────────────────────────────────────

class GitHub:
    """gh CLI 얇은 래퍼. 테스트에서는 가짜로 바꿔 끼운다."""

    def __init__(self, repo: str):
        self.repo = repo

    def _gh(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["gh", *args, "--repo", self.repo], capture_output=True, text=True,
                              check=check)

    def comment(self, issue: int, body: str) -> None:
        self._gh("issue", "comment", str(issue), "--body", body)

    def close(self, issue: int) -> None:
        self._gh("issue", "close", str(issue))

    def upload_preview(self, path: Path) -> str:
        if self._gh("release", "view", RELEASE, check=False).returncode != 0:
            self._gh("release", "create", RELEASE, "--prerelease", "--title", "미리보기 영상",
                     "--notes", "폰에서 확인하는 쇼츠 미리보기 영상입니다. 자동으로 올라갑니다.")
        self._gh("release", "upload", RELEASE, str(path), "--clobber")
        return f"https://github.com/{self.repo}/releases/download/{RELEASE}/{path.name}"

    def download_preview(self, name: str, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        self._gh("release", "download", RELEASE, "--pattern", name, "--output", str(dest), "--clobber")


# ── 동작 ─────────────────────────────────────────────────────────

def _visuals(choice: str = "") -> str:
    """고른 배경. 그 키가 없으면 쓸 수 있는 것으로 (AI 그림 → 사진 → 기본)."""
    from studio.auto.pipeline import painter

    if choice == "higgsfield":  # 예전 이름
        choice = "ai"
    available = {"gradient": True, "pexels": bool(os.environ.get("PEXELS_API_KEY")), "ai": painter() is not None}
    if choice and available.get(choice):
        return choice
    if choice:  # 골랐는데 키가 없으면 기본 배경 (몰래 크레딧을 쓰지 않도록 AI로 바꾸지 않는다)
        return "gradient"
    return "pexels" if available["pexels"] else "gradient"


def find_project(issue: int) -> Path | None:
    for folder, meta in core.list_projects():
        if meta.get("issue") == issue:
            return folder
    return None


def make(issue: int, req: Request, gh: GitHub, log=print) -> Path:
    from studio.auto.pipeline import Options, draft_project, render_project

    from studio.auto.script import writer

    polish = req.polish and writer() is not None
    if req.polish and not polish:
        log("ANTHROPIC_API_KEY가 없어 이야기를 그대로 씁니다.")
    folder = core.create_project(req.topic, duration=req.duration, unique=True)
    meta = core.read_meta(folder)
    meta.update(issue=issue, voice=req.voice, polish=polish, visuals=_visuals(req.visuals))
    if req.visuals and meta["visuals"] != req.visuals:
        log(f"{req.visuals} 배경 키가 없어 기본 배경을 씁니다.")
    if req.polish and not polish:
        meta["notice"] = ("Claude·Higgsfield 키가 둘 다 없어서 다듬지 않고 이야기를 그대로 썼어요. "
                          "영상 길이도 이야기 분량을 따릅니다. 둘 중 하나만 넣어도 다듬기가 됩니다.")
    core.write_meta(folder, meta)
    (folder / "story.md").write_text(
        f"# {req.topic}\n\n> 목표 길이: {req.duration}초\n\n## 이야기\n{req.story}\n", encoding="utf-8")
    draft_project(folder, as_is=not polish, tone=req.tone, log=log)
    render_project(folder, Options(voice=req.voice, visuals=meta["visuals"], log=log))
    preview(folder, issue, gh)
    return folder


def redo(issue: int, text: str, gh: GitHub, log=print, instruction: bool = False) -> Path:
    """다시 만들기.
    - 대본 형식(## 장면)이면 그 대본으로
    - 요청 댓글(instruction)이고 Claude가 있으면 요청대로 대본을 고쳐서
    - 그 밖에는 새 이야기로 다시 쓴다
    """
    from studio.auto.pipeline import Options, draft_project, render_project
    from studio.auto.script import ShortScript, writer

    folder = find_project(issue)
    if folder is None:
        raise ValueError("이 이슈의 영상을 찾지 못했습니다. 새 이슈로 다시 만들어 주세요.")
    meta = core.read_meta(folder)
    if meta["status"] == "published":
        raise ValueError("이미 올린 영상입니다. 새로 만들려면 새 이슈를 열어 주세요.")
    if not text.strip() or (not instruction and len(text.strip()) < 5):
        raise ValueError("'다시' 다음 줄에 고친 이야기나 대본을 적어 주세요.")

    if re.search(r"^##\s*장면", text, flags=re.M):
        ShortScript.from_markdown(text)  # 형식 확인
        (folder / "script.md").write_text(text.strip() + "\n", encoding="utf-8")
    elif instruction and writer() is not None:
        from studio.auto.script import revise_script

        log("요청대로 대본을 고치는 중…")
        story = (folder / "story.md").read_text(encoding="utf-8")
        script = revise_script((folder / "script.md").read_text(encoding="utf-8"), text,
                               story, meta.get("duration_sec", 30))
        (folder / "script.md").write_text(script.to_markdown(), encoding="utf-8")
    elif instruction:
        raise ValueError("요청대로 고치려면 Claude 또는 Higgsfield 키가 필요해요. "
                         "키 없이 고치려면 `다시` 다음 줄에 새 이야기를 적거나, 댓글의 대본을 복사해 고쳐 붙여 주세요.")
    else:
        story = (folder / "story.md").read_text(encoding="utf-8")
        head = story.split("## 이야기")[0]
        (folder / "story.md").write_text(f"{head}## 이야기\n{text.strip()}\n", encoding="utf-8")
        draft_project(folder, as_is=not meta.get("polish", True), overwrite=True, log=log)
    if meta["status"] == "approved":  # 다시 만들면 다시 확인해야 한다
        meta["status"] = "review"
        core.write_meta(folder, meta)
    render_project(folder, Options(voice=meta.get("voice", VOICES["여성"]),
                                   visuals=_visuals(meta.get("visuals", "")), log=log))
    preview(folder, issue, gh)
    return folder


def preview(folder: Path, issue: int, gh: GitHub) -> None:
    from studio.auto.script import ShortScript

    meta = core.read_meta(folder)
    version = int(meta.get("preview_version", 0)) + 1
    video = core.ROOT / meta["output"]
    asset = video.with_name(f"issue-{issue}-v{version}.mp4")
    asset.write_bytes(video.read_bytes())
    url = gh.upload_preview(asset)
    asset.unlink()
    meta.update(preview_version=version, preview_asset=asset.name)
    core.write_meta(folder, meta)

    script_md = (folder / "script.md").read_text(encoding="utf-8")
    script = ShortScript.from_markdown(script_md)
    notes = "\n".join(f"- {n}" for n in [*([meta["notice"]] if meta.get("notice") else []),
                                          *script.review_notes])
    clean = re.sub(r"<!--.*?-->\n*", "", script_md, flags=re.S).split("## 검토 메모")[0].strip()
    gh.comment(issue, marker("preview", version=version, url=url, asset=asset.name,
                             notes=[*([meta["notice"]] if meta.get("notice") else []), *script.review_notes],
                             script=clean, title=script.title) + f"""
## 🎬 영상이 나왔어요 (v{version})

**▶ [영상 보기]({url})**

{('**확인해 주세요**' + chr(10) + notes + chr(10)) if notes else ''}
<details><summary>대본 보기</summary>

```markdown
{clean}
```
</details>

---
- 괜찮으면 **`허락`** 이라고 댓글을 달아 주세요. 그때 YouTube에 올라갑니다.
- 고칠 점은 그냥 댓글로 적어 주세요. 예) `더 짧게`, `첫 문장을 질문으로` (Claude 키 필요)
- 이야기를 새로 쓰려면 **`다시`** 다음 줄에 적고, 대본을 직접 고치려면 위 대본을 복사해 고쳐 붙이세요.
- 그만두려면 이슈를 닫으세요.""")


def allow(issue: int, gh: GitHub, log=print) -> str | None:
    from studio.auto import youtube
    from studio.auto.pipeline import approve

    folder = find_project(issue)
    if folder is None:
        raise ValueError("이 이슈의 영상을 찾지 못했습니다.")
    meta = core.read_meta(folder)
    if meta["status"] == "published":
        link = meta.get("links", {}).get("youtube", "")
        gh.comment(issue, marker("published", youtube=link) + f"\n이미 올렸어요: {link}")
        return None
    video = core.ROOT / meta["output"]
    if not video.is_file():  # 내가 본 미리보기 영상 그대로 올린다
        gh.download_preview(meta["preview_asset"], video)
    if meta["status"] != "approved":
        approve(folder)

    if not youtube.TOKEN.is_file():
        gh.comment(issue, marker("approved") + "\n✅ 허락했어요. YouTube가 아직 연결되지 않아 업로드는 건너뛰었습니다.\n"
                          "저장소 Secrets에 `YOUTUBE_TOKEN`을 넣으면 다음부터 바로 올라갑니다. (docs/youtube.md)")
        return None
    from studio.cli import parse_publish_at

    publish_at = parse_publish_at(os.environ.get("PUBLISH_AT") or None)
    url = youtube.upload_project(folder, os.environ.get("YOUTUBE_PRIVACY", "private"), publish_at, log=log)
    when = f" ({publish_at:%m월 %d일 %H:%M} 공개 예약)" if publish_at else ""
    gh.comment(issue, marker("published", youtube=url, publish_at=publish_at.isoformat() if publish_at else None)
               + f"\n🎉 올렸어요{when}!\n\n{url}\n\n비공개로 올렸다면 YouTube Studio 앱에서 공개로 바꿀 수 있어요.")
    gh.close(issue)
    return url


def handle(event_path: Path, gh: GitHub | None = None, log=print) -> str:
    """GitHub Actions 이벤트 하나를 처리한다. 처리한 동작 이름을 돌려준다."""
    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    issue = event["issue"]
    number = issue["number"]
    gh = gh or GitHub(os.environ["GITHUB_REPOSITORY"])
    if not is_shorts_issue(issue):
        return "skip"
    try:
        if "comment" not in event:  # 이슈 열림
            make(number, parse_request(issue["body"]), gh, log=log)
            return "make"
        action, rest = classify_comment(event["comment"]["body"])
        if action == "none":
            return action
        if action == "allow":
            allow(number, gh, log=log)
            return action
        if find_project(number) is None:
            # 아직 영상이 없는 이슈: 이슈 내용으로 만들고, 댓글은 이야기('다시') 또는 스타일 요청으로
            req = parse_request(issue["body"])
            if action == "redo" and rest.strip():
                req.story = rest.strip()
            elif action == "note":
                req.tone = rest
            make(number, req, gh, log=log)
            return "make"
        if action == "start":
            raise ValueError("이미 만든 영상이 있어요. 고칠 점을 댓글로 적어 주시면 그대로 고쳐서 다시 만들어요.")
        redo(number, rest, gh, log=log, instruction=(action == "note"))
        return action
    except Exception as err:
        why = redact(str(err))[:500]
        gh.comment(number, marker("error", message=why) + f"\n⚠️ 만들지 못했어요: {why}\n\n댓글로 다시 요청하거나, 새 이슈를 열어 주세요.")
        raise
