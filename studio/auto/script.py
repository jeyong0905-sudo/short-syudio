"""대본: 내가 쓴 이야기·초안(story.md)을 장면별 쇼츠 대본(script.md)으로 만든다."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import BaseModel, Field

MODEL = "claude-opus-5-5"

POLISH_PROMPT = """\
당신은 쇼츠 편집 작가입니다. 크리에이터가 직접 쓴 이야기와 초안을 세로형 쇼츠 대본으로 다듬습니다.
이 영상의 주인은 크리에이터입니다. 당신은 받아 적고 다듬는 역할만 합니다.

반드시 지킬 것:
- 크리에이터의 경험, 의견, 표현, 말투를 그대로 살립니다. 1인칭 이야기는 1인칭으로 둡니다.
- 초안에 없는 경험이나 의견을 지어내지 않습니다. 크리에이터가 겪지 않은 일을 겪은 것처럼 쓰지 않습니다.
- 초안이 "~를 보여주는 영상"처럼 짧은 요청뿐이면, 널리 알려진 일반 상식 범위에서 내용을 채웁니다.
  확실하지 않은 숫자·통계는 쓰지 않고, 채워 넣은 내용은 모두 review_notes에 "추가한 내용: …"으로 적어 확인받습니다.
- 초안의 핵심 문장은 가능한 한 원문 그대로 씁니다. 바꾼 곳은 review_notes에 적습니다.
- 재테크·건강·의료·법률 내용이 있으면 단정하지 말고 개인 경험으로 표현하며, review_notes에 확인이 필요하다고 적습니다.

다듬는 방법:
- 첫 장면은 1~3초 안에 시선을 끄는 훅으로, 초안 속 가장 흥미로운 순간이나 말을 앞으로 가져옵니다.
- 장면마다 내레이션은 1~2문장, 소리 내어 읽기 편하게 씁니다.
- 마지막 장면은 크리에이터 말투로 된 짧은 마무리입니다.
- headline은 화면 상단 2~8글자 키워드, visual_query는 배경 사진 검색용 짧은 영어 키워드입니다.
- 한국어 내레이션은 1초에 약 6~7글자로 읽힌다고 보고 목표 길이에 맞춥니다.
"""


class Scene(BaseModel):
    narration: str = Field(description="내레이션 (음성으로 읽히고 자막으로도 표시됨)")
    headline: str = Field(description="화면 상단 키워드, 2~8글자")
    visual_query: str = Field(description="배경 이미지 검색용 영어 키워드")


class ShortScript(BaseModel):
    title: str = Field(description="영상 제목, 40자 이내")
    scenes: list[Scene] = Field(description="장면 목록. 첫 장면은 훅, 마지막은 마무리")
    description: str = Field(description="업로드용 설명 1~2문장")
    hashtags: list[str] = Field(description="# 포함 해시태그 3~8개")
    review_notes: list[str] = Field(
        default_factory=list,
        description="크리에이터가 검토할 것: 바꾼 표현, 확인이 필요한 내용, 빠진 정보에 대한 질문",
    )

    def save(self, path: Path) -> None:
        path.write_text(
            json.dumps(self.model_dump(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: Path) -> "ShortScript":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def to_markdown(self) -> str:
        lines = [
            f"# {self.title}",
            "",
            "<!-- 자유롭게 고치세요. 장면 추가·삭제·순서 변경도 됩니다.",
            "     '## 장면 N — 키워드' 제목 줄과 '_화면: 영어 키워드_' 줄 형식만 지켜 주세요.",
            "     다 고쳤으면: python -m studio render <폴더이름> -->",
            "",
        ]
        for i, scene in enumerate(self.scenes, 1):
            lines += [f"## 장면 {i} — {scene.headline}", scene.narration,
                      f"_화면: {scene.visual_query}_", ""]
        lines += ["## 설명", self.description, "", " ".join(self.hashtags), ""]
        if self.review_notes:
            lines += ["## 검토 메모 (영상에는 안 들어갑니다)",
                      *[f"- {n}" for n in self.review_notes], ""]
        return "\n".join(lines)

    @classmethod
    def from_markdown(cls, text: str) -> "ShortScript":
        """script.md(사람이 고친 대본)를 읽는다."""
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        title, scenes, description, hashtags, notes = "", [], "", [], []
        section, body = None, []

        def flush():
            nonlocal description, hashtags
            if section is None:
                return
            kind, headline = section
            content = [l.strip() for l in body if l.strip()]
            if kind == "scene":
                visual = next((re.sub(r"^_?화면:\s*|_$", "", l) for l in content
                               if re.match(r"^_?화면:", l)), "")
                narration = " ".join(l for l in content if not re.match(r"^_?화면:", l))
                if narration:
                    scenes.append(Scene(narration=narration, headline=headline,
                                        visual_query=visual.strip() or headline))
            elif kind == "desc":
                tags = [l for l in content if l.startswith("#")]
                hashtags = [t for l in tags for t in l.split() if t.startswith("#")]
                description = " ".join(l for l in content if not l.startswith("#"))
            elif kind == "notes":
                notes.extend(l.lstrip("- ").strip() for l in content)

        for line in text.splitlines():
            if line.startswith("# ") and not title:
                title = line[2:].strip()
                continue
            m = re.match(r"^##\s+(.*)$", line)
            if m:
                flush()
                heading, body = m.group(1).strip(), []
                sm = re.match(r"^장면\s*\d*\s*[—\-–:]?\s*(.*)$", heading)
                if sm:
                    section = ("scene", sm.group(1).strip())
                elif heading.startswith("설명"):
                    section = ("desc", "")
                elif heading.startswith("검토 메모"):
                    section = ("notes", "")
                else:
                    section = None
                continue
            body.append(line)
        flush()
        if not scenes:
            raise ValueError("script.md에서 장면을 찾지 못했습니다. '## 장면 1 — 키워드' 형식을 확인하세요.")
        return cls(title=title or "제목 없음", scenes=scenes, description=description,
                   hashtags=hashtags, review_notes=notes)


class ScriptError(RuntimeError):
    pass


def writer() -> str | None:
    """대본을 다듬을 AI: Claude 키가 있으면 Claude, 없고 Higgsfield 키가 있으면 Higgsfield Agent."""
    import os

    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return "claude"
    if os.environ.get("HF_KEY") or (os.environ.get("HF_API_KEY") and os.environ.get("HF_API_SECRET")):
        return "higgsfield"
    return None


def _ask(system: str, request: str, output_format):
    """쓸 수 있는 AI로 구조화된 결과를 받는다."""
    if writer() == "higgsfield":
        return _ask_higgsfield(system, request, output_format)
    return _ask_claude(system, request, output_format)


def _extract_json(text: str) -> dict:
    """답변 속 첫 번째 JSON 객체를 꺼낸다 (```json 코드 블록이든 아니든)."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    candidate = fenced.group(1) if fenced else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(candidate)


def _ask_higgsfield(system: str, request: str, output_format):
    """Higgsfield Agent API로 글만 받는다 (그림·영상은 만들지 말라고 지시). 계정에 Agent API 권한 필요."""
    import higgsfield_client as hf

    schema = json.dumps(output_format.model_json_schema(), ensure_ascii=False)
    prompt = (
        f"{system}\n\n{request}\n\n"
        "중요: 이미지나 영상을 생성하지 마세요. 글만 씁니다.\n"
        f"답은 아래 JSON 스키마에 맞는 JSON 객체 하나만, 다른 말 없이 출력하세요.\n{schema}"
    )
    try:
        client = hf.SyncClient()
        session = client.agents.sessions.create()
        result = client.agents.sessions.run(
            session.session_id, prompt, timeout=600,
            on_question=lambda _q: "질문 없이 위 지시대로 JSON만 답해 주세요.",
        )
    except hf.AgentAccessDeniedError as err:
        raise ScriptError("Higgsfield 계정에 Agent API 권한이 없어 대본을 다듬을 수 없어요. "
                          "Claude 키를 넣거나 '다듬기'를 끄고 이야기 그대로 만들어 주세요.") from err
    except hf.InsufficientCreditsError as err:
        raise ScriptError("Higgsfield 크레딧이 부족해요.") from err
    except hf.AgentError as err:
        raise ScriptError(f"Higgsfield Agent 오류: {err.__class__.__name__}") from err
    if result.status != "completed":
        raise ScriptError(f"Higgsfield Agent가 대본을 끝내지 못했어요 ({result.status}).")
    try:
        return output_format.model_validate(_extract_json(result.text))
    except Exception as err:
        raise ScriptError("Higgsfield Agent 답을 대본으로 읽지 못했어요. 다시 시도해 주세요.") from err


def _ask_claude(system: str, request: str, output_format):
    """Claude에 구조화된 결과를 요청한다. ANTHROPIC_API_KEY(또는 `ant auth login`)가 필요하다."""
    import anthropic

    client = anthropic.Anthropic()
    try:
        response = client.beta.messages.parse(
            model=MODEL,
            max_tokens=16000,
            system=system,
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
            # 안전 분류기가 요청을 거절하면 서버가 다른 모델로 자동 재시도한다.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": request}],
            output_format=output_format,
        )
    except TypeError as err:  # 키·토큰·로그인 프로필이 모두 없을 때 SDK가 요청 전에 던진다
        raise ScriptError(
            "Claude API 인증 정보가 없습니다. ANTHROPIC_API_KEY를 설정하거나 "
            "`--as-is`로 초안을 그대로 쓰세요."
        ) from err
    except anthropic.AuthenticationError as err:
        raise ScriptError("Claude API 키가 없거나 잘못되었습니다. ANTHROPIC_API_KEY를 설정하세요.") from err
    except anthropic.RateLimitError as err:
        raise ScriptError("요청이 너무 많습니다. 잠시 후 다시 시도하세요.") from err
    except anthropic.APIStatusError as err:
        raise ScriptError(f"Claude API 오류 ({err.status_code}): {err.message}") from err
    except anthropic.APIConnectionError as err:
        raise ScriptError("Claude API에 연결할 수 없습니다. 네트워크를 확인하세요.") from err

    if response.stop_reason == "refusal":
        raise ScriptError("이 요청은 처리할 수 없습니다. 다른 주제를 시도하세요.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise ScriptError("응답이 중간에 끊겼습니다. 다시 시도하세요.")
    return response.parsed_output


def polish_draft(story: str, duration: int = 30, tone: str = "") -> ShortScript:
    """내가 쓴 이야기·초안을 Claude가 장면별 대본으로 다듬는다 (내용은 그대로)."""
    request = (
        f"목표 길이: 약 {duration}초\n"
        + (f"원하는 분위기: {tone}\n" if tone else "")
        + "\n아래는 크리에이터가 직접 쓴 이야기와 초안입니다.\n"
        "<draft>\n" + story.strip() + "\n</draft>"
    )
    return _ask(POLISH_PROMPT, request, ShortScript)


def revise_script(script_md: str, instruction: str, story: str = "", duration: int = 30) -> ShortScript:
    """크리에이터의 요청(예: '더 짧게', '마크 느낌으로')대로 지금 대본을 고친다."""
    request = (
        f"목표 길이: 약 {duration}초\n\n"
        "아래 대본을 크리에이터의 요청대로 고쳐 주세요. 요청과 관계없는 부분은 그대로 둡니다.\n"
        "바꾼 곳은 review_notes에 적습니다.\n\n"
        f"<request>\n{instruction.strip()}\n</request>\n\n"
        f"<current_script>\n{script_md.strip()}\n</current_script>\n\n"
        + (f"<original_story>\n{story.strip()}\n</original_story>" if story.strip() else "")
    )
    return _ask(POLISH_PROMPT, request, ShortScript)


def draft_as_is(story: str, title: str) -> ShortScript:
    """AI 없이 초안을 그대로 장면으로 나눈다: 빈 줄로 나뉜 문단 하나 = 장면 하나."""
    body = re.sub(r"<!--.*?-->", "", story, flags=re.S)
    paragraphs = [" ".join(l.strip() for l in block.splitlines() if l.strip() and not l.startswith("#"))
                  for block in re.split(r"\n\s*\n", body)]
    paragraphs = [p for p in paragraphs if p]
    if len(paragraphs) == 1:  # 한 덩어리로 쓴 이야기는 두 문장씩 장면으로
        sentences = re.findall(r"[^.!?。…]+[.!?。…]*", paragraphs[0])
        sentences = [x.strip() for x in sentences if x.strip()]
        paragraphs = [" ".join(sentences[i:i + 2]) for i in range(0, len(sentences), 2)]
    if not paragraphs:
        raise ValueError("story.md에 내용이 없습니다. 이야기와 초안을 먼저 써 주세요.")
    scenes = [Scene(narration=p, headline="", visual_query=title)
              for p in paragraphs]
    return ShortScript(title=title, scenes=scenes, description="", hashtags=["#shorts"],
                       review_notes=["AI 없이 내 이야기를 그대로 장면으로 나눴습니다. 영상 길이는 이야기 분량을 따릅니다."])


IDEAS_PROMPT = """\
당신은 유튜브 쇼츠 채널 기획자입니다. 주어진 채널 분야에서 30~60초 쇼츠로 만들기 좋은 주제를 제안합니다.

- 각 주제는 그대로 영상 제목 초안이 될 수 있는 한 줄(40자 이내)로 씁니다.
- 숫자·리스트형("~하는 3가지"), 궁금증 유발형, 비교형을 섞습니다.
- 정확한 사실 확인이 필요한 시사·의학·법률 단정은 피합니다.
- 이미 다룬 주제와 겹치지 않게 합니다.
"""


class TopicIdeas(BaseModel):
    topics: list[str] = Field(description="쇼츠 주제 목록")


def suggest_topics(niche: str, count: int = 10, exclude: list[str] | None = None) -> list[str]:
    """채널 분야에 맞는 쇼츠 주제 후보를 Claude로 뽑는다."""
    done = "\n".join(f"- {t}" for t in (exclude or [])[-100:]) or "(없음)"
    request = f"채널 분야: {niche}\n주제 {count}개를 제안하세요.\n\n이미 다룬 주제:\n{done}"
    return _ask(IDEAS_PROMPT, request, TopicIdeas).topics[:count]
