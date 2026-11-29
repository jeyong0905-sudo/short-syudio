# 폰 앱으로 쇼츠 만들기

컴퓨터 없이 폰 앱으로 만듭니다. 앱은 GitHub Pages에 올라가고, 영상 제작은 내 저장소의 GitHub Actions가 합니다.

**앱 주소:** <https://jeyong0905-sudo.github.io/short-syudio/>

## 처음 한 번 설정 (5분)

1. **앱 켜기** — 저장소 **Settings → Pages → Build and deployment → Source**를 **GitHub Actions**로 바꿉니다.
   그다음 **Actions → 앱 배포 (GitHub Pages) → Run workflow**를 한 번 누르면 1분 뒤 위 주소가 열립니다.
2. **GitHub 토큰 만들기** — <https://github.com/settings/personal-access-tokens/new>
   - Repository access: **Only select repositories** → `short-syudio`
   - Permissions(Repository): **Issues** 읽기·쓰기, **Secrets** 읽기·쓰기, **Variables** 읽기·쓰기, **Contents** 읽기
   - Expiration: **90일** 이하 권장
3. **앱 → ⚙️ 설정**에서 토큰과 **앱 잠금 비밀번호**(숫자 6자리 이상)를 넣고 *연결하기*.
   토큰은 이 비밀번호로 암호화해서 이 폰에만 저장되고, 5분 동안 안 쓰면 자동으로 잠깁니다.
4. **키 보관함**에 키를 넣습니다. 저장소 Secrets에 암호화돼서 들어가고, 넣은 뒤에는 다시 볼 수 없습니다.
   **Claude와 Higgsfield는 둘 중 하나만 있어도 됩니다.** 하나만 있으면 그 키가 두 가지 일을 다 맡습니다.

   | 넣은 키 | ✍️ 대본 다듬기 | ✨ AI 그림 배경 |
   |---------|---------------|----------------|
   | 둘 다 | Claude | Higgsfield |
   | Claude만 | Claude | Claude가 그린 일러스트 |
   | Higgsfield만 | Higgsfield Agent (계정에 Agent API 권한 필요) | Higgsfield |
   | 둘 다 없음 | 이야기 그대로 | 기본 배경 |

   - **Claude API 키** — <https://console.anthropic.com/settings/keys>
   - **Higgsfield 키** — <https://cloud.higgsfield.ai/> 에서 API Key와 Secret을 만들어 두 칸에 넣습니다. 크레딧이 듭니다
   - **YouTube 토큰** — 업로드용. 컴퓨터에서 한 번 만들어 붙여 넣습니다 ([youtube.md](youtube.md) 1~2단계, `.secrets/youtube_token.json` 내용 전체)
   - **Pexels 키** (선택) — 배경에 무료 스톡 사진

   설정 화면에서 지금 어떤 기능을 누가 맡는지 바로 보입니다.
5. Safari/Chrome 공유 메뉴 → **홈 화면에 추가**. 이제 앱 아이콘으로 엽니다.

## 쓰는 법

🎬 **만들기** → 주제 → 이야기(🎤 말로 해도 됨) → 길이·목소리·**배경**·분위기 → **영상 만들기**

배경: 🎨 기본(무료) · 📷 사진(Pexels, 무료) · ✨ AI 그림(Higgsfield면 장면마다 그림 1장·한 편에 최대 8장, Claude면 장면별 일러스트).
AI 그림이 실패하거나 부적절한 내용으로 거절되면 그 장면은 기본 배경으로 대신합니다.

3~5분 뒤 영상이 나오면 앱에서 바로 재생됩니다.

- ✅ **허락하고 올리기** — 내가 본 영상 그대로 YouTube에 올라갑니다. 허락 전에는 절대 안 올라갑니다.
- ✏️ **고쳐서 다시 만들기** — "더 짧게", "첫 문장을 질문으로"처럼 적으면 그대로 고쳐서 다시 만듭니다.
- **그만두기** — 이 영상을 접습니다.

🏠 **홈**에서 만든 영상 수에 따라 레벨이 오르고, 확인할 영상과 올린 영상을 볼 수 있습니다.
⚙️ **설정 → 업로드 설정**에서 공개 범위와 예약 공개 시각을 정합니다.

## 보안

자세한 내용은 [SECURITY.md](../SECURITY.md). 요약하면 GitHub 토큰은 앱 비밀번호로 암호화해 폰에만,
나머지 키는 저장소 Secrets에 암호화해서 들어가고 다시 볼 수 없습니다. 저장소 주인의 요청만 처리합니다.

## 알아둘 점

- **공개 저장소**에서는 이야기·대본·미리보기 영상을 누구나 볼 수 있습니다. API 키와 토큰은 암호화돼 있어 안전합니다.
  비공개로 바꾸면 GitHub Pages(앱 주소)는 유료 플랜(Pro)이 필요합니다.
- 다른 사람이 이 저장소에 이슈를 열어도 영상은 만들어지지 않습니다. 저장소 주인의 요청만 처리합니다.
- 앱은 내부적으로 GitHub 이슈를 씁니다. GitHub 앱에서 이슈를 직접 열고 댓글(`허락`, 고칠 점)을 달아도 똑같이 동작합니다.
  (이슈 양식: <https://github.com/jeyong0905-sudo/short-syudio/issues/new?template=shorts.yml>)
- 미리보기 영상은 **Releases → 미리보기 영상**에 쌓입니다. 필요 없으면 지워도 됩니다.
- 비공개 저장소에서는 미리보기가 앱에서 재생되지 않을 수 있습니다. 그때는 GitHub 앱에서 이슈의 *영상 보기*를 누르세요.
