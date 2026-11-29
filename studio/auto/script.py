"""대본 생성: Claude API 또는 오프라인 템플릿."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = """\
당신은 조회수가 잘 나오는 세로형 쇼츠(YouTube Shorts, Reels, TikTok) 대본 작가입니다.

대본 규칙:
- 첫 장면은 1~3초 안에 시청자를 멈추게 하는 훅입니다. 질문, 반전, 놀라운 사실 중 하나로 시작하세요.
- 장면마다 내레이션은 1~2문장, 말로 읽기 편한 구어체로 씁니다.
- 마지막 장면은 짧은 CTA(저장, 팔로우, 댓글 유도)입니다.
- 사실이 불확실한 숫자나 통계는 지어내지 마세요.
- headline은 화면 상단에 크게 들어갈 2~8글자 키워드입니다.
- visual_query는 스톡 사진 검색에 쓸 짧은 영어 키워드입니다 (예: "morning coffee window").
- 한국어 내레이션은 1초에 약 6~7글자로 읽힌다고 보고 목표 길이에 맞추세요.
"""


class Scene(BaseModel):
    narration: str = Field(description="내레이션 (음성으로 읽히고 자막으로도 표시됨)")
    headline: str = Field(description="화면 상단 키워드, 2~8글자")
    visual_query: str = Field(description="배경 이미지 검색용 영어 키워드")


class ShortScript(BaseModel):
    title: str = Field(description="영상 제목, 40자 이내")
    scenes: list[Scene] = Field(description="장면 목록. 첫 장면은 훅, 마지막은 CTA")
    description: str = Field(description="업로드용 설명 1~2문장")
    hashtags: list[str] = Field(description="# 포함 해시태그 3~8개")

    def save(self, path: Path) -> None:
        path.write_text(
            json.dumps(self.model_dump(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: Path) -> "ShortScript":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def to_markdown(self) -> str:
        lines = [f"# {self.title}", ""]
        for i, scene in enumerate(self.scenes, 1):
            lines += [f"## 장면 {i} — {scene.headline}", scene.narration,
                      f"_화면: {scene.visual_query}_", ""]
        lines += ["## 설명", self.description, "", " ".join(self.hashtags), ""]
        return "\n".join(lines)


class ScriptError(RuntimeError):
    pass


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
            "`--offline`으로 기본 대본을 사용하세요."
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


def generate_with_claude(topic: str, duration: int = 30, tone: str = "친근하고 빠른") -> ShortScript:
    request = (
        f"주제: {topic}\n"
        f"목표 길이: 약 {duration}초 (장면 {max(4, duration // 6)}~{max(5, duration // 4)}개)\n"
        f"말투: {tone}\n"
        "위 규칙대로 쇼츠 대본을 작성하세요."
    )
    return _ask_claude(SYSTEM_PROMPT, request, ShortScript)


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
    return _ask_claude(IDEAS_PROMPT, request, TopicIdeas).topics[:count]


def offline_script(topic: str, duration: int = 30) -> ShortScript:
    """API 없이 쓰는 기본 대본 (파이프라인 테스트, 직접 고쳐 쓰기용)."""
    scenes = [
        Scene(narration=f"{topic}, 아직도 모르고 계신가요?", headline="잠깐!", visual_query="surprised person"),
        Scene(narration=f"오늘은 {topic}에 대해 딱 핵심만 알려드릴게요.", headline="핵심 정리", visual_query="notebook desk"),
        Scene(narration="첫 번째, 작은 것부터 바로 시작하세요.", headline="첫째", visual_query="first step"),
        Scene(narration="두 번째, 매일 같은 시간에 반복하세요.", headline="둘째", visual_query="clock routine"),
        Scene(narration="세 번째, 기록하면 변화가 눈에 보입니다.", headline="셋째", visual_query="journal writing"),
        Scene(narration="도움이 됐다면 저장하고 팔로우해 주세요!", headline="저장 필수", visual_query="smartphone like"),
    ]
    return ShortScript(
        title=f"{topic} 핵심 3가지",
        scenes=scenes,
        description=f"{topic}, 이것만 알면 됩니다.",
        hashtags=["#shorts", "#꿀팁", "#자기계발"],
    )
