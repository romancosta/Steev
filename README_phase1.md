# Phase 1 — Run Order

1. `scp` this whole folder to the Pi, e.g. into `/home/admin/steven/`.
2. `chmod +x *.sh`
3. `bash identify_audio_devices.sh` — note the card names for your USB mic and USB speaker.
4. Edit `asoundrc.template`: replace `MIC_CARD_NAME` / `SPK_CARD_NAME` with those names.
5. `cp asoundrc.template ~/.asoundrc`
6. `bash test_audio.sh` — confirms mic→speaker round trip at 16kHz mono (required by Porcupine/Vosk).
7. `cp .env.template .env` then fill in real keys, `chmod 600 .env`.
8. `bash 01_install_system.sh` — installs apt packages, creates `models/ sounds/ logs/`, builds the venv, installs `requirements.txt`.
9. `steven.service` and `config.yaml` are placed in `/home/admin/steven/` now but not touched further — `config.yaml` gets consumed starting Phase 4/6, `steven.service` gets enabled in Phase 8.

Not created yet (later phases): `main.py`, `state.py`, `audio_io.py`, `wake.py`, `stt.py`, `llm.py`, `tts.py`, model binaries under `models/`, earcon/error WAVs under `sounds/`.
