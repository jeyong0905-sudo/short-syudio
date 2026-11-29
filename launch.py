"""쇼츠 스튜디오 실행기 — 더블클릭용 파일(쇼츠 스튜디오.bat / .command / .sh)이 이 파일을 실행합니다.

처음 실행하면: 전용 파이썬 환경(.venv)을 만들고 필요한 프로그램을 설치한 뒤,
바탕화면에 '쇼츠 스튜디오' 아이콘을 만듭니다. 그다음부터는 아이콘만 누르면 됩니다.
외부 패키지 없이 표준 라이브러리만 씁니다.
"""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
APP_NAME = "쇼츠 스튜디오"
PORT = int(os.environ.get("STUDIO_PORT", "8765"))
SYSTEM = platform.system()  # Windows | Darwin | Linux


def say(msg: str) -> None:
    print(msg, flush=True)


def fail(msg: str) -> None:
    say("\n" + "=" * 50 + f"\n{msg}\n" + "=" * 50)
    if SYSTEM == "Darwin":  # 터미널을 못 볼 수도 있어서 알림창으로도
        subprocess.run(["osascript", "-e", f'display alert "{APP_NAME}" message "{msg}"'],
                       capture_output=True)
    sys.exit(1)


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if SYSTEM == "Windows" else "bin/python")


def ensure_python() -> None:
    if sys.version_info < (3, 10):
        fail("Python 3.10 이상이 필요합니다.\nhttps://www.python.org/downloads/ 에서 설치해 주세요.")


def ensure_ffmpeg() -> None:
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return
    how = {
        "Windows": "명령 프롬프트에서:  winget install Gyan.FFmpeg\n설치 후 이 창을 닫고 다시 실행하세요.",
        "Darwin": "터미널에서:  brew install ffmpeg\n(Homebrew가 없다면 https://brew.sh 먼저)",
    }.get(SYSTEM, "터미널에서:  sudo apt install ffmpeg")
    fail("영상 합성 프로그램 ffmpeg가 필요합니다.\n" + how)


def ensure_packages() -> None:
    """requirements.txt가 바뀌었을 때만 설치한다."""
    req = ROOT / "requirements.txt"
    stamp = VENV / ".requirements.sha256"
    digest = hashlib.sha256(req.read_bytes()).hexdigest()
    if venv_python().exists() and stamp.exists() and stamp.read_text().strip() == digest:
        return
    if not venv_python().exists():
        say("처음 실행: 전용 환경을 만드는 중… (1~2분)")
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    say("필요한 프로그램을 설치하는 중…")
    result = subprocess.run([str(venv_python()), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                             "-r", str(req)])
    if result.returncode != 0:
        fail("프로그램 설치에 실패했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요.")
    stamp.write_text(digest)


def already_running() -> bool:
    try:
        with urllib.request.urlopen(f"http://localhost:{PORT}/api/status", timeout=1):
            return True
    except Exception:
        return False


# ── 바탕화면 아이콘 ──────────────────────────────────────────────

def desktop_dir() -> Path | None:
    if SYSTEM == "Windows":
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "[Environment]::GetFolderPath('Desktop')"],
                             capture_output=True, text=True)
        path = Path(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else None
    else:
        path = None
        user_dirs = Path.home() / ".config" / "user-dirs.dirs"
        if user_dirs.is_file():  # 리눅스: 한국어 환경이면 ~/바탕화면
            for line in user_dirs.read_text(encoding="utf-8").splitlines():
                if line.startswith("XDG_DESKTOP_DIR="):
                    path = Path(line.split("=", 1)[1].strip('"').replace("$HOME", str(Path.home())))
        path = path or Path.home() / "Desktop"
    return path if path and path.is_dir() else None


def make_shortcut() -> Path | None:
    desktop = desktop_dir()
    try:
        if SYSTEM == "Windows":
            return _shortcut_windows(desktop)
        if SYSTEM == "Darwin":
            return _shortcut_mac(desktop)
        return _shortcut_linux(desktop)
    except Exception as err:  # 아이콘이 없어도 앱은 쓸 수 있다
        say(f"(바탕화면 아이콘을 만들지 못했습니다: {err})")
        return None


def _shortcut_windows(desktop: Path | None) -> Path | None:
    if desktop is None:
        return None
    link = desktop / f"{APP_NAME}.lnk"
    env = {**os.environ, "SC_LINK": str(link), "SC_TARGET": str(ROOT / f"{APP_NAME}.bat"),
           "SC_DIR": str(ROOT), "SC_ICON": str(ROOT / "assets/brand/app-icon.ico")}
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SC_LINK);"
              "$s.TargetPath=$env:SC_TARGET;$s.WorkingDirectory=$env:SC_DIR;"
              "$s.IconLocation=$env:SC_ICON;$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, env=env)
    return link


def _shortcut_mac(desktop: Path | None) -> Path | None:
    """~/Applications와 바탕화면에 '쇼츠 스튜디오.app'을 만든다 (터미널 창에서 실행 기록이 보임)."""
    targets = [Path.home() / "Applications"] + ([desktop] if desktop else [])
    made = None
    for parent in targets:
        parent.mkdir(exist_ok=True)
        app = parent / f"{APP_NAME}.app"
        macos, res = app / "Contents/MacOS", app / "Contents/Resources"
        macos.mkdir(parents=True, exist_ok=True)
        res.mkdir(parents=True, exist_ok=True)
        run = macos / "run"
        run.write_text(f'#!/bin/bash\nopen -a Terminal "{ROOT / (APP_NAME + ".command")}"\n', encoding="utf-8")
        run.chmod(0o755)
        (app / "Contents/Info.plist").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>{APP_NAME}</string>
  <key>CFBundleDisplayName</key><string>{APP_NAME}</string>
  <key>CFBundleIdentifier</key><string>local.short-studio</string>
  <key>CFBundleExecutable</key><string>run</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
""", encoding="utf-8")
        _mac_icon(res / "icon.icns")
        made = app
    return made


def _mac_icon(dest: Path) -> None:
    src = ROOT / "assets/brand/app-icon.png"
    iconset = dest.with_suffix(".iconset")
    if not (shutil.which("sips") and shutil.which("iconutil")):
        return
    iconset.mkdir(exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            px = size * scale
            if px > 512:
                continue
            name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
            subprocess.run(["sips", "-z", str(px), str(px), str(src), "--out", str(iconset / name)],
                           capture_output=True)
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(dest)], capture_output=True)
    shutil.rmtree(iconset, ignore_errors=True)


def _shortcut_linux(desktop: Path | None) -> Path | None:
    entry = f"""[Desktop Entry]
Type=Application
Name={APP_NAME}
Comment=내 이야기로 쇼츠 만들기
Exec=bash "{ROOT / (APP_NAME + '.sh')}"
Path={ROOT}
Icon={ROOT / 'assets/brand/app-icon.png'}
Terminal=true
Categories=AudioVideo;
"""
    apps = Path.home() / ".local/share/applications"
    apps.mkdir(parents=True, exist_ok=True)
    made = apps / "short-studio.desktop"
    for path in [made] + ([desktop / "short-studio.desktop"] if desktop else []):
        path.write_text(entry, encoding="utf-8")
        path.chmod(0o755)
    return desktop / "short-studio.desktop" if desktop else made


# ── 실행 ─────────────────────────────────────────────────────────

def main() -> None:
    os.chdir(ROOT)
    say(f"{APP_NAME}를 여는 중…")
    if already_running():
        say("이미 열려 있어서 브라우저만 엽니다.")
        webbrowser.open(f"http://localhost:{PORT}")
        return
    ensure_python()
    ensure_ffmpeg()
    first = not venv_python().exists()
    ensure_packages()
    marker = VENV / ".shortcut"
    if first or not marker.exists() or "--shortcut" in sys.argv:
        link = make_shortcut()
        if link:
            say(f"바탕화면에 '{APP_NAME}' 아이콘을 만들었습니다. 다음부터는 그 아이콘을 누르세요.")
        marker.write_text("done")
    if "--shortcut" in sys.argv:
        return
    say("\n브라우저에서 앱이 열립니다. 다 쓰면 이 창을 닫으세요.\n")
    args = [str(venv_python()), "-m", "studio", "app", "--port", str(PORT), *sys.argv[1:]]
    try:
        subprocess.run(args, cwd=ROOT)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
