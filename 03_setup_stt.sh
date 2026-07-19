#!/usr/bin/env bash
# Phase 3 setup — Vosk STT for Steven. Run from /home/admin/steven with venv active.
set -euo pipefail

echo "[1/3] Installing vosk..."
pip install vosk

echo "[2/3] Downloading vosk-model-small-en-us-0.15 (~40 MB zip)..."
mkdir -p models
cd models
if [ ! -d vosk-model-small-en-us-0.15 ]; then
  wget -q --show-progress https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
  unzip -q vosk-model-small-en-us-0.15.zip
  rm vosk-model-small-en-us-0.15.zip
else
  echo "  model already present, skipping"
fi
cd ..

echo "[3/3] Verifying import + model load..."
python - <<'EOF'
from vosk import Model, SetLogLevel
SetLogLevel(-1)
m = Model("models/vosk-model-small-en-us-0.15")
print("OK: Vosk model loads.")
EOF

echo "Done. Run: python test_stt.py --stt-only   (then without the flag)"
