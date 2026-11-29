# 제작 워크플로

| 상태 | 할 일 | 명령 / 파일 |
|------|-------|-------------|
| `idea` | 이야기와 초안 쓰기 | `new` → `story.md` |
| `script` | Claude가 다듬은 대본 검토·수정 | `draft` → `script.md` |
| `review` | 영상 확인 (고칠 게 있으면 script.md 수정 후 다시 render) | `render` → `exports/` |
| `approved` | 업로드 승인 (승인 후 대본을 고치면 다시 review로) | `approve` |
| `published` | YouTube 업로드 완료, 링크는 meta.json에 기록 | `upload` |

## 검수 체크리스트 (approve 전에)

- [ ] 내 이야기와 표현이 살아 있는가 (script.md 아래 '검토 메모' 확인)
- [ ] 사실·숫자가 맞는가, 재테크·건강·법률은 단정하지 않았는가
- [ ] 첫 3초 안에 훅이 나오는가
- [ ] 자막 오탈자, 음성 발음이 이상한 곳은 없는가
- [ ] 음악 저작권을 확인했는가
- [ ] 이전 영상들과 너무 똑같아 보이지 않는가
