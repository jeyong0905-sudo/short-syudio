"""배경 이미지와 자막 이미지(투명 PNG) 생성."""

from __future__ import annotations

import colorsys
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1080, 1920
ROOT = Path(__file__).resolve().parents[2]

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothicExtraBold.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "C:/Windows/Fonts/malgunbd.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def find_font() -> str:
    """STUDIO_FONT → assets/fonts → 시스템 한글 폰트 순서로 찾는다."""
    if os.environ.get("STUDIO_FONT"):
        return os.environ["STUDIO_FONT"]
    for pattern in ("*.ttf", "*.otf", "*.ttc"):
        found = sorted((ROOT / "assets" / "fonts").glob(pattern))
        if found:
            return str(found[0])
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    raise FileNotFoundError(
        "한글 폰트를 찾을 수 없습니다. assets/fonts/에 .ttf를 넣거나 STUDIO_FONT를 설정하세요."
    )


def _palette(seed: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    hue = int(hashlib.md5(seed.encode()).hexdigest()[:4], 16) / 0xFFFF
    top = colorsys.hsv_to_rgb(hue, 0.55, 0.45)
    bottom = colorsys.hsv_to_rgb((hue + 0.12) % 1, 0.75, 0.12)
    to8 = lambda c: tuple(int(v * 255) for v in c)  # noqa: E731
    return to8(top), to8(bottom)


def gradient_background(seed: str, out: Path) -> Path:
    top, bottom = _palette(seed)
    img = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        draw.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    img.save(out)
    return out


def pexels_background(query: str, out: Path) -> Path:
    """Pexels에서 세로 사진을 받아 1080x1920으로 자른다. PEXELS_API_KEY 필요."""
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        raise RuntimeError("PEXELS_API_KEY가 설정되지 않았습니다.")
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(
        {"query": query, "orientation": "portrait", "per_page": 1}
    )
    req = urllib.request.Request(url, headers={"Authorization": key})
    with urllib.request.urlopen(req, timeout=20) as resp:
        photos = json.load(resp).get("photos", [])
    if not photos:
        raise RuntimeError(f"Pexels 검색 결과 없음: {query}")
    with urllib.request.urlopen(photos[0]["src"]["large2x"], timeout=30) as resp:
        img = Image.open(BytesIO(resp.read())).convert("RGB")
    img = ImageOps.fit(img, (W, H), Image.LANCZOS)
    # 자막이 잘 보이도록 살짝 어둡게
    img = Image.blend(img, Image.new("RGB", (W, H)), 0.35)
    img.save(out)
    return out


HIGGSFIELD_IMAGE_MODEL = "bytedance/seedream/v4/text-to-image"
HIGGSFIELD_STYLE = ("vertical 9:16 photo for a short-form video background, cinematic, "
                    "no text, no letters, no watermark, no logos, no real people's faces")


def higgsfield_background(prompt: str, out: Path) -> Path:
    """Higgsfield AI로 장면 배경 그림을 만든다. HF_KEY(API키:시크릿) 필요, 크레딧이 듭니다."""
    import higgsfield_client

    if not (os.environ.get("HF_KEY") or (os.environ.get("HF_API_KEY") and os.environ.get("HF_API_SECRET"))):
        raise RuntimeError("Higgsfield 키(HF_KEY)가 설정되지 않았습니다.")
    controller = higgsfield_client.submit(
        HIGGSFIELD_IMAGE_MODEL,
        arguments={"prompt": f"{prompt}. {HIGGSFIELD_STYLE}", "resolution": "2K", "aspect_ratio": "9:16"},
    )
    last = None
    for last in controller.poll_request_status():
        pass
    if not isinstance(last, higgsfield_client.Completed):
        raise RuntimeError(f"Higgsfield 생성 실패 ({type(last).__name__})")
    images = (controller.get() or {}).get("images") or []
    if not images or not images[0].get("url"):
        raise RuntimeError("Higgsfield 결과에 이미지가 없습니다.")
    url = images[0]["url"]
    if not url.startswith("https://"):
        raise RuntimeError("Higgsfield 결과 주소가 올바르지 않습니다.")
    with urllib.request.urlopen(url, timeout=60) as resp:
        img = Image.open(BytesIO(resp.read(25 * 1024 * 1024))).convert("RGB")
    img = ImageOps.fit(img, (W, H), Image.LANCZOS)
    img = Image.blend(img, Image.new("RGB", (W, H)), 0.30)  # 자막이 잘 보이게
    img.save(out)
    return out


ILLUSTRATION_PROMPT = """\
당신은 세로형 쇼츠 영상의 배경 일러스트레이터입니다. 장면마다 SVG 그림 한 장을 그립니다.

- viewBox="0 0 1080 1920" 세로 화면. 단순한 도형(rect, circle, ellipse, path, polygon)과 그라디언트만 씁니다.
- 글자(text), 이미지(image), 외부 링크, 스크립트, 필터 효과는 쓰지 않습니다.
- 가운데 아래쪽(y 1100~1500)은 자막이 들어가니 너무 복잡하지 않게, 위쪽(y 250~450)에는 키워드 상자가 올라갑니다.
- 장면들이 한 영상처럼 보이도록 색과 그림체를 통일하고, 분위기는 장면 내용에 맞춥니다.
- 실존 인물, 로고, 상표, 유명 캐릭터는 그리지 않습니다.
- 한 장은 4000자 이내로 간결하게.
"""


class _Illustrations(__import__("pydantic").BaseModel):
    svgs: list[str]


_SVG_FORBIDDEN = re.compile(r"<\s*(script|image|foreignObject|use|iframe|style)\b|<!ENTITY|<!DOCTYPE|javascript:", re.I)
_SVG_HREF = re.compile(r"""\s(?:xlink:)?href\s*=\s*(["'])(?!#)[^"']*\1""", re.I)


def sanitize_svg(svg: str) -> str:
    """AI가 만든 SVG에서 외부 접근·스크립트 가능성을 없앤다."""
    svg = svg.strip()
    if not svg.startswith("<svg") or len(svg) > 20000 or _SVG_FORBIDDEN.search(svg):
        raise ValueError("허용되지 않는 SVG")
    return _SVG_HREF.sub("", svg)


def render_svg(svg: str, out: Path) -> Path:
    import cairosvg

    # unsafe=False: 외부 엔티티·외부 파일 금지, 주소는 data: 만 허용 (cairosvg safe_fetch)
    cairosvg.svg2png(bytestring=sanitize_svg(svg).encode("utf-8"), write_to=str(out),
                     output_width=W, output_height=H, unsafe=False)
    img = Image.open(out).convert("RGB")
    Image.blend(img, Image.new("RGB", (W, H)), 0.15).save(out)
    return out


def claude_illustrations(title: str, scenes: list[tuple[str, str]], outs: list[Path]) -> list[Path | None]:
    """Claude가 장면별 SVG 일러스트를 그리고 PNG로 바꾼다. 실패한 장면은 None."""
    from studio.auto.script import _ask_claude

    lines = "\n".join(f"{i}. {narration} (키워드: {query})" for i, (narration, query) in enumerate(scenes, 1))
    request = f"영상 제목: {title}\n장면 {len(scenes)}개에 하나씩, 순서대로 SVG를 그려 주세요.\n\n{lines}"
    result = _ask_claude(ILLUSTRATION_PROMPT, request, _Illustrations)
    made: list[Path | None] = []
    for svg, out in zip(result.svgs + [""] * len(outs), outs):
        try:
            made.append(render_svg(svg, out) if svg else None)
        except Exception:
            made.append(None)
    return made


def wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and font.getlength(trial) > max_width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def caption_chunks(text: str, font_path: str, size: int = 78,
                   max_width: int = 900, max_lines: int = 2) -> list[str]:
    """내레이션을 화면에 한 번에 보여줄 자막 덩어리로 나눈다."""
    font = ImageFont.truetype(font_path, size)
    lines = wrap(text, font, max_width)
    return ["\n".join(lines[i:i + max_lines]) for i in range(0, len(lines), max_lines)] or [""]


def _draw_centered(draw, text, font, y, fill, stroke=0, spacing=18):
    box = draw.multiline_textbbox((0, 0), text, font=font, align="center",
                                  spacing=spacing, stroke_width=stroke)
    x = (W - (box[2] - box[0])) / 2
    draw.multiline_text((x, y), text, font=font, fill=fill, align="center",
                        spacing=spacing, stroke_width=stroke, stroke_fill="black")
    return box[3] - box[1]


def headline_overlay(text: str, font_path: str, out: Path) -> Path:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_path, 110)
    box = draw.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    pad = 36
    x0, y0 = (W - tw) / 2 - pad, 330 - pad
    draw.rounded_rectangle([x0, y0, x0 + tw + 2 * pad, y0 + th + 2 * pad + 14],
                           radius=28, fill=(255, 214, 0, 235))
    draw.text(((W - tw) / 2, 330 - box[1]), text, font=font, fill=(20, 20, 20))
    img.save(out)
    return out


def caption_overlay(text: str, font_path: str, out: Path, size: int = 78) -> Path:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_path, size)
    # 하단 UI(제목, 버튼)에 가리지 않도록 화면 중앙보다 약간 아래
    _draw_centered(draw, text, font, 1180, fill="white", stroke=8)
    img.save(out)
    return out
