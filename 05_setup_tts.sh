#!/usr/bin/env bash
# Phase 5: install Piper + download voice + update config
set -euo pipefail
cd "$(dirname "$0")"
source venv/bin/activate

pip install piper-tts

VOICE_DIR=models/piper
mkdir -p "$VOICE_DIR"
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium"
for f in en_US-lessac-medium.onnx en_US-lessac-medium.onnx.json; do
  [ -f "$VOICE_DIR/$f" ] || wget -O "$VOICE_DIR/$f" "$BASE/$f"
done

# ensure config.yaml tts.voice_path is set
python - <<'EOF'
import yaml
cfg = yaml.safe_load(open("config.yaml"))
cfg.setdefault("tts", {})["voice_path"] = "models/piper/en_US-lessac-medium.onnx"
yaml.safe_dump(cfg, open("config.yaml", "w"), sort_keys=False)
print("config.yaml -> tts.voice_path set")
EOF

python -c "from piper import PiperVoice; print('piper import ok')"
echo "Phase 5 setup complete. Run: python test_tts.py --render  then  python test_tts.py"
