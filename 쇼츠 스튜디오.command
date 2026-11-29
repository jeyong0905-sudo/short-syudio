#!/bin/bash
# macOS: 더블클릭하면 실행됩니다.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  osascript -e 'display alert "쇼츠 스튜디오" message "Python 3가 필요합니다. https://www.python.org/downloads/ 에서 설치해 주세요."'
  exit 1
fi
exec python3 launch.py "$@"
