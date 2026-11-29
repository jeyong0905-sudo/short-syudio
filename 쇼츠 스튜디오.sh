#!/bin/bash
# Linux: 더블클릭(또는 bash "쇼츠 스튜디오.sh")으로 실행됩니다.
cd "$(dirname "$0")" || exit 1
exec python3 launch.py "$@"
