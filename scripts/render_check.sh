#!/usr/bin/env bash
# 렌더링된 영상이 쇼츠 규격(1080x1920, 60초 이하)인지 확인합니다.
# 사용법: scripts/render_check.sh exports/파일.mp4   (ffprobe 필요)
set -euo pipefail

file="${1:?영상 파일 경로를 입력하세요}"
command -v ffprobe >/dev/null || { echo "ffprobe가 필요합니다 (ffmpeg 설치)"; exit 1; }

read -r width height < <(ffprobe -v error -select_streams v:0 \
  -show_entries stream=width,height -of csv=p=0:s=' ' "$file")
duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$file")

echo "해상도: ${width}x${height}, 길이: ${duration}초"
[[ "$width" == 1080 && "$height" == 1920 ]] || echo "⚠ 해상도가 1080x1920이 아닙니다"
awk -v d="$duration" 'BEGIN { if (d > 60) print "⚠ 60초를 넘습니다 (Shorts 최대 3분)" }'
