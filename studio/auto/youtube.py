"""YouTube Data API v3로 쇼츠 업로드."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from studio import core

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",        # 업로드
    "https://www.googleapis.com/auth/youtube.readonly",      # 조회수·좋아요 읽기
    "https://www.googleapis.com/auth/yt-analytics.readonly", # 시청 지속 시간 등 분석
]
SECRETS = core.ROOT / ".secrets"
CLIENT_SECRET = Path(os.environ.get("YOUTUBE_CLIENT_SECRET_FILE", SECRETS / "client_secret.json"))
TOKEN = Path(os.environ.get("YOUTUBE_TOKEN_FILE", SECRETS / "youtube_token.json"))
PRIVACY = ("private", "unlisted", "public")
CATEGORY_PEOPLE_BLOGS = "22"


class UploadError(RuntimeError):
    pass


def authorize(client_secret: Path = CLIENT_SECRET, token: Path = TOKEN) -> Path:
    """브라우저로 한 번 로그인해 업로드 권한 토큰을 저장한다 (내 컴퓨터에서 실행)."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not client_secret.is_file():
        raise UploadError(
            f"{client_secret}가 없습니다. Google Cloud 콘솔에서 OAuth 클라이언트(데스크톱 앱) "
            "JSON을 받아 이 경로에 저장하세요. 자세한 방법: docs/youtube.md"
        )
    creds = InstalledAppFlow.from_client_secrets_file(str(client_secret), SCOPES).run_local_server(port=0)
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text(creds.to_json(), encoding="utf-8")
    return token


def _credentials(token: Path = TOKEN):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    if not token.is_file():
        raise UploadError("YouTube 토큰이 없습니다. 먼저 `python -m studio youtube-auth`를 실행하세요.")
    # 토큰 파일에 적힌 권한 그대로 쓴다 (예전 업로드 전용 토큰도 업로드는 계속 됨)
    creds = Credentials.from_authorized_user_file(str(token))
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token.write_text(creds.to_json(), encoding="utf-8")
        else:
            raise UploadError("YouTube 토큰이 만료되었습니다. `python -m studio youtube-auth`를 다시 실행하세요.")
    return creds


def build_body(meta: dict, script: dict | None, privacy: str = "private",
               publish_at: datetime | None = None, synthetic: bool = True) -> dict:
    if privacy not in PRIVACY:
        raise ValueError(f"공개 설정은 {', '.join(PRIVACY)} 중 하나여야 합니다.")
    script = script or {}
    title = (script.get("title") or meta["title"]).strip()
    tags = script.get("hashtags") or meta.get("tags") or []
    if "#shorts" not in [t.lower() for t in tags]:
        tags = [*tags, "#shorts"]
    description = f"{script.get('description', '')}\n\n{' '.join(tags)}".strip()
    status = {
        "privacyStatus": privacy,
        "selfDeclaredMadeForKids": False,
        # AI 음성·대본으로 만든 영상임을 표시 (YouTube 합성 콘텐츠 고지)
        "containsSyntheticMedia": synthetic,
    }
    if publish_at:
        status["privacyStatus"] = "private"  # 예약 공개는 비공개 상태로 올려야 한다
        status["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": [t.lstrip("#") for t in tags][:15],
            "categoryId": CATEGORY_PEOPLE_BLOGS,
            "defaultLanguage": "ko",
        },
        "status": status,
    }


def upload(video: Path, body: dict, log=print) -> str:
    """영상을 올리고 video id를 돌려준다."""
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    youtube = build("youtube", "v3", credentials=_credentials(), cache_discovery=False)
    request = youtube.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True),
    )
    response = None
    try:
        while response is None:
            progress, response = request.next_chunk()
            if progress:
                log(f"  업로드 {int(progress.progress() * 100)}%")
    except HttpError as err:
        reason = err.reason or str(err)
        if err.resp.status == 403 and "quota" in reason.lower():
            reason = "오늘 YouTube API 할당량을 다 썼습니다 (업로드 1회 = 1,600 / 하루 10,000)."
        raise UploadError(f"YouTube 업로드 실패 ({err.resp.status}): {reason}") from err
    return response["id"]


def upload_project(folder: Path, privacy: str = "private", publish_at: datetime | None = None,
                   log=print) -> str:
    """승인된 프로젝트만 올린다. 승인 후 대본이 바뀌었으면 거부한다."""
    import json

    from studio.auto.pipeline import options_from_meta, render_project, script_hash

    meta = core.read_meta(folder)
    if meta["status"] == "published":
        raise UploadError(f"이미 업로드했습니다: {meta.get('links', {}).get('youtube', '')}")
    if meta["status"] != "approved":
        raise UploadError(
            f"아직 승인되지 않았습니다 (상태: {meta['status']}). 영상을 확인한 뒤 "
            f"`python -m studio approve {folder.name}`을 실행하세요."
        )
    if meta.get("approved_script") != script_hash(folder):
        raise UploadError("승인한 뒤 script.md가 바뀌었습니다. 다시 render → 확인 → approve 하세요.")

    video = core.ROOT / meta.get("output", f"exports/{folder.name}.mp4")
    if not video.is_file() and meta.get("preview_asset") and os.environ.get("GITHUB_REPOSITORY"):
        # 폰에서 만든 영상: 내가 확인한 미리보기 파일을 그대로 받는다
        from studio.mobile import GitHub

        log("확인한 미리보기 영상을 받는 중…")
        GitHub(os.environ["GITHUB_REPOSITORY"]).download_preview(meta["preview_asset"], video)
    if not video.is_file():
        visuals = (meta.get("render") or {}).get("visuals", "gradient")
        if visuals != "gradient":  # 사진·AI 배경은 다시 그리면 내가 본 것과 달라진다
            raise UploadError("확인한 영상 파일이 없습니다. 사진·AI 배경은 다시 만들면 달라지므로 "
                              "이 컴퓨터에서 다시 render → 확인 → approve 해 주세요.")
        log("영상 파일이 없어 승인된 대본과 같은 설정으로 다시 렌더링합니다.")
        video = render_project(folder, options_from_meta(meta, log))
    script_path = folder / "script.json"
    script = json.loads(script_path.read_text(encoding="utf-8")) if script_path.is_file() else None

    log(f"YouTube 업로드: {video.name} ({privacy}{', 예약 ' + publish_at.isoformat() if publish_at else ''})")
    video_id = upload(video, build_body(meta, script, privacy, publish_at), log=log)
    url = f"https://youtube.com/shorts/{video_id}"
    meta = core.read_meta(folder)
    meta["links"] = {**meta.get("links", {}), "youtube": url}
    meta["status"] = "published"
    meta["youtube_id"] = video_id
    meta["published_at"] = (publish_at or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    core.write_meta(folder, meta)
    log(f"완료: {url}")
    return url


def next_approved() -> Path | None:
    """승인된 것 중 가장 먼저 승인한 프로젝트."""
    approved = [(m.get("approved_at", ""), f) for f, m in core.list_projects()
                if m["status"] == "approved"]
    return min(approved)[1] if approved else None
