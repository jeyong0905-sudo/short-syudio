"""주제 하나로 쇼츠 영상 한 편을 만드는 전체 흐름."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from studio import core
from studio.auto import frames, render, tts
from studio.auto.tts import DEFAULT_VOICE
from studio.auto.script import ShortScript, generate_with_claude, offline_script

PAD = 0.25  # 장면 끝 여유 (초)


@dataclass
class Options:
    duration: int = 30
    tone: str = "친근하고 빠른"
    offline: bool = False          # Claude 대신 기본 대본 사용
    tts: str = "edge"              # edge | silent
    voice: str = DEFAULT_VOICE
    visuals: str = "gradient"      # gradient | pexels
    music: Path | None = None
    log: callable = print


def make_short(topic: str, opts: Options | None = None) -> tuple[Path, Path]:
    """새 프로젝트를 만들고 영상을 렌더링한다. (프로젝트 폴더, 영상 경로)를 돌려준다."""
    opts = opts or Options()
    folder = core.create_project(topic, duration=opts.duration)
    opts.log(f"프로젝트: {folder.relative_to(core.ROOT)}")

    opts.log("1/4 대본 작성 중…")
    try:
        script = offline_script(topic, opts.duration) if opts.offline else \
            generate_with_claude(topic, opts.duration, opts.tone)
    except Exception:
        shutil.rmtree(folder)  # 대본이 없으면 빈 프로젝트를 남기지 않는다
        raise
    script.save(folder / "script.json")
    (folder / "script.md").write_text(script.to_markdown(), encoding="utf-8")
    _write_upload(folder, script)

    video = render_project(folder, opts)
    meta = core.read_meta(folder)
    meta.update(title=script.title, status="review", tags=script.hashtags,
                output=str(video.relative_to(core.ROOT)))
    core.write_meta(folder, meta)
    return folder, video


def render_project(folder: Path, opts: Options | None = None) -> Path:
    """projects/<이름>/script.json으로 영상을 (다시) 만든다. 대본을 고친 뒤 재렌더링할 때 사용."""
    opts = opts or Options()
    script = ShortScript.load(folder / "script.json")
    build = folder / "build"
    build.mkdir(exist_ok=True)
    font = frames.find_font()

    clips = []
    for i, scene in enumerate(script.scenes, 1):
        opts.log(f"2/4 음성 · 3/4 화면 — 장면 {i}/{len(script.scenes)}")
        audio = tts.synthesize(scene.narration, build / f"voice{i:02d}",
                               engine=opts.tts, voice=opts.voice)
        speech = tts.audio_duration(audio)
        duration = speech + PAD

        bg = build / f"bg{i:02d}.png"
        if opts.visuals == "pexels":
            try:
                frames.pexels_background(scene.visual_query, bg)
            except Exception as err:  # 네트워크·검색 실패 시 그라디언트로 대체
                opts.log(f"  Pexels 실패, 그라디언트 사용: {err}")
                frames.gradient_background(scene.visual_query, bg)
        else:
            frames.gradient_background(f"{script.title}-{i}", bg)

        overlays = [(frames.headline_overlay(scene.headline, font, build / f"head{i:02d}.png"),
                     0.0, duration)]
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

    opts.log("4/4 영상 합치는 중…")
    out = core.ROOT / "exports" / f"{folder.name}.mp4"
    out.parent.mkdir(exist_ok=True)
    render.concat(clips, out, music=opts.music)
    opts.log(f"완료: {out.relative_to(core.ROOT)} ({tts.audio_duration(out):.1f}초)")
    return out


def _write_upload(folder: Path, script: ShortScript) -> None:
    tags = " ".join(script.hashtags)
    (folder / "upload.md").write_text(
        f"# 업로드 — {script.title}\n\n"
        f"## YouTube Shorts\n- 제목: {script.title}\n- 설명: {script.description}\n"
        f"- 해시태그: {tags}\n\n"
        f"## Instagram Reels / TikTok\n- 캡션: {script.description}\n\n{tags}\n",
        encoding="utf-8",
    )
