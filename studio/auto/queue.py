"""topics.txt 주제 대기열: 추천 주제 추가, 일괄 생성, 완료 기록."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from studio import core

QUEUE = core.ROOT / "topics.txt"
DONE = core.ROOT / "topics_done.txt"


def read_queue(path: Path | None = None) -> list[str]:
    path = path or QUEUE
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def done_topics(path: Path | None = None) -> list[str]:
    path = path or DONE
    if not path.is_file():
        return []
    return [line.split("\t")[1] for line in path.read_text(encoding="utf-8").splitlines()
            if line.count("\t") >= 1]


def add_topics(topics: list[str], path: Path | None = None) -> list[str]:
    """중복(대기열·완료 목록)을 빼고 대기열 끝에 추가한다. 추가된 주제를 돌려준다."""
    path = path or QUEUE
    seen = {t.casefold() for t in read_queue(path) + done_topics()}
    new = []
    for topic in topics:
        topic = " ".join(topic.split())
        if topic and topic.casefold() not in seen:
            seen.add(topic.casefold())
            new.append(topic)
    if new:
        with path.open("a", encoding="utf-8") as f:
            f.writelines(f"{t}\n" for t in new)
    return new


def mark_done(topic: str, result: str, queue: Path | None = None, done: Path | None = None) -> None:
    """대기열에서 주제를 빼고 완료 목록에 '날짜<TAB>주제<TAB>결과'로 남긴다."""
    queue, done = queue or QUEUE, done or DONE
    lines = queue.read_text(encoding="utf-8").splitlines()
    removed = False
    kept = []
    for line in lines:
        if not removed and line.strip() == topic:
            removed = True
            continue
        kept.append(line)
    queue.write_text("".join(f"{l}\n" for l in kept), encoding="utf-8")
    with done.open("a", encoding="utf-8") as f:
        f.write(f"{date.today().isoformat()}\t{topic}\t{result}\n")
