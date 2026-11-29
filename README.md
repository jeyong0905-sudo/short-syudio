# Short Studio

내가 쓴 이야기와 초안으로 쇼츠(YouTube Shorts · Reels · TikTok) 세로 영상을 만드는 작업 공간입니다.
Claude는 초안을 장면별 대본으로 **다듬기만** 하고, 대본과 영상은 **내가 검토하고 승인한 것만** 업로드됩니다.

## 📱 폰 앱 (컴퓨터 없이) — 추천

**<https://jeyong0905-sudo.github.io/short-syudio/>** 를 열고 홈 화면에 추가하세요.

- 🎬 주제 → 이야기(🎤 음성 입력) → 길이·목소리·분위기 → 3~5분 뒤 앱에서 영상 재생 → **허락**하면 YouTube 업로드
- ⚙️ 설정에서 GitHub 토큰을 넣고, Claude·Higgsfield·YouTube·Pexels 키를 앱에서 바로 저장 (저장소 Secrets에 암호화)
- Claude와 Higgsfield는 **둘 중 하나만 있어도** 대본 다듬기와 AI 그림 배경이 모두 됩니다
- 🏠 레벨·통계·내 영상 목록

처음 설정(5분)과 사용법: [`docs/mobile.md`](docs/mobile.md)

## 컴퓨터 앱으로 쓰기

### 처음 한 번: 설치

1. **Python 3.10 이상**을 설치합니다: <https://www.python.org/downloads/> (Windows는 설치 화면에서 *Add python.exe to PATH* 체크)
2. **ffmpeg**를 설치합니다 — Windows: `winget install Gyan.FFmpeg` · Mac: `brew install ffmpeg`
3. 이 저장소를 내 컴퓨터로 받습니다 (GitHub Desktop 또는 `git clone`).
4. 받은 폴더에서 실행 파일을 **더블클릭**합니다.

| 컴퓨터 | 더블클릭할 파일 |
|--------|-----------------|
| Windows | `쇼츠 스튜디오.bat` |
| Mac | `쇼츠 스튜디오.command` (처음에 막히면 우클릭 → *열기*) |
| Linux | `쇼츠 스튜디오.sh` |

처음 실행할 때 필요한 프로그램을 자동으로 설치하고(1~2분), **바탕화면에 '쇼츠 스튜디오' 아이콘**을 만듭니다.
Mac은 *응용 프로그램* 폴더(~/Applications)에도 생기니 Dock에 끌어다 두면 편합니다.

### 그다음부터: 아이콘 클릭

바탕화면의 **쇼츠 스튜디오** 아이콘을 누르면 브라우저에 앱이 열립니다.

1. **주제**를 한 줄로 적고
2. **이야기**를 적거나 🎤 버튼으로 말하고
3. **길이**(15·30·45·60초)를 고르면 → 대본·음성·자막·영상이 자동으로 만들어집니다
4. 영상을 보고 **[허락하고 올리기]**를 누르면 YouTube에 올라갑니다 (허락 전에는 절대 안 올라감)

- 마음에 안 들면 *대본 고치고 다시 만들기*로 고친 뒤 다시 만들 수 있고, *버리기*로 지울 수 있습니다.
- `ANTHROPIC_API_KEY`가 있으면 Claude가 내 말을 살려 장면별로 다듬고, 없으면 내 이야기를 그대로 씁니다.
- 다 쓰면 함께 열린 검은 창(터미널)을 닫으면 앱이 꺼집니다.
- **폰에서 쓰기**: 컴퓨터에서 `python launch.py --host 0.0.0.0`으로 열고, 같은 Wi-Fi의 폰 브라우저에서
  `http://<컴퓨터 IP>:8765` → 공유 메뉴의 *홈 화면에 추가*를 하면 폰에도 앱 아이콘이 생깁니다. (비밀번호가 없으니 집에서만)
- 아이콘을 지웠다면 `python launch.py --shortcut`으로 다시 만들 수 있습니다.
- YouTube 연결은 [`docs/youtube.md`](docs/youtube.md) 1~2단계를 한 번만 하면 됩니다.

## 명령어로 쓰기


```
new ─▶ story.md 직접 작성 ─▶ draft ─▶ script.md 검토·수정 ─▶ render ─▶ 영상 확인 ─▶ approve ─▶ upload
        (내 이야기·초안)      (Claude)    (내가 고침)            (TTS·자막)   (내가 봄)                (YouTube)
```

```bash
pip install -r requirements.txt            # ffmpeg도 필요합니다
export ANTHROPIC_API_KEY=...               # draft 단계에서만 사용

python -m studio new "출근길 5분 글쓰기"     # 1. 프로젝트 만들기 → story.md에 이야기·초안 쓰기
python -m studio draft 2026-11-29-출근길-5분-글쓰기          # 2. 장면별 대본 script.md 생성
#    (script.md를 열어 고치기. 아래 '검토 메모'에 Claude가 바꾼 곳·확인할 곳이 적혀 있음)
python -m studio render 2026-11-29-출근길-5분-글쓰기         # 3. 영상 만들기 → exports/
python -m studio approve 2026-11-29-출근길-5분-글쓰기        # 4. 영상 확인 후 승인
python -m studio upload 2026-11-29-출근길-5분-글쓰기 --publish-at 18:00   # 5. 업로드 (예약 공개)
```

- **AI 없이**: `draft --as-is`는 초안의 문단 하나를 장면 하나로 그대로 씁니다.
- **고칠 때마다** `render`를 다시 실행하면 됩니다. 승인한 뒤 `script.md`를 고치면 승인이 풀리고, 다시 확인·승인해야 올라갑니다.
- **음성**: Edge TTS 한국어 음성 (`--voice ko-KR-InJoonNeural`로 남성 음성). `--music`으로 배경 음악.
- **배경**: 기본은 단색 그라디언트, `--visuals pexels`는 스톡 사진 (`PEXELS_API_KEY`).
- **아이디어가 막힐 때**: `python -m studio ideas "채널 분야"`가 참고용 주제를 보여줍니다.
- `python -m studio list`로 모든 프로젝트의 상태를 봅니다.

## 매일 자동 업로드

승인해 둔 영상을 GitHub Actions가 매일 1편씩, 승인한 순서대로 올립니다.
내 컴퓨터에서 `approve`까지 한 뒤 프로젝트 폴더를 커밋·푸시해 두면 됩니다.
설정 방법과 제한 사항은 [`docs/youtube.md`](docs/youtube.md)를 보세요.

## 폴더 구조

```
short-syudio/
├── assets/        # 공용 소스: 음악·효과음, 이미지, B롤, 폰트, 로고
├── templates/     # 새 프로젝트에 복사되는 story.md, shotlist.md, upload.md
├── projects/      # 쇼츠 한 편당 폴더 하나 (YYYY-MM-DD-제목)
│   └── <이름>/    # story.md(내 초안) · script.md(검토한 대본) · meta.json(상태) · upload.md
├── exports/       # 렌더링된 영상 (git 미추적)
├── studio/        # 명령어 (python -m studio), app/ = 앱 화면
├── docs/          # 제작 워크플로, YouTube 설정
└── tests/
```

## 수익 창출을 위해

YouTube는 템플릿으로 찍어낸 반복적인 영상과, AI 진행자가 재테크·건강·법률을 다루는 영상에는 수익을 주지 않습니다.
이 도구는 그래서 **내 이야기에서 시작하고, 내가 검토한 것만** 올라가도록 만들었습니다. 더 나아가려면:

- 직접 찍은 영상·사진을 쓰거나 직접 녹음한 목소리를 쓰면 좋습니다.
- 영상마다 레이아웃·색·음악에 변화를 주세요.
- 재테크·건강·법률은 단정하지 말고 내 경험으로 이야기하세요.

## 기본 규격

- 해상도 1080×1920 (9:16), 30fps
- 길이 15–60초 (YouTube Shorts 최대 3분)
- 자막은 화면 중앙보다 약간 아래 (상·하단 UI에 가리지 않게)

자막 폰트는 `assets/fonts/`의 첫 번째 폰트 → `STUDIO_FONT` → 시스템 한글 폰트 순서로 찾습니다.
굵은 폰트(Noto Sans KR Bold, 나눔고딕 ExtraBold 등)를 `assets/fonts/`에 넣는 것을 권장합니다.

## 요구 사항

Python 3.10 이상, ffmpeg, `pip install -r requirements.txt`. 테스트: `python -m unittest`
