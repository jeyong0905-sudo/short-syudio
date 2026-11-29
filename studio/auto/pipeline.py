"""내 초안 → 대본 → (검토) → 영상. 사람이 검토한 대본만 영상이 된다."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from studio import core
from studio.auto import frames, render, tts
from studio.auto.script import ShortScript, draft_as_is, polish_draft
from studio.auto.tts import DEFAULT_VOICE

PAD = 0.25  # 장면 끝 여유 (초)


@dataclass
class Options:
    tts: str = "edge"              # edge | silent
    voice: str = DEFAULT_VOICE
    visuals: str = "gradient"      # gradient | pexels | ai (higgsfield = ai, 예전 이름)
    music: Path | None = None
    log: Callable[..., None] = field(default=print)


def project_folder(name: str) -> Path:
    folder = core.PROJECTS / name
    if not (folder / "meta.json").is_file():
        raise FileNotFoundError(f"프로젝트를 찾을 수 없습니다: {name}")
    return folder


def draft_project(folder: Path, *, as_is: bool = False, tone: str = "",
                  overwrite: bool = False, log=print) -> Path:
    """story.md(내 이야기·초안)로 script.md를 만든다."""
    story_path = folder / "story.md"
    script_md = folder / "script.md"
    if not story_path.is_file():
        raise FileNotFoundError(f"{story_path.relative_to(core.ROOT)}가 없습니다.")
    if script_md.exists() and not overwrite:
        raise FileExistsError("script.md가 이미 있습니다. 고친 내용을 덮어쓰려면 --overwrite를 붙이세요.")

    meta = core.read_meta(folder)
    story = story_path.read_text(encoding="utf-8")
    if _story_is_empty(story):
        raise ValueError("story.md가 비어 있습니다. 이야기와 초안을 먼저 써 주세요.")

    if as_is:
        script = draft_as_is(_story_body(story), meta["title"])
    else:
        log("Claude가 초안을 장면별로 다듬는 중…")
        script = polish_draft(story, meta.get("duration_sec", 30), tone)

    script_md.write_text(script.to_markdown(), encoding="utf-8")
    meta["status"] = "script"
    core.write_meta(folder, meta)
    log(f"대본: {script_md.relative_to(core.ROOT)}")
    for note in script.review_notes:
        log(f"  검토: {note}")
    log(f"확인하고 고친 뒤: python -m studio render {folder.name}")
    return script_md


def load_script(folder: Path) -> ShortScript:
    script_md = folder / "script.md"
    if not script_md.is_file():
        raise FileNotFoundError(f"script.md가 없습니다. 먼저 `python -m studio draft {folder.name}`")
    return ShortScript.from_markdown(script_md.read_text(encoding="utf-8"))


def render_project(folder: Path, opts: Options | None = None) -> Path:
    """script.md로 영상을 만든다. 대본을 고칠 때마다 다시 실행하면 된다."""
    opts = opts or Options()
    script = load_script(folder)
    script.save(folder / "script.json")  # 렌더링에 쓴 대본 기록
    build = folder / "build"
    build.mkdir(exist_ok=True)
    font = frames.find_font()

    prepare_illustrations(opts, script, build)
    clips = []
    for i, scene in enumerate(script.scenes, 1):
        opts.log(f"장면 {i}/{len(script.scenes)}: 음성 · 화면")
        audio = tts.synthesize(scene.narration, build / f"voice{i:02d}",
                               engine=opts.tts, voice=opts.voice)
        speech = tts.audio_duration(audio)
        duration = speech + PAD

        bg = build / f"bg{i:02d}.png"
        make_background(opts, scene.visual_query, f"{script.title}-{i}", i, bg)

        overlays = []
        if scene.headline:
            overlays.append((frames.headline_overlay(scene.headline, font, build / f"head{i:02d}.png"),
                             0.0, duration))
        chunks = frames.caption_chunks(scene.narration, font)
        total = sum(len(c) for c in chunks) or 1
        t = 0.0
        for j, chunk in enumerate(chunks):
            span = speech * len(chunk) / total
            end = duration if j == len(chunks) - 1 else t + span
            png = frames.caption_overlay(chunk, font, build / f"cap{i:02d}_{j}.png")
            overlays.append((png, t, end))
            t += span

        clips.append(render.scene_clip(bg, audio, overlays, duration,
                                       build / f"scene{i:02d}.mp4", zoom_in=i % 2 == 1))

    opts.log("영상 합치는 중…")
    out = core.ROOT / "exports" / f"{folder.name}.mp4"
    out.parent.mkdir(exist_ok=True)
    render.concat(clips, out, music=opts.music)

    meta = core.read_meta(folder)
    meta.update(title=script.title, tags=script.hashtags, output=str(out.relative_to(core.ROOT)),
                # 다른 컴퓨터(GitHub Actions)에서 같은 설정으로 다시 렌더링하기 위해 기록
                render={"tts": opts.tts, "voice": opts.voice, "visuals": opts.visuals,
                        "music": _relative(opts.music)})
    if meta["status"] == "approved" and meta.get("approved_script") != script_hash(folder):
        opts.log("  승인 후 대본이 바뀌어 승인을 취소했습니다. 영상을 다시 확인하고 approve 하세요.")
        meta["status"] = "review"
    elif meta["status"] not in ("approved", "published"):
        meta["status"] = "review"
    core.write_meta(folder, meta)
    _write_upload(folder, script)
    opts.log(f"완료: {out.relative_to(core.ROOT)} ({tts.audio_duration(out):.1f}초)")
    opts.log(f"영상을 확인했으면: python -m studio approve {folder.name}")
    return out


HIGGSFIELD_MAX_IMAGES = int(os.environ.get("HIGGSFIELD_MAX_IMAGES", "8"))  # 영상 한 편당 크레딧 상한


def painter() -> str | None:
    """AI 그림을 그릴 곳: Higgsfield 키가 있으면 Higgsfield, 없고 Claude 키가 있으면 Claude 일러스트."""
    if os.environ.get("HF_KEY") or (os.environ.get("HF_API_KEY") and os.environ.get("HF_API_SECRET")):
        return "higgsfield"
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return "claude"
    return None


def prepare_illustrations(opts: Options, script: ShortScript, build: Path) -> None:
    """Claude 일러스트는 한 번에 모든 장면을 그려 둔다 (그림체 통일, 요청 1번)."""
    if opts.visuals not in ("ai", "higgsfield") or painter() != "claude":
        return
    opts.log("Claude가 장면 그림을 그리는 중…")
    outs = [build / f"ai{i:02d}.png" for i in range(1, len(script.scenes) + 1)]
    for p in outs:
        p.unlink(missing_ok=True)
    try:
        frames.claude_illustrations(script.title, [(sc.narration, sc.visual_query) for sc in script.scenes], outs)
    except Exception as err:
        opts.log(f"  그림 그리기 실패, 기본 배경 사용: {err}")


def make_background(opts: Options, query: str, seed: str, index: int, out: Path) -> Path:
    """배경 한 장. 사진·AI가 실패하면 그라디언트로 대신한다 (영상 제작은 멈추지 않음)."""
    try:
        if opts.visuals == "pexels":
            return frames.pexels_background(query, out)
        if opts.visuals in ("ai", "higgsfield") and painter() == "claude":
            drawn = out.with_name(f"ai{index:02d}.png")
            if drawn.is_file():
                out.write_bytes(drawn.read_bytes())
                return out
            raise RuntimeError("이 장면 그림이 없습니다")
        if opts.visuals in ("ai", "higgsfield") and painter() == "higgsfield":
            if index > HIGGSFIELD_MAX_IMAGES:  # 상한을 넘으면 앞 그림을 돌려 쓴다
                prev = out.with_name(f"bg{(index - 1) % HIGGSFIELD_MAX_IMAGES + 1:02d}.png")
                out.write_bytes(prev.read_bytes())
                return out
            opts.log(f"  AI 그림 그리는 중 (Higgsfield): {query}")
            return frames.higgsfield_background(query, out)
    except Exception as err:
        opts.log(f"  배경 만들기 실패, 기본 배경 사용: {err}")
    return frames.gradient_background(seed, out)


def _relative(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return str(Path(path).resolve().relative_to(core.ROOT))
    except ValueError:
        return str(path)


def options_from_meta(meta: dict, log=print) -> Options:
    saved = meta.get("render") or {}
    music = saved.get("music")
    music_path = core.ROOT / music if music else None
    if music_path and not music_path.is_file():
        log(f"  배경 음악 {music}이 없어 음악 없이 렌더링합니다. (assets/ 안에 두면 함께 커밋됩니다)")
        music_path = None
    return Options(tts=saved.get("tts", "edge"), voice=saved.get("voice", DEFAULT_VOICE),
                   visuals=saved.get("visuals", "gradient"), music=music_path, log=log)


def script_hash(folder: Path) -> str:
    import hashlib

    return hashlib.sha256((folder / "script.md").read_bytes()).hexdigest()


def approve(folder: Path) -> dict:
    """영상을 직접 확인한 뒤 승인한다. 승인한 대본 그대로일 때만 업로드된다."""
    from datetime import datetime, timezone

    meta = core.read_meta(folder)
    video = core.ROOT / meta.get("output", f"exports/{folder.name}.mp4")
    if meta["status"] != "review" or not video.is_file():
        raise ValueError("먼저 `render`로 영상을 만들고 확인하세요. (상태: " + meta["status"] + ")")
    meta.update(status="approved", approved_script=script_hash(folder),
                approved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    core.write_meta(folder, meta)
    return meta


def _story_body(story: str) -> str:
    """story.md에서 제목·소제목·안내 주석을 뺀 본문."""
    import re

    story = re.sub(r"<!--.*?-->", "", story, flags=re.S)
    return "\n".join(l for l in story.splitlines() if not l.lstrip().startswith(("#", ">")))


def _story_is_empty(story: str) -> bool:
    return not _story_body(story).strip()


def _write_upload(folder: Path, script: ShortScript) -> None:
    tags = " ".join(script.hashtags)
    (folder / "upload.md").write_text(
        f"# 업로드 — {script.title}\n\n"
        f"## YouTube Shorts\n- 제목: {script.title}\n- 설명: {script.description}\n"
        f"- 해시태그: {tags}\n\n"
        f"## Instagram Reels / TikTok\n- 캡션: {script.description}\n\n{tags}\n",
        encoding="utf-8",
    )
