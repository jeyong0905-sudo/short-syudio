"""ffmpeg로 장면 클립을 만들고 이어 붙인다."""

from __future__ import annotations

import subprocess
from pathlib import Path

FPS = 30


def run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("ffmpeg 실패:\n" + result.stderr[-2000:])


def scene_clip(background: Path, audio: Path, overlays: list[tuple[Path, float, float]],
               duration: float, out: Path, zoom_in: bool = True) -> Path:
    """배경에 천천히 줌을 주고, (이미지, 시작, 끝) 오버레이와 음성을 합친다."""
    frames = max(1, round(duration * FPS))
    step = 0.10 / frames
    zoom = f"min(1+{step:.6f}*on,1.10)" if zoom_in else f"max(1.10-{step:.6f}*on,1.0)"
    filters = [
        f"[0:v]scale=2160:3840,zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':"
        f"y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={FPS}[v0]"
    ]
    inputs = ["-i", str(background), "-i", str(audio)]
    last = "v0"
    for i, (image, start, end) in enumerate(overlays):
        inputs += ["-i", str(image)]
        tag = f"v{i + 1}"
        filters.append(
            f"[{last}][{i + 2}:v]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'[{tag}]"
        )
        last = tag
    filters.append("[1:a]aresample=44100,aformat=channel_layouts=stereo,apad[a]")
    run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", f"[{last}]", "-map", "[a]",
        "-t", f"{duration:.3f}", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        str(out),
    ])
    return out


def concat(clips: list[Path], out: Path, music: Path | None = None,
           music_volume: float = 0.12) -> Path:
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{c.resolve()}'\n" for c in clips), encoding="utf-8")
    joined = out if music is None else out.with_name(out.stem + ".voice.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c", "copy", "-movflags", "+faststart", str(joined)])
    if music is None:
        return out
    run([
        "ffmpeg", "-y", "-i", str(joined), "-stream_loop", "-1", "-i", str(music),
        "-filter_complex",
        f"[1:a]volume={music_volume}[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(out),
    ])
    joined.unlink()
    return out
