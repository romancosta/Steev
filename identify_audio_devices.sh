#!/usr/bin/env bash
# Run this with both USB mic and USB speaker plugged in.
# Note the NAME after "card N:" (e.g. "Device", "USB_Audio") for each —
# that name goes into .asoundrc. Names persist across reboots; card
# index numbers do not, which is why we pin by name.

echo "== Capture (mic) devices =="
arecord -l
echo
echo "== Playback (speaker) devices =="
aplay -l
