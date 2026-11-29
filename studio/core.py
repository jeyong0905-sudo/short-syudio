"""쇼츠 프로젝트 생성과 상태 관리."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates"
PROJECTS = ROOT / "projects"

STATUSES = ("idea", "script", "shoot", "edit", "review", "approved", "published")
PLATFORMS = ("youtube", "instagram", "tiktok")
TEMPLATE_FILES = ("story.md", "shotlist.md", "upload.md")


def slugify(text: str) -> str:
    """제목을 폴더 이름용 슬러그로 바꾼다 (한글 유지)."""
    slug = re.sub(r"[^\w\s-]", "", text.strip().lower())
    slug = re.sub(r"[\s_-]+", "-", slug).strip("-")
    return slug or "untitled"


def render(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def create_project(
    title: str,
    *,
    duration: int = 30,
    platforms: tuple[str, ...] = PLATFORMS,
    projects_dir: Path | None = None,
    templates_dir: Path | None = None,
    today: date | None = None,
    unique: bool = False,
) -> Path:
    unknown = set(platforms) - set(PLATFORMS)
    if unknown:
        raise ValueError(f"알 수 없는 플랫폼: {', '.join(sorted(unknown))}")

    today = today or date.today()
    projects_dir = projects_dir or PROJECTS
    templates_dir = templates_dir or TEMPLATES
    base = f"{today.isoformat()}-{slugify(title)}"
    folder = projects_dir / base
    n = 2
    while unique and folder.exists():  # 같은 날 같은 주제면 -2, -3 …
        folder = projects_dir / f"{base}-{n}"
        n += 1
    if folder.exists():
        raise FileExistsError(f"이미 있는 프로젝트입니다: {folder.name}")

    (folder / "raw").mkdir(parents=True)
    (folder / "edit").mkdir()

    values = {
        "title": title,
        "duration": str(duration),
        "platforms": ", ".join(platforms),
    }
    for name in TEMPLATE_FILES:
        text = (templates_dir / name).read_text(encoding="utf-8")
        (folder / name).write_text(render(text, values), encoding="utf-8")

    meta = {
        "title": title,
        "created": today.isoformat(),
        "status": STATUSES[0],
        "duration_sec": duration,
        "resolution": "1080x1920",
        "fps": 30,
        "platforms": list(platforms),
        "tags": [],
        "links": {},
    }
    write_meta(folder, meta)
    return folder


def read_meta(folder: Path) -> dict:
    return json.loads((folder / "meta.json").read_text(encoding="utf-8"))


def write_meta(folder: Path, meta: dict) -> None:
    (folder / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def list_projects(projects_dir: Path | None = None) -> list[tuple[Path, dict]]:
    projects_dir = projects_dir or PROJECTS
    if not projects_dir.exists():
        return []
    return [
        (folder, read_meta(folder))
        for folder in sorted(projects_dir.iterdir())
        if (folder / "meta.json").is_file()
    ]


def set_status(name: str, status: str, projects_dir: Path | None = None) -> dict:
    projects_dir = projects_dir or PROJECTS
    if status not in STATUSES:
        raise ValueError(f"상태는 다음 중 하나여야 합니다: {', '.join(STATUSES)}")
    folder = projects_dir / name
    if not (folder / "meta.json").is_file():
        raise FileNotFoundError(f"프로젝트를 찾을 수 없습니다: {name}")
    meta = read_meta(folder)
    meta["status"] = status
    write_meta(folder, meta)
    return meta
