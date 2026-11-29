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

새 쇼츠 폴더에는 다음 파일이 생성됩니다:

| 파일 | 용도 |
|------|------|
| `meta.json` | 제목, 플랫폼, 상태, 태그 등 메타데이터 |
| `script.md` | 훅 · 본문 · CTA 대본 |
| `shotlist.md` | 컷별 화면/자막/소리 계획 |
| `upload.md` | 플랫폼별 제목 · 설명 · 해시태그 |
| `raw/`, `edit/` | 촬영 원본, 편집 프로젝트 파일 |

## 기본 규격

- 해상도 1080×1920 (9:16), 30fps
- 길이 15–60초 (YouTube Shorts 최대 3분)
- 첫 1–3초 안에 훅 배치, 자막은 화면 중앙 안전 영역 안에

자세한 내용은 [`docs/workflow.md`](docs/workflow.md)를 참고하세요.

## 요구 사항

Python 3.10 이상 (외부 패키지 없음). 테스트: `python -m unittest`
