# Steven — Raspberry Pi Voice Assistant

Wake-word voice assistant for Raspberry Pi 4B (4GB), Pi OS Lite 64-bit.
Stack: openWakeWord (custom "Hey Steve" ONNX model) → Vosk STT → Gemini (with Groq fallback) → Piper TTS (Norman voice). Runs as a systemd service.

## Requirements
- Pi 4B, Pi OS Lite 64-bit, user `admin`, project at `/home/admin/steven` (systemd unit assumes these paths)
- USB microphone + USB speaker
- Free API keys: Google Gemini (AI Studio), Groq

## Install
```bash
git clone https://github.com/romancosta/Steev.git ~/steven
cd ~/steven
./install.sh
nano .env        # paste GEMINI_API_KEY and GROQ_API_KEY
sudo systemctl start steven
```
Say **"Hey Steve"** and ask a question.

## Notes
- If USB card indices differ from a previous install, update `~/.asoundrc` device names (`arecord -l` / `aplay -l`) and re-run the mic gain line from install.sh with the right card number.
- Monitor: `journalctl -u steven -f`
- Stop the service before running test scripts (it holds the mic exclusively): `sudo systemctl stop steven`
- Config knobs (wake threshold, RMS threshold, timeouts, LLM chain) live in `config.yaml`.
