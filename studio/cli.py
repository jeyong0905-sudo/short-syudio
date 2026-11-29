"""명령줄 인터페이스: python -m studio <command>.

흐름: new → (story.md 직접 작성) → draft → (script.md 검토·수정) → render → (영상 확인) → approve → upload
"""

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
    parser = argparse.ArgumentParser(
        prog="studio", description="쇼츠 제작: 내 초안 → 대본 → 검토 → 영상 → 승인 → 업로드")
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="1. 새 쇼츠 만들기 (story.md에 이야기·초안을 쓰세요)")
    new.add_argument("title", help="쇼츠 제목")
    new.add_argument("-d", "--duration", type=int, default=30, help="목표 길이(초)")
    new.add_argument("-p", "--platforms", nargs="+", choices=core.PLATFORMS,
                     default=list(core.PLATFORMS), help="업로드할 플랫폼")

    draft = sub.add_parser("draft", help="2. story.md → 장면별 대본 script.md")
    draft.add_argument("name", help="프로젝트 폴더 이름")
    draft.add_argument("--as-is", action="store_true", help="AI 없이 초안 문단을 그대로 장면으로")
    draft.add_argument("--tone", default="", help="원하는 분위기 (예: 담담하게)")
    draft.add_argument("--overwrite", action="store_true", help="고친 script.md를 덮어씀")

    rend = sub.add_parser("render", help="3. script.md로 영상 만들기 (고칠 때마다 다시 실행)")
    rend.add_argument("name", help="프로젝트 폴더 이름")
    _add_render_options(rend)

    appr = sub.add_parser("approve", help="4. 영상을 확인하고 업로드 승인")
    appr.add_argument("name", help="프로젝트 폴더 이름")

    up = sub.add_parser("upload", help="5. 승인된 영상을 YouTube에 업로드")
    target = up.add_mutually_exclusive_group(required=True)
    target.add_argument("name", nargs="?", help="프로젝트 폴더 이름")
    target.add_argument("--next", action="store_true", help="가장 먼저 승인한 영상 1편")
    up.add_argument("--privacy", choices=("private", "unlisted", "public"), default="private",
                    help="공개 설정 (기본: 비공개)")
    up.add_argument("--publish-at", metavar="시각",
                    help="예약 공개. '18:00'(다음 18시, 한국 시간) 또는 '2026-12-01T18:00+09:00'")

    sub.add_parser("list", help="프로젝트 목록과 상태")

    status = sub.add_parser("status", help="프로젝트 상태 직접 변경")
    status.add_argument("name", help="프로젝트 폴더 이름")
    status.add_argument("status", choices=[s for s in core.STATUSES if s != "approved"])

    ideas = sub.add_parser("ideas", help="주제가 막힐 때 Claude에게 아이디어 받기 (참고용)")
    ideas.add_argument("niche", help="채널 분야")
    ideas.add_argument("-n", "--count", type=int, default=10)

    app = sub.add_parser("app", help="앱 화면으로 쓰기: 주제 → 이야기 → 길이 → 영상 → 허락")
    app.add_argument("--host", default="127.0.0.1",
                     help="0.0.0.0이면 같은 Wi-Fi의 폰에서도 접속 (비밀번호 없음, 집에서만)")
    app.add_argument("--port", type=int, default=8765)
    app.add_argument("--no-browser", action="store_true", help="브라우저 자동으로 열지 않기")
    _add_render_options(app)

    mob = sub.add_parser("mobile", help="(GitHub Actions용) 폰에서 연 이슈·댓글 처리")
    mob.add_argument("event", type=Path, help="GITHUB_EVENT_PATH")

    sub.add_parser("stats", help="올린 영상의 조회수·시청 지속 시간·예상 조회수 모으기")

    sub.add_parser("youtube-auth", help="YouTube 업로드 권한 받기 (브라우저 로그인, 최초 1회)")
    return parser


def _add_render_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--tts", choices=("edge", "silent"), default="edge",
                   help="음성 엔진 (edge: 무료 온라인 TTS, silent: 무음)")
    p.add_argument("--voice", default="ko-KR-SunHiNeural",
                   help="edge 음성 (예: ko-KR-InJoonNeural)")
    p.add_argument("--visuals", choices=("gradient", "pexels", "ai", "higgsfield"), default="gradient",
                   help="배경 (pexels: PEXELS_API_KEY, ai: Higgsfield 또는 Claude 키로 AI 그림)")
    p.add_argument("--music", type=Path, help="배경 음악 파일")


def _render_options(args: argparse.Namespace):
    from studio.auto.pipeline import Options

    return Options(tts=args.tts, voice=args.voice, visuals=args.visuals, music=args.music)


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


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args) or 0
    except ModuleNotFoundError as err:
        print(f"오류: 패키지가 필요합니다 ({err.name}). `pip install -r requirements.txt`", file=sys.stderr)
    except (ValueError, FileExistsError, FileNotFoundError, RuntimeError) as err:
        print(f"오류: {err}", file=sys.stderr)
    return 1


def _run(args: argparse.Namespace) -> int | None:
    if args.command == "new":
        folder = core.create_project(args.title, duration=args.duration,
                                     platforms=tuple(args.platforms))
        print(f"생성됨: {folder.relative_to(core.ROOT)}")
        print(f"{folder.relative_to(core.ROOT)}/story.md에 이야기와 초안을 쓴 뒤: "
              f"python -m studio draft {folder.name}")
    elif args.command == "list":
        projects = core.list_projects()
        if not projects:
            print("아직 프로젝트가 없습니다. `python -m studio new \"제목\"`으로 시작하세요.")
        for folder, meta in projects:
            print(f"[{meta['status']:<9}] {folder.name}  —  {meta['title']}")
    elif args.command == "status":
        meta = core.set_status(args.name, args.status)
        print(f"{args.name}: {meta['status']}")
    elif args.command == "draft":
        from studio.auto.pipeline import draft_project, project_folder

        draft_project(project_folder(args.name), as_is=args.as_is, tone=args.tone,
                      overwrite=args.overwrite)
    elif args.command == "render":
        from studio.auto.pipeline import project_folder, render_project

        render_project(project_folder(args.name), _render_options(args))
    elif args.command == "approve":
        from studio.auto.pipeline import approve, project_folder

        approve(project_folder(args.name))
        print(f"승인됨: {args.name} — 이제 업로드할 수 있습니다.")
    elif args.command == "upload":
        from studio.auto.pipeline import project_folder
        from studio.auto.youtube import next_approved, upload_project

        folder = next_approved() if args.next else project_folder(args.name)
        if folder is None:
            print("승인된 영상이 없습니다. 오늘은 업로드하지 않습니다.")
            return 0
        upload_project(folder, args.privacy, parse_publish_at(args.publish_at))
    elif args.command == "ideas":
        from studio.auto.script import suggest_topics

        print("참고용 아이디어입니다. 마음에 드는 게 있으면 직접 이야기를 붙여 new로 시작하세요.")
        for topic in suggest_topics(args.niche, args.count):
            print(f"  - {topic}")
    elif args.command == "app":
        from studio.app.server import serve

        serve(args.host, args.port, open_browser=not args.no_browser,
              tts=args.tts, voice=args.voice, visuals=args.visuals, music=args.music)
    elif args.command == "mobile":
        from studio.mobile import handle

        print(f"처리: {handle(args.event)}")
    elif args.command == "stats":
        from studio.auto.stats import collect

        print(f"통계 {len(collect())}편 저장: stats/summary.json")
    elif args.command == "youtube-auth":
        from studio.auto.youtube import authorize

        print(f"토큰 저장: {authorize()}")
    return None
