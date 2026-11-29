@echo off
chcp 65001 > nul
title 쇼츠 스튜디오
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python이 필요합니다. https://www.python.org/downloads/ 에서 설치해 주세요.
  echo 설치 화면에서 "Add python.exe to PATH"를 꼭 체크하세요.
  pause
  exit /b 1
)
%PY% launch.py %*
if errorlevel 1 pause
