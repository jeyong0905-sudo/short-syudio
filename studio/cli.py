"""명령줄 인터페이스: python -m studio <command>."""

from __future__ import annotations

import argparse
import sys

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

    return parser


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
    except (ValueError, FileExistsError, FileNotFoundError) as err:
        print(f"오류: {err}", file=sys.stderr)
        return 1
    return 0
