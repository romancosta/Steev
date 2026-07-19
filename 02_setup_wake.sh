#!/usr/bin/env bash
# Steven — Phase 2: wake word setup. Run from /home/admin/steven.
set -euo pipefail
source venv/bin/activate

echo "== Ensuring openwakeword + tflite runtime =="
pip install openwakeword  # pulls tflite-runtime on ARM

echo "== Downloading pretrained models (feature extractors + keywords) =="
python - <<'EOF'
import openwakeword.utils as u
u.download_models()  # downloads melspectrogram/embedding models + all pretrained keywords
print("Models downloaded to openwakeword package resources.")
EOF

echo "Done. Run: python test_wake.py"
