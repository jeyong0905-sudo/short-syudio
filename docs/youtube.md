# YouTube 자동화 설정

처음 한 번만 하면 됩니다. 1~3은 **내 컴퓨터**에서, 4~5는 **GitHub 웹**에서 합니다.

## 1. Google Cloud에서 업로드 권한 만들기

1. <https://console.cloud.google.com/> 에서 새 프로젝트를 만듭니다.
2. **API 및 서비스 → 라이브러리**에서 **YouTube Data API v3**를 사용 설정합니다.
3. **OAuth 동의 화면**: 사용자 유형 *외부*, 앱 이름 아무거나, 테스트 사용자에 **내 유튜브 계정 Gmail**을 추가합니다.
4. **사용자 인증 정보 → 사용자 인증 정보 만들기 → OAuth 클라이언트 ID → 데스크톱 앱**을 만들고 JSON을 내려받습니다.
5. 내려받은 파일을 `.secrets/client_secret.json`으로 저장합니다. (`.secrets/`는 git에 올라가지 않습니다)

## 2. 로그인해서 토큰 받기

```bash
pip install -r requirements.txt
python -m studio youtube-auth
```

브라우저가 열리면 채널 계정으로 로그인하고 허용합니다. `.secrets/youtube_token.json`이 생깁니다.

## 3. 내 컴퓨터에서 시험

```bash
python -m studio ideas "직장인 재테크" -n 10        # topics.txt에 주제 10개 추가
python -m studio batch -n 1 --upload                 # 1편 만들어 비공개로 업로드
python -m studio batch -n 2 --upload --publish-at 18:00   # 오늘 18시, 내일 18시 예약 공개
```

## 4. GitHub에 비밀 값 등록

저장소 **Settings → Secrets and variables → Actions**

| 종류 | 이름 | 값 |
|------|------|----|
| Secret | `ANTHROPIC_API_KEY` | Claude API 키 |
| Secret | `YOUTUBE_TOKEN` | `.secrets/youtube_token.json` 파일 내용 전체 |
| Secret (선택) | `PEXELS_API_KEY` | 있으면 스톡 사진 배경 사용 |
| Variable | `CHANNEL_NICHE` | 채널 분야. 주제가 5개 미만이면 자동으로 추천받아 채움 |
| Variable | `ENABLE_DAILY` | `true`로 두면 매일 09:17(한국 시간) 자동 실행 |
| Variable (선택) | `DAILY_COUNT` | 하루에 만들 개수 (기본 1) |
| Variable (선택) | `PUBLISH_AT` | 예약 공개 시각, 예: `18:00` |
| Variable (선택) | `YOUTUBE_PRIVACY` | `private` / `unlisted` / `public` (기본 `private`) |
| Variable (선택) | `TTS_VOICE` | 기본 `ko-KR-SunHiNeural`, 남성 `ko-KR-InJoonNeural` |

## 5. 실행

**Actions → 매일 쇼츠 생성·업로드 → Run workflow**로 먼저 수동 실행해 보세요.
만든 영상은 실행 결과의 *Artifacts*에서 14일간 받을 수 있고, 대본과 주제 기록은 저장소에 자동 커밋됩니다.

## 꼭 알아둘 제한

- **검수 안 된 Google Cloud 앱으로 올린 영상은 비공개로 잠깁니다.** API로 올린 영상을 공개하려면
  Google의 [YouTube API 감사](https://support.google.com/youtube/contact/yt_api_form)를 통과해야 합니다.
  그 전까지는 비공개로 올라간 영상을 YouTube Studio에서 직접 공개로 바꾸세요.
- **OAuth 동의 화면이 '테스트' 상태면 토큰이 7일마다 만료됩니다.** 매일 자동 실행하려면 동의 화면을
  '프로덕션'으로 게시하거나, 만료될 때마다 2단계를 다시 하고 `YOUTUBE_TOKEN`을 갱신하세요.
- **업로드 할당량**: 하루 10,000 단위, 업로드 1회에 1,600 단위 → 하루 최대 약 6편.
- 영상은 AI 음성·대본으로 만든 것으로 표시(`containsSyntheticMedia`)해서 올립니다.
