"""올린 쇼츠의 통계: 조회수, 시청 지속 시간, 일별 조회수, 예상 조회수.

- YouTube Data API (youtube.readonly): 조회수·좋아요·댓글, 영상 길이
- YouTube Analytics API (yt-analytics.readonly): 평균 시청 시간·비율, 공유, 일별 조회수
  (분석 데이터는 보통 1~3일 늦게 들어옵니다)

결과는 projects/<이름>/stats.json 과 stats/summary.json (앱이 읽음) 에 저장한다.
예상 조회수는 최근 일별 조회수가 줄어드는 속도로 단순 추정한 값이다.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from studio import core

SUMMARY = core.ROOT / "stats" / "summary.json"
ANALYTICS_METRICS = ("views", "estimatedMinutesWatched", "averageViewDuration",
                     "averageViewPercentage", "likes", "comments", "shares", "subscribersGained")


class StatsError(RuntimeError):
    pass


# ── 계산 (API와 무관, 테스트 가능) ─────────────────────────────────

def iso_duration_seconds(value: str) -> int:
    """'PT1M5S' → 65"""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def project_views(total: int, daily: list[int], days_since: int, targets=(7, 30)) -> dict[str, int | None]:
    """앞으로의 조회수를 추정한다.

    최근 3일 평균 일 조회수가 하루에 q배씩 줄어든다고 보고(쇼츠는 초반에 몰림) 더한다.
    q는 최근 7일의 하루 대비 비율 평균 (0.5~0.97), 자료가 적으면 0.85.
    이미 지난 날짜는 None (실제 값이 있으므로).
    """
    recent = [d for d in daily if d is not None]
    if not recent:
        return {f"d{t}": None for t in targets}
    r = sum(recent[-3:]) / len(recent[-3:])
    ratios = [b / a for a, b in zip(recent[-8:-1], recent[-7:]) if a > 0]
    q = min(0.97, max(0.5, sum(ratios) / len(ratios))) if len(ratios) >= 2 else 0.85
    out: dict[str, int | None] = {}
    for t in targets:
        k = t - days_since
        out[f"d{t}"] = None if k <= 0 else int(round(total + r * q * (1 - q ** k) / (1 - q)))
    return out


def summarize(meta: dict, video: dict, analytics: dict, daily: list[tuple[str, int]], today: date) -> dict:
    published = datetime.fromisoformat(meta.get("published_at") or meta["created"] + "T00:00:00+00:00")
    days_since = max(0, (today - published.date()).days)
    stats = video.get("statistics", {})
    views = int(stats.get("viewCount", analytics.get("views") or 0))
    length = iso_duration_seconds(video.get("contentDetails", {}).get("duration", ""))
    avg = analytics.get("averageViewDuration")
    return {
        "title": meta.get("title", ""),
        "youtube": meta.get("links", {}).get("youtube"),
        "published_at": published.isoformat(),
        "days_since": days_since,
        "views": views,
        "likes": int(stats.get("likeCount", analytics.get("likes") or 0)),
        "comments": int(stats.get("commentCount", analytics.get("comments") or 0)),
        "shares": analytics.get("shares"),
        "subscribers_gained": analytics.get("subscribersGained"),
        "length_sec": length or None,
        "avg_view_sec": round(avg, 1) if avg is not None else None,
        "avg_view_pct": round(analytics["averageViewPercentage"], 1) if analytics.get("averageViewPercentage") is not None else None,
        "watch_minutes": analytics.get("estimatedMinutesWatched"),
        "daily": [{"date": d, "views": v} for d, v in daily],
        "projected": project_views(views, [v for _, v in daily], days_since),
        "analytics": bool(analytics),
    }


# ── YouTube API ──────────────────────────────────────────────────

def _clients():
    from googleapiclient.discovery import build

    from studio.auto.youtube import _credentials

    creds = _credentials()
    return (build("youtube", "v3", credentials=creds, cache_discovery=False),
            build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False))


def _rows(report: dict) -> list[dict]:
    names = [h["name"] for h in report.get("columnHeaders", [])]
    return [dict(zip(names, row)) for row in report.get("rows", []) or []]


def fetch_one(youtube, analytics, video_id: str, since: date, today: date) -> tuple[dict, dict, list[tuple[str, int]], str | None]:
    from googleapiclient.errors import HttpError

    items = youtube.videos().list(part="statistics,contentDetails", id=video_id).execute().get("items", [])
    if not items:
        raise StatsError("YouTube에서 영상을 찾을 수 없습니다 (삭제됐거나 비공개 처리 중).")
    note = None
    totals, daily = {}, []
    try:
        common = dict(ids="channel==MINE", startDate=since.isoformat(), endDate=today.isoformat(),
                      filters=f"video=={video_id}")
        rows = _rows(analytics.reports().query(metrics=",".join(ANALYTICS_METRICS), **common).execute())
        totals = rows[0] if rows else {}
        daily = [(r["day"], int(r["views"])) for r in
                 _rows(analytics.reports().query(metrics="views", dimensions="day", sort="day", **common).execute())]
    except HttpError as err:
        note = ("시청 지속 시간은 YouTube를 다시 연결해야 볼 수 있어요 (분석 권한 추가)."
                if err.resp.status in (401, 403) else f"분석 데이터를 못 가져왔어요 ({err.resp.status}).")
    return items[0], totals, daily, note


def collect(today: date | None = None, log=print) -> list[dict]:
    today = today or datetime.now(timezone.utc).date()
    published = [(f, m) for f, m in core.list_projects() if m.get("status") == "published" and m.get("youtube_id")]
    if not published:
        log("아직 올린 영상이 없습니다.")
        return []
    try:
        youtube, analytics = _clients()
    except Exception as err:
        raise StatsError(f"YouTube에 연결하지 못했습니다: {err}") from err

    from googleapiclient.errors import HttpError

    out = []
    for folder, meta in published:
        since = datetime.fromisoformat(meta.get("published_at") or meta["created"] + "T00:00:00+00:00").date()
        try:
            video, totals, daily, note = fetch_one(youtube, analytics, meta["youtube_id"], since, today)
        except HttpError as err:
            if err.resp.status in (401, 403):
                raise StatsError("YouTube 토큰에 조회 권한이 없어요. YouTube를 다시 연결해 주세요 (docs/youtube.md).") from err
            log(f"  {folder.name}: 실패 ({err.resp.status})")
            continue
        except StatsError as err:
            log(f"  {folder.name}: {err}")
            continue
        item = {"name": folder.name, **summarize(meta, video, totals, daily, today), "note": note}
        (folder / "stats.json").write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        out.append(item)
        log(f"  {meta.get('title')}: 조회 {item['views']:,} · 평균 시청 {item['avg_view_sec'] or '-'}초")

    SUMMARY.parent.mkdir(exist_ok=True)
    SUMMARY.write_text(json.dumps({
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "videos": sorted(out, key=lambda x: x["published_at"], reverse=True),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out
