#!/usr/bin/env bash
set -uo pipefail

REPO_URL="${REPO_URL:-https://github.com/Mr4k17/wb-price-tracker.git}"
DIR="${DIR:-$HOME/wb-price-tracker}"
NM_ID="${1:-137731719}"

echo "=================================================="
echo " WB price parser - Termux quick test"
echo "=================================================="

echo
echo "==> Installing packages (python, git, curl, ca-certificates)"
pkg update -y >/dev/null 2>&1 || true
pkg install -y python git curl ca-certificates >/dev/null 2>&1 || true

if [ ! -d "$DIR/.git" ]; then
  echo "==> Cloning $REPO_URL"
  git clone "$REPO_URL" "$DIR" || { echo "Clone failed"; exit 1; }
else
  echo "==> Repo exists, updating"
  git -C "$DIR" pull --quiet 2>/dev/null || true
fi

cd "$DIR" || exit 1

echo "==> Preparing Python environment"
if python -m venv .venv 2>/dev/null; then
  # shellcheck disable=SC1091
  . .venv/bin/activate
else
  echo "   venv unavailable, using system Python"
fi

python -m pip install --upgrade pip >/dev/null 2>&1 || true
python -m pip install "httpx>=0.27,<1" >/dev/null 2>&1 || {
  echo "pip install httpx failed"; exit 1;
}

export WB_USE_PLAYWRIGHT=0

echo
echo "==> Public IP (what Wildberries sees)"
curl -s -m 12 https://api.ipify.org || echo "(ip check failed)"
echo

echo "==> WB access probe (nmId=$NM_ID)"
python -m scraper.probe "$NM_ID"
PROBE_EXIT=$?

echo
echo "==> Dry-run parser for all products in data/products.json"
python -m scraper.main --dry-run
RUN_EXIT=$?

echo
echo "=================================================="
echo " RESULT"
echo "=================================================="
if [ $PROBE_EXIT -eq 0 ] || [ $RUN_EXIT -eq 0 ]; then
  echo "PARSER WORKS on this network: prices were fetched."
  echo "Next: attach this device as a self-hosted runner (label 'wb')."
else
  echo "PARSER BLOCKED from this network (WB anti-bot 403/498)."
  echo "Try mobile data / another Wi-Fi, or use a residential proxy (WB_PROXY_URL)."
fi
echo "Probe exit=$PROBE_EXIT  Dry-run exit=$RUN_EXIT"
