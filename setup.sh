#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo "[Super Girlfriend] Creating folder structure..."

mkdir -p \
  girlfriend/ai_models \
  girlfriend/commands \
  girlfriend/core \
  girlfriend/ui/assets/girl_sprites \
  girlfriend/ui/assets/sounds \
  girlfriend/data/vectors \
  girlfriend/data/logs \
  girlfriend/plugins/examples \
  girlfriend/utils \
  girlfriend/tests

touch girlfriend/data/logs/app.log 2>/dev/null || : > girlfriend/data/logs/app.log

if command -v python3 >/dev/null 2>&1; then
  PY=python3
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  echo "ERROR: Python not found. Install Python 3.10+."
  exit 1
fi

"$PY" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

chmod +x run.sh setup.sh 2>/dev/null || true

echo
echo "Done. Next: cp .env.example .env && python verify.py"
