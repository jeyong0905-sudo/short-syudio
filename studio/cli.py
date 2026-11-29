"""명령줄 인터페이스: python -m studio <command>."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from studio import core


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

            make_short(args.topic, _render_options(args))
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
