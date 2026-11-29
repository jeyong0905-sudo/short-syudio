"""내레이션 음성 생성."""

from __future__ import annotations

import asyncio
import subprocess
import wave
from pathlib import Path

DEFAULT_VOICE = "ko-KR-SunHiNeural"  # 남성: ko-KR-InJoonNeural
CHARS_PER_SEC = 6.5


def audio_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())


def estimate_duration(text: str) -> float:
    return max(1.5, len(text.replace(" ", "")) / CHARS_PER_SEC)


def silent(text: str, out: Path) -> Path:
    """음성 없이 읽는 시간만큼 무음 파일을 만든다 (오프라인/테스트용)."""
    out = out.with_suffix(".wav")
    rate = 44100
    frames = int(estimate_duration(text) * rate)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * frames)
    return out


def edge(text: str, out: Path, voice: str = DEFAULT_VOICE, rate: str = "+10%") -> Path:
    """Microsoft Edge 온라인 TTS (무료, 키 필요 없음, 인터넷 필요)."""
    import edge_tts

    out = out.with_suffix(".mp3")
    asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(str(out)))
    return out


ENGINES = {"edge": edge, "silent": silent}


def synthesize(text: str, out: Path, engine: str = "edge", voice: str = DEFAULT_VOICE) -> Path:
    if engine == "edge":
        return edge(text, out, voice=voice)
    if engine == "silent":
        return silent(text, out)
    raise ValueError(f"알 수 없는 TTS 엔진: {engine} (가능: {', '.join(ENGINES)})")
