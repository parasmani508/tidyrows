#!/usr/bin/env bash
# ===== One-click run for Mac / Linux =====
set -e
cd "$(dirname "$0")"

echo "Setting up (first run only)..."
python3 -m venv venv 2>/dev/null || true
source venv/bin/activate

pip install -r requirements.txt

echo ""
echo "============================================"
echo "  Server starting..."
echo "  Open this in your browser:  http://localhost:8000"
echo "  Press Ctrl+C here to stop."
echo "============================================"
echo ""

uvicorn app:app --reload --port 8000
