"""test_stt.py — Phase 3 acceptance test.

Full front-half pipeline: IDLE (wake word) -> LISTENING (Vosk) -> print
transcript -> back to IDLE. Ctrl+C to quit.

Run:  python test_stt.py [--stt-only]
  --stt-only  skip wake word; transcribe immediately (isolates STT issues)

Prints CPU% and RSS every 10 s so you can verify budget (Vosk ~300 MB).
"""
import argparse
import queue
import sys
import time
import logging

import numpy as np
import sounddevice as sd

from stt import Transcriber, SAMPLE_RATE, FRAME_SAMPLES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("steven.test3")

CFG_STT = {
    "model_path": "models/vosk-model-small-en-us-0.15",
    "silence_ms": 800,
    "max_utterance_s": 15,
    "rms_threshold": 500,
}
CFG_WAKE = {"model": "hey_jarvis", "threshold": 0.5}  # interim phrase (Phase 2)

q: "queue.Queue[np.ndarray]" = queue.Queue(maxsize=100)


def cb(indata, frames, t, status):
    if status:
        log.warning("audio status: %s", status)
    try:
        q.put_nowait(indata[:, 0].copy())
    except queue.Full:
        pass  # drop rather than block the audio thread


def stats():
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        with open("/proc/loadavg") as f:
            load1 = f.read().split()[0]
        log.info("RSS %.0f MB | load1 %s", rss, load1)
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stt-only", action="store_true")
    args = ap.parse_args()

    stt = Transcriber(CFG_STT)
    wake = None
    if not args.stt_only:
        from wake import WakeDetector
        wake = WakeDetector(CFG_WAKE)

    state = "LISTENING" if args.stt_only else "IDLE"
    if state == "LISTENING":
        stt.begin()

    last_stats = time.monotonic()
    last_partial = ""

    with sd.InputStream(device="mic", samplerate=SAMPLE_RATE, channels=1,
                        dtype="int16", blocksize=FRAME_SAMPLES, callback=cb):
        log.info("Running. %s", "Speak now." if state == "LISTENING"
                 else "Say the wake word ('hey jarvis').")
        while True:
            frame = q.get()

            if state == "IDLE":
                if wake.process(frame):
                    print("\n*** WAKE ***  listening...")
                    stt.begin()
                    state = "LISTENING"

            elif state == "LISTENING":
                result = stt.feed(frame)
                p = stt.partial
                if p and p != last_partial:
                    print(f"\r  {p}", end="", flush=True)
                    last_partial = p
                if result is not None:
                    print(f"\n=== TRANSCRIPT: {result!r} ===\n")
                    last_partial = ""
                    if args.stt_only:
                        stt.begin()          # loop transcription forever
                    else:
                        state = "IDLE"
                        log.info("Back to IDLE. Say the wake word.")

            if time.monotonic() - last_stats > 10:
                stats()
                last_stats = time.monotonic()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
