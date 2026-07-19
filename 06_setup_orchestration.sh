#!/usr/bin/env bash
# Phase 6 — verify all prior-phase pieces exist, then Steven is runnable.
set -e
cd "$(dirname "$0")"

echo "== checking module files =="
for f in wake.py stt.py llm.py tts.py state.py audio_io.py main.py config.yaml .env; do
  [ -f "$f" ] && echo "  ok  $f" || { echo "  MISSING $f"; MISSING=1; }
done

echo "== checking assets =="
for f in sounds/earcon.wav sounds/error.wav; do
  [ -f "$f" ] && echo "  ok  $f" || { echo "  MISSING $f (re-run Phase 5 earcon render)"; MISSING=1; }
done
ls models/ >/dev/null 2>&1 && echo "  ok  models/" || { echo "  MISSING models/"; MISSING=1; }

echo "== checking imports =="
python - <<'EOF'
import importlib
for m in ("sounddevice","vosk","openwakeword","piper","yaml","dotenv","numpy"):
    importlib.import_module(m); print(f"  ok  {m}")
EOF

# llm dep depends on provider in config.yaml
grep -q "provider: *gemini" config.yaml && python -c "import google.genai; print('  ok  google-genai')"

[ -n "$MISSING" ] && { echo "FIX MISSING ITEMS ABOVE FIRST"; exit 1; }
echo
echo "All checks passed. Run:  python main.py"
