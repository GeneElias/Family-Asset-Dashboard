#!/bin/bash
set -euo pipefail
if [ "$(uname -s)" != Darwin ]; then echo '此安装脚本仅用于你的实体 MacBook。'; exit 2; fi
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
mac_root=$(cd "$(dirname "$0")/../.." && pwd)
# LaunchAgents cannot reliably read macOS privacy-protected Downloads/Desktop/Documents.
case "$mac_root/" in
  "$HOME/Downloads/"*|"$HOME/Desktop/"*|"$HOME/Documents/"*)
    mac_dest="$HOME/Applications/FamilyAssetDashboard"
    if [ -e "$mac_dest" ]; then echo "已有安装：$mac_dest。为保护数据，本次未覆盖；请打开该目录中的安装脚本。"; exit 1; fi
    mkdir -p "$HOME/Applications"
    ditto "$mac_root" "$mac_dest"
    exec /bin/bash "$mac_dest/scripts/macos/setup.sh"
    ;;
esac
cd "$mac_root"
if ! command -v python3.12 >/dev/null || ! command -v tesseract >/dev/null; then
  if ! command -v brew >/dev/null; then
    echo '需要先安装 Homebrew：https://brew.sh/zh-cn/ ，完成后重新打开本安装脚本。'
    exit 1
  fi
  if ! command -v python3.12 >/dev/null; then brew install python@3.12; fi
  if ! command -v tesseract >/dev/null; then brew install tesseract; fi
fi
mac_python=$(command -v python3.12)
"$mac_python" -m venv .venv
.venv/bin/python -m pip install --no-cache-dir -r requirements-lock.txt
bash scripts/install_ocr.sh
mkdir -p .runtime/logs
chmod 700 .runtime .runtime/logs
.venv/bin/python scripts/macos/manage.py configure
.venv/bin/python scripts/macos/manage.py install
.venv/bin/python scripts/macos/manage.py status
printf '\n安装完成。后台服务由 launchd 管理；关闭此窗口不会停止服务。\n'
