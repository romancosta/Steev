#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "== System packages =="
sudo apt update
sudo apt install -y python3-venv python3-pip libasound2-dev alsa-utils libportaudio2 wget unzip

echo "== Python venv + deps =="
python3 -m venv venv
venv/bin/pip install --upgrade pip
venv/bin/pip install -r requirements.txt

mkdir -p models sounds logs

echo "== Vosk small model =="
if [ ! -d models/vosk-model-small-en-us-0.15 ]; then
  wget -q https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip -O /tmp/vosk.zip
  unzip -q /tmp/vosk.zip -d models/ && rm /tmp/vosk.zip
fi

echo "== Piper Norman voice =="
mkdir -p models/piper
if [ ! -f models/piper/en_US-norman-medium.onnx ]; then
  wget -q https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/norman/medium/en_US-norman-medium.onnx -O models/piper/en_US-norman-medium.onnx
  wget -q https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/norman/medium/en_US-norman-medium.onnx.json -O models/piper/en_US-norman-medium.onnx.json
fi

echo "== openWakeWord base models =="
venv/bin/python -c "from openwakeword.utils import download_models; download_models()"

echo "== ALSA config =="
cp asoundrc ~/.asoundrc

echo "== .env =="
[ -f .env ] || { cp .env.example .env && chmod 600 .env && echo ">> EDIT .env WITH YOUR API KEYS <<"; }

echo "== Mic gain (best effort; card index may vary) =="
amixer -c 1 sset Mic 100% cap 2>/dev/null || amixer -c 3 sset Mic 100% cap 2>/dev/null || echo "Set mic gain manually: amixer -c <card> sset Mic 100% cap"
sudo alsactl store || true

echo "== systemd service =="
sudo cp steven.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable steven

echo "Done. Edit .env with your API keys, then: sudo systemctl start steven"
