# 쇼츠 스튜디오 폰 앱

GitHub Pages로 배포되는 정적 웹앱입니다 (`.github/workflows/pages.yml`). 빌드 과정 없이 이 폴더가 그대로 올라갑니다.

- `index.html`, `app.js` — 화면과 동작
- `app.css` — 스타일 (CSP 때문에 인라인 스타일을 쓰지 않음)
- `sealedbox.js` — 저장소 Secrets 암호화 (libsodium sealed box, PyNaCl로 검증)
- `vendor/` — tweetnacl 1.0.3 (Unlicense), blakejs 1.2.1 (CC0)

설정과 사용법: [docs/mobile.md](../docs/mobile.md)

보안 설계: [SECURITY.md](../SECURITY.md)
