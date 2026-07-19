#!/usr/bin/env bash
# Run after .asoundrc is in place, to confirm both devices work at
# the 16kHz mono S16LE format Porcupine/Vosk require.
set -euo pipefail

echo "Recording 3s from 'mic'... speak now."
arecord -D mic -f S16_LE -r 16000 -c 1 -d 3 /tmp/steven_test.wav

echo "Playing back on 'speaker'..."
aplay -D speaker /tmp/steven_test.wav

echo "If you heard your own voice, audio routing is correct."
