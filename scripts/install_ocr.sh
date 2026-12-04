#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v tesseract >/dev/null || { echo '请先安装 Tesseract（Ubuntu/Debian: sudo apt install tesseract-ocr tesseract-ocr-eng）'; exit 1; }
ocr_dir="${OCR_TESSDATA_DIR:-$PWD/.runtime/ocr}"
mkdir -p "$ocr_dir"
ocr_python=python3
if [ -x .venv/bin/python ]; then ocr_python=.venv/bin/python; fi
verify_ocr() {
  "$ocr_python" - "$1" "$2" <<'CHECK'
import hashlib,sys
from pathlib import Path
p=Path(sys.argv[1])
sys.exit(0 if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[2] else 1)
CHECK
}
ocr_sha=a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730
if ! verify_ocr "$ocr_dir/chi_sim.traineddata" "$ocr_sha"; then
  ocr_tmp=$(mktemp "$ocr_dir/download.XXXXXX")
  trap 'rm -f "$ocr_tmp"' EXIT
  curl --fail --silent --show-error --location --max-time 60 https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/chi_sim.traineddata -o "$ocr_tmp"
  verify_ocr "$ocr_tmp" "$ocr_sha"
  mv "$ocr_tmp" "$ocr_dir/chi_sim.traineddata"
  trap - EXIT
fi
if [ ! -f "$ocr_dir/eng.traineddata" ]; then
  for ocr_source in "${TESSDATA_PREFIX:-/usr/share/tesseract-ocr/5/tessdata}" /usr/share/tessdata /usr/local/share/tessdata /opt/homebrew/share/tessdata; do
    if [ -f "$ocr_source/eng.traineddata" ]; then cp "$ocr_source/eng.traineddata" "$ocr_dir/eng.traineddata"; break; fi
  done
fi
tesseract --tessdata-dir "$ocr_dir" --list-langs | awk '$0=="chi_sim"{c=1} $0=="eng"{e=1} END{exit !(c&&e)}'
echo '本地中文/英文 OCR 已就绪，中文字库校验通过。'
