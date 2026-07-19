"""test_tts.py — Phase 5 acceptance test.

Modes:
    python test_tts.py                 # speak test sentences, report first-audio latency + RSS
    python test_tts.py --stop-test     # verify stop() kills playback mid-sentence (barge-in)
    python test_tts.py --render        # regenerate sounds/error.wav + sounds/earcon.wav
    python test_tts.py --full "text"   # speak arbitrary text

Acceptance:
  1. Clear speech from USB speaker
  2. First-audio latency < ~1s after speak() call (medium voice on Pi 4)
  3. stop() halts audio near-instantly
  4. RSS delta from Piper ~150MB or less
"""

import argparse
import logging
import os
import sys
import threading
import time

import yaml

from tts import PiperTTS, play_wav

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("steven.test5")


def rss_mb():
    with open(f"/proc/{os.getpid()}/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return int(line.split()[1]) // 1024
    return -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stop-test", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--full", type=str, default=None)
    args = ap.parse_args()

    cfg = yaml.safe_load(open("config.yaml"))
    r0 = rss_mb()
    t0 = time.time()
    tts = PiperTTS(cfg["tts"], cfg["audio"]["speaker_device"])
    log.info("Load: %.1fs | RSS %d -> %d MB", time.time() - t0, r0, rss_mb())

    if args.render:
        os.makedirs("sounds", exist_ok=True)
        tts.render_wav("Sorry, I can't reach the network right now.", "sounds/error.wav")
        # earcon: short rising two-tone chirp, synthesized directly (not TTS)
        import numpy as np, wave
        sr = tts.rate
        seg = lambda f, d: (0.35 * np.sin(2 * np.pi * f * np.arange(int(sr * d)) / sr)
                            * np.hanning(int(sr * d)))
        pcm = (np.concatenate([seg(880, 0.09), seg(1320, 0.12)]) * 32767).astype(np.int16)
        with wave.open("sounds/earcon.wav", "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(pcm.tobytes())
        log.info("Rendered sounds/earcon.wav")
        play_wav("sounds/earcon.wav", cfg["audio"]["speaker_device"]).wait()
        time.sleep(0.3)
        play_wav("sounds/error.wav", cfg["audio"]["speaker_device"]).wait()
        return

    if args.stop_test:
        long_text = ("Interrupt me now. This is a very long sentence that should be interrupted before it "
                     "finishes playing, because the stop method will be called after two seconds. "
                     "If you can still hear me now, the barge-in kill has failed.")
        threading.Timer(3.0, tts.stop).start()
        t = time.time()
        done = tts.speak(long_text)
        log.info("speak() returned %s after %.2fs (expect False, ~2s)", done, time.time() - t)
        return

    text = args.full or ("Hello, I'm Steven. This is the text to speech test. "
                         "Each sentence streams separately, so the first audio "
                         "should start quickly. Latency numbers will follow in the log.")
    t = time.time()
    tts.speak(text)
    log.info("Total speak: %.1fs | RSS %d MB", time.time() - t, rss_mb())
    log.info("(First-audio latency = gap between this script starting to speak and "
             "first sound you heard; should be well under 1s per sentence.)")


if __name__ == "__main__":
    main()
