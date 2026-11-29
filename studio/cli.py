"""명령줄 인터페이스: python -m studio <command>."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from studio import core

KST = ZoneInfo("Asia/Seoul")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="studio", description="쇼츠 프로젝트 관리")
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="새 쇼츠 프로젝트 만들기")
    new.add_argument("title", help="쇼츠 제목")
    new.add_argument("-d", "--duration", type=int, default=30, help="목표 길이(초)")
    new.add_argument(
        "-p", "--platforms", nargs="+", choices=core.PLATFORMS,
        default=list(core.PLATFORMS), help="업로드할 플랫폼",
    )

    sub.add_parser("list", help="프로젝트 목록")

    status = sub.add_parser("status", help="프로젝트 상태 변경")
    status.add_argument("name", help="프로젝트 폴더 이름")
    status.add_argument("status", choices=core.STATUSES)

    auto = sub.add_parser("auto", help="주제로 쇼츠 영상 자동 생성")
    auto.add_argument("topic", help="영상 주제")
    auto.add_argument("-d", "--duration", type=int, default=30, help="목표 길이(초)")
    auto.add_argument("--tone", default="친근하고 빠른", help="말투")
    _add_render_options(auto)
    auto.add_argument("--offline", action="store_true",
                      help="Claude API 없이 기본 대본으로 생성 (테스트용)")
    _add_upload_options(auto)

    ideas = sub.add_parser("ideas", help="채널 분야로 주제 추천 → topics.txt에 추가")
    ideas.add_argument("niche", help="채널 분야 (예: \"직장인 재테크\")")
    ideas.add_argument("-n", "--count", type=int, default=10)

    batch = sub.add_parser("batch", help="topics.txt 주제를 차례로 영상 생성(+업로드)")
    batch.add_argument("-n", "--count", type=int, default=1, help="이번에 만들 개수")
    batch.add_argument("-d", "--duration", type=int, default=30)
    batch.add_argument("--tone", default="친근하고 빠른")
    batch.add_argument("--offline", action="store_true")
    batch.add_argument("--refill", metavar="분야",
                       help="대기열이 --min-queue보다 적으면 이 분야로 주제를 추천받아 채움")
    batch.add_argument("--min-queue", type=int, default=5)
    _add_render_options(batch)
    _add_upload_options(batch)

    up = sub.add_parser("upload", help="만들어 둔 영상을 YouTube에 업로드")
    up.add_argument("name", help="프로젝트 폴더 이름")
    _add_upload_options(up, flag=False)

    sub.add_parser("youtube-auth", help="YouTube 업로드 권한 받기 (브라우저 로그인, 최초 1회)")

    rerender = sub.add_parser("render", help="script.json을 고친 뒤 영상 다시 만들기")
    rerender.add_argument("name", help="프로젝트 폴더 이름")
    _add_render_options(rerender)

    return parser


def _add_render_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--tts", choices=("edge", "silent"), default="edge",
                   help="음성 엔진 (edge: 무료 온라인 TTS, silent: 무음)")
    p.add_argument("--voice", default="ko-KR-SunHiNeural",
                   help="edge 음성 (예: ko-KR-InJoonNeural)")
    p.add_argument("--visuals", choices=("gradient", "pexels"), default="gradient",
                   help="배경 (pexels는 PEXELS_API_KEY 필요)")
    p.add_argument("--music", type=Path, help="배경 음악 파일")


def _add_upload_options(p: argparse.ArgumentParser, flag: bool = True) -> None:
    if flag:
        p.add_argument("--upload", action="store_true", help="만든 뒤 YouTube에 업로드")
    p.add_argument("--privacy", choices=("private", "unlisted", "public"), default="private",
                   help="공개 설정 (기본: 비공개)")
    p.add_argument("--publish-at", metavar="시각",
                   help="예약 공개. '18:00'(다음 18시, 한국 시간) 또는 '2026-12-01T18:00+09:00'")


def parse_publish_at(value: str | None, now: datetime | None = None) -> datetime | None:
    if not value:
        return None
    if re.fullmatch(r"\d{1,2}:\d{2}", value):
        now = now or datetime.now(KST)
        hour, minute = map(int, value.split(":"))
        when = now.astimezone(KST).replace(hour=hour, minute=minute, second=0, microsecond=0)
        return when if when > now + timedelta(minutes=15) else when + timedelta(days=1)
    when = datetime.fromisoformat(value)
    return when if when.tzinfo else when.replace(tzinfo=KST)


def _render_options(args: argparse.Namespace):
    from studio.auto.pipeline import Options

    return Options(
        duration=getattr(args, "duration", 30), tone=getattr(args, "tone", ""),
        offline=getattr(args, "offline", False), tts=args.tts, voice=args.voice,
        visuals=args.visuals, music=args.music,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "new":
            folder = core.create_project(
                args.title, duration=args.duration, platforms=tuple(args.platforms)
            )
            print(f"생성됨: {folder.relative_to(core.ROOT)}")
        elif args.command == "list":
            projects = core.list_projects()
            if not projects:
                print("아직 프로젝트가 없습니다. `python -m studio new \"제목\"`으로 시작하세요.")
            for folder, meta in projects:
                print(f"[{meta['status']:<9}] {folder.name}  —  {meta['title']}")
        elif args.command == "status":
            meta = core.set_status(args.name, args.status)
            print(f"{args.name}: {meta['status']}")
        elif args.command == "auto":
            from studio.auto.pipeline import make_short

            folder, _ = make_short(args.topic, _render_options(args))
            if args.upload:
                from studio.auto.youtube import upload_project

                upload_project(folder, args.privacy, parse_publish_at(args.publish_at))
        elif args.command == "ideas":
            from studio.auto import queue
            from studio.auto.script import suggest_topics

            exclude = queue.read_queue() + queue.done_topics()
            added = queue.add_topics(suggest_topics(args.niche, args.count, exclude))
            print(f"topics.txt에 {len(added)}개 추가:")
            for topic in added:
                print(f"  - {topic}")
        elif args.command == "batch":
            return _batch(args)
        elif args.command == "upload":
            from studio.auto.youtube import upload_project

            folder = core.PROJECTS / args.name
            if not (folder / "meta.json").is_file():
                raise FileNotFoundError(f"프로젝트를 찾을 수 없습니다: {args.name}")
            upload_project(folder, args.privacy, parse_publish_at(args.publish_at))
        elif args.command == "youtube-auth":
            from studio.auto.youtube import authorize

            print(f"토큰 저장: {authorize()}")
        elif args.command == "render":
            from studio.auto.pipeline import render_project

            folder = core.PROJECTS / args.name
            if not (folder / "script.json").is_file():
                raise FileNotFoundError(f"script.json이 없습니다: {args.name}")
            render_project(folder, _render_options(args))
    except ModuleNotFoundError as err:
        print(f"오류: 패키지가 필요합니다 ({err.name}). `pip install -r requirements.txt`", file=sys.stderr)
        return 1
    except (ValueError, FileExistsError, FileNotFoundError, RuntimeError) as err:
        print(f"오류: {err}", file=sys.stderr)
        return 1
    return 0


def _batch(args: argparse.Namespace) -> int:
    from studio.auto import queue
    from studio.auto.pipeline import make_short

    if args.refill and len(queue.read_queue()) < args.min_queue:
        from studio.auto.script import suggest_topics

        exclude = queue.read_queue() + queue.done_topics()
        added = queue.add_topics(suggest_topics(args.refill, max(10, args.min_queue * 2), exclude))
        print(f"주제 {len(added)}개를 추천받아 topics.txt에 추가했습니다.")

    topics = queue.read_queue()[: args.count]
    if not topics:
        print("topics.txt에 주제가 없습니다. `python -m studio ideas \"분야\"`로 채우세요.")
        return 1

    publish_at = parse_publish_at(args.publish_at)
    failed = 0
    for i, topic in enumerate(topics, 1):
        print(f"\n[{i}/{len(topics)}] {topic}")
        try:
            folder, video = make_short(topic, _render_options(args))
            result = str(video.relative_to(core.ROOT))
            if args.upload:
                from studio.auto.youtube import upload_project

                result = upload_project(folder, args.privacy, publish_at)
                if publish_at:  # 여러 편이면 하루씩 밀어서 예약
                    publish_at += timedelta(days=1)
            queue.mark_done(topic, result)
        except Exception as err:  # 한 편이 실패해도 나머지는 계속
            failed += 1
            print(f"  실패: {err}", file=sys.stderr)
    print(f"\n완료 {len(topics) - failed}편, 실패 {failed}편")
    return 1 if failed else 0
