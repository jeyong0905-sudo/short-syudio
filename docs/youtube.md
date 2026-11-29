# YouTube 자동화 설정

처음 한 번만 하면 됩니다. 1~3은 **내 컴퓨터**에서, 4~5는 **GitHub 웹**에서 합니다.

## 1. Google Cloud에서 YouTube API 켜기 (찾는 법)

YouTube API는 YouTube 사이트가 아니라 **Google Cloud 콘솔**에 있습니다. 컴퓨터 브라우저로 하는 게 편합니다.

1. <https://console.cloud.google.com/> 에 YouTube 채널 계정(Gmail)으로 로그인합니다.
   처음이면 약관 동의 화면이 나옵니다. 결제 정보는 넣지 않아도 됩니다.
2. 화면 맨 위 **프로젝트 선택** → **새 프로젝트** → 이름 `shorts-studio` → **만들기**.
3. 위쪽 검색창에 **YouTube Data API v3**를 검색 → 들어가서 **사용(Enable)**.
4. 다시 검색창에 **YouTube Analytics API** → **사용(Enable)**. (📊 통계의 시청 지속 시간용)
5. 왼쪽 메뉴 **API 및 서비스 → OAuth 동의 화면** (새 화면에서는 **Google 인증 플랫폼 → 브랜딩/대상**)
   - 앱 이름: `쇼츠 스튜디오`, 사용자 지원 이메일: 내 Gmail
   - 사용자 유형(대상): **외부**
   - **테스트 사용자**에 내 YouTube 채널 Gmail을 추가
6. **API 및 서비스 → 사용자 인증 정보 → + 사용자 인증 정보 만들기 → OAuth 클라이언트 ID**
   - 애플리케이션 유형: **데스크톱 앱** → 만들기 → **JSON 다운로드**

## 2. 앱에서 YouTube 연결 (폰 가능, 컴퓨터 명령 필요 없음)

앱 **⚙️ 설정 → ▶️ YouTube 연결**에서:

1. **JSON 파일 고르기** — 6번에서 받은 `client_secret_….json` 파일을 고릅니다.
2. **Google 로그인 열기** — 채널 계정으로 로그인합니다.
   "Google에서 확인하지 않은 앱" 화면이 나오면 내가 만든 앱이니 **고급 → 쇼츠 스튜디오(으)로 이동**을 누르고,
   권한 체크박스를 **모두 체크**한 뒤 계속합니다.
3. 마지막에 **"사이트에 연결할 수 없음"** 화면이 나오면 정상입니다. 그 화면의 **주소창 주소 전체**를 복사해
   앱의 3번 칸에 붙여 넣고 **연결 마치기**를 누릅니다.

앱이 토큰을 만들어 저장소 Secrets(`YOUTUBE_TOKEN`)에 암호화해 넣습니다. JSON 파일 내용과 토큰은 내 브라우저와 Google 사이에서만 오갑니다.

<details><summary>컴퓨터에서 하고 싶다면</summary>

JSON 파일을 `.secrets/client_secret.json`으로 저장하고 `python -m studio youtube-auth`를 실행한 뒤,
생긴 `.secrets/youtube_token.json` 내용을 앱 **키 보관함 → YouTube 토큰**에 붙여 넣습니다.
</details>

> 예전에 업로드 권한만으로 연결했다면, 📊 통계를 보려면 한 번 더 연결해 주세요. (업로드는 예전 연결로도 됩니다)

## 3. 내 컴퓨터에서 시험

```bash
python -m studio upload <폴더이름>                      # 승인한 영상 1편, 비공개로 업로드
python -m studio upload <폴더이름> --publish-at 18:00   # 다음 18시(한국 시간) 예약 공개
python -m studio upload --next                          # 가장 먼저 승인한 영상 1편
```

승인(`approve`)하지 않았거나, 승인한 뒤 `script.md`를 고친 영상은 올라가지 않습니다.

## 4. GitHub에 비밀 값 등록 (매일 자동 업로드를 쓸 때)

저장소 **Settings → Secrets and variables → Actions**

| 종류 | 이름 | 값 |
|------|------|----|
| Secret | `YOUTUBE_TOKEN` | `.secrets/youtube_token.json` 파일 내용 전체 |
| Secret (선택) | `PEXELS_API_KEY` | 스톡 사진 배경으로 승인한 영상이 있을 때 |
| Variable | `ENABLE_DAILY` | `true`로 두면 매일 09:17(한국 시간) 실행 |
| Variable (선택) | `PUBLISH_AT` | 예약 공개 시각, 예: `18:00` |
| Variable (선택) | `YOUTUBE_PRIVACY` | `private` / `unlisted` / `public` (기본 `private`) |

Claude API 키는 GitHub에 넣지 않아도 됩니다. 대본 작업은 내 컴퓨터에서만 합니다.

## 5. 매일 실행 방식

1. 내 컴퓨터에서 `approve`까지 하고, 프로젝트 폴더(`projects/<이름>/`)를 커밋·푸시합니다.
2. 매일 09:17에 GitHub Actions가 가장 먼저 승인한 영상 1편을 **같은 대본·음성·배경 설정으로 다시 렌더링**해 올립니다.
   (영상 파일은 git에 올리지 않기 때문입니다. 배경 음악은 `assets/` 안에 두어야 함께 렌더링됩니다.)
3. 업로드 기록(`meta.json`의 상태와 링크)이 저장소에 자동 커밋됩니다. 승인된 영상이 없으면 그날은 건너뜁니다.

**Actions → 승인된 쇼츠 업로드 → Run workflow**로 언제든 수동 실행할 수 있습니다.

## 📊 통계

매일 아침 6시 43분(한국 시간)에 GitHub 서버가 올린 영상의 통계를 모아 `stats/summary.json`에 저장하고, 앱의 📊 통계 탭이 보여 줍니다.

| 항목 | 출처 |
|------|------|
| 조회수, 좋아요, 댓글, 영상 길이 | YouTube Data API |
| 평균 시청 시간, 끝까지 본 비율, 공유, 구독 증가, 일별 조회수 | YouTube Analytics API (1~3일 늦게 들어옴) |
| 7일·30일 예상 조회수 | 최근 일별 조회수가 줄어드는 속도로 계산한 **추정치** |

앱의 *지금 모으기*는 토큰에 **Actions 읽기·쓰기** 권한이 있을 때만 됩니다. 없어도 매일 자동으로 모입니다.

## 꼭 알아둘 제한

- **검수 안 된 Google Cloud 앱으로 올린 영상은 비공개로 잠깁니다.** API로 올린 영상을 공개하려면
  Google의 [YouTube API 감사](https://support.google.com/youtube/contact/yt_api_form)를 통과해야 합니다.
  그 전까지는 비공개로 올라간 영상을 YouTube Studio에서 직접 공개로 바꾸세요.
- **OAuth 동의 화면이 '테스트' 상태면 토큰이 7일마다 만료됩니다.** 매일 자동 실행하려면 동의 화면을
  '프로덕션'으로 게시하거나, 만료될 때마다 2단계를 다시 하고 `YOUTUBE_TOKEN`을 갱신하세요.
- **업로드 할당량**: 하루 10,000 단위, 업로드 1회에 1,600 단위 → 하루 최대 약 6편.
- 영상은 AI 음성·대본으로 만든 것으로 표시(`containsSyntheticMedia`)해서 올립니다.
