# Short Studio

쇼츠(YouTube Shorts · Instagram Reels · TikTok) 세로 영상 제작을 위한 프로젝트 저장소입니다.
아이디어 → 대본 → 샷 리스트 → 소스 수집 → 편집 → 업로드 흐름을 폴더와 템플릿으로 정리합니다.

## 폴더 구조

```
short-syudio/
├── assets/            # 여러 쇼츠에서 재사용하는 공용 소스
│   ├── audio/         # music · sfx · voice
│   ├── images/
│   ├── video/broll/
│   ├── fonts/
│   └── brand/         # 로고, 컬러, 인트로/아웃트로
├── templates/         # 새 쇼츠를 만들 때 복사되는 기본 파일
├── projects/          # 쇼츠 한 편당 폴더 하나 (YYYY-MM-DD-슬러그)
├── exports/           # 최종 렌더링 결과물 (git 미추적)
├── studio/            # 프로젝트 관리 CLI (Python)
├── scripts/           # 보조 스크립트
├── docs/              # 제작 가이드
└── tests/
```

## 빠른 시작

```bash
# 새 쇼츠 만들기
python -m studio new "아침 루틴 5가지"

# 쇼츠 목록과 진행 상태 보기
python -m studio list

# 상태 변경 (idea → script → shoot → edit → review → published)
python -m studio status 2026-11-29-아침-루틴-5가지 edit
```

영상을 자동으로 만들려면 아래 [쇼츠 영상 자동 생성](#쇼츠-영상-자동-생성)을 보세요.

새 쇼츠 폴더에는 다음 파일이 생성됩니다:

| 파일 | 용도 |
|------|------|
| `meta.json` | 제목, 플랫폼, 상태, 태그 등 메타데이터 |
| `script.md` | 훅 · 본문 · CTA 대본 |
| `shotlist.md` | 컷별 화면/자막/소리 계획 |
| `upload.md` | 플랫폼별 제목 · 설명 · 해시태그 |
| `raw/`, `edit/` | 촬영 원본, 편집 프로젝트 파일 |

## 쇼츠 영상 자동 생성

주제 한 줄로 대본 → 음성 → 화면·자막 → 세로 영상(1080×1920)까지 만듭니다.

```bash
pip install -r requirements.txt          # ffmpeg도 설치되어 있어야 합니다
export ANTHROPIC_API_KEY=...             # 대본 생성용 (또는 `ant auth login`)

python -m studio auto "아침 루틴 5가지" -d 40
# → projects/2026-11-29-아침-루틴-5가지/ (script.json, script.md, upload.md)
# → exports/2026-11-29-아침-루틴-5가지.mp4
```

| 단계 | 방식 | 옵션 |
|------|------|------|
| 1. 대본 | Claude API가 훅 · 장면별 내레이션 · 키워드 · 해시태그 작성 | `--tone "차분한"`, `--offline` (API 없이 기본 대본) |
| 2. 음성 | Edge TTS 한국어 음성 (무료, 인터넷 필요) | `--voice ko-KR-InJoonNeural`, `--tts silent` |
| 3. 화면 | 장면별 배경 + 상단 키워드 + 하단 자막, 천천히 줌 | `--visuals pexels` (`PEXELS_API_KEY` 필요) |
| 4. 합성 | ffmpeg로 장면 연결, 배경 음악 섞기 | `--music assets/audio/music/bgm.mp3` |

대본을 고치고 싶으면 `projects/<이름>/script.json`을 수정한 뒤 다시 렌더링하세요:

```bash
python -m studio render 2026-11-29-아침-루틴-5가지 --music assets/audio/music/bgm.mp3
```

자막 폰트는 `assets/fonts/`의 첫 번째 폰트 → `STUDIO_FONT` 환경 변수 → 시스템 한글 폰트 순서로 찾습니다.
굵은 폰트(예: Noto Sans KR Bold, 나눔고딕 ExtraBold)를 `assets/fonts/`에 넣는 것을 권장합니다.

## 유튜브 자동화

```bash
python -m studio ideas "직장인 재테크" -n 10     # Claude가 주제 추천 → topics.txt
python -m studio batch -n 3                       # 대기열에서 3편 생성 (Edge TTS 음성)
python -m studio batch -n 1 --upload --publish-at 18:00   # 생성 + YouTube 예약 업로드
python -m studio upload <폴더이름> --privacy unlisted     # 만들어 둔 영상 업로드
```

- `topics.txt`: 만들 주제 대기열 (한 줄에 하나). 끝난 주제는 `topics_done.txt`에 날짜·링크와 함께 기록됩니다.
- GitHub Actions(`.github/workflows/daily-shorts.yml`)가 매일 주제 보충 → 생성 → 업로드를 실행합니다.

처음 설정(Google 로그인, GitHub 비밀 값)과 제한 사항은 [`docs/youtube.md`](docs/youtube.md)를 보세요.

## 기본 규격

- 해상도 1080×1920 (9:16), 30fps
- 길이 15–60초 (YouTube Shorts 최대 3분)
- 첫 1–3초 안에 훅 배치, 자막은 화면 중앙 안전 영역 안에

자세한 내용은 [`docs/workflow.md`](docs/workflow.md)를 참고하세요.

## 요구 사항

Python 3.10 이상. 프로젝트 관리 명령은 외부 패키지 없이 동작하고, 자동 생성은 `requirements.txt`와 ffmpeg가 필요합니다.
테스트: `python -m unittest`
