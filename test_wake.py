"""test_wake.py — Phase 2 acceptance test.

Runs continuous wake detection on the `mic` ALSA device and prints
triggers + per-second score peaks, plus CPU/RAM footprint every 10 s.

Usage (in venv, from /home/admin/steven):
    python test_wake.py                 # uses config.yaml wake section
    python test_wake.py --threshold 0.4 # override for tuning

Ctrl+C to stop. Acceptance: says the wake phrase from ~2 m away triggers
reliably; normal room speech does not.
"""
import argparse
import logging
import os
import queue
import time

import numpy as np
import sounddevice as sd
import yaml

from wake import WakeDetector, SAMPLE_RATE, FRAME_SAMPLES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

p = argparse.ArgumentParser()
p.add_argument("--threshold", type=float)
args = p.parse_args()

cfg = yaml.safe_load(open("config.yaml"))
wcfg = cfg["wake"]
if args.threshold is not None:
    wcfg["threshold"] = args.threshold

det = WakeDetector(wcfg)
q: "queue.Queue[np.ndarray]" = queue.Queue()

def cb(indata, frames, t, status):
    if status:
        print("audio status:", status)
    q.put(indata[:, 0].copy())

def rss_mb():
    with open(f"/proc/{os.getpid()}/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return int(line.split()[1]) / 1024
    return 0

stream = sd.InputStream(
    device=cfg["audio"]["mic_device"],
    samplerate=SAMPLE_RATE,
    channels=1,
    dtype="int16",
    blocksize=FRAME_SAMPLES,
    callback=cb,
)

print(f"Listening for '{det.key}' (threshold {det.threshold}). Ctrl+C to stop.")
peak, last_report, t0 = 0.0, time.time(), time.process_time()
triggers = 0
with stream:
    try:
        while True:
            frame = q.get()
            if det.process(frame):
                triggers += 1
                print(f"\n*** WAKE #{triggers} ***\n")
            peak = max(peak, (det.model.prediction_buffer[det.key] or [0])[-1])
            now = time.time()
            if now - last_report >= 10:
                cpu = (time.process_time() - t0) / (now - last_report) * 100
                print(f"[10s] peak score={peak:.3f}  cpu≈{cpu:.0f}% of one core  rss={rss_mb():.0f}MB  queue={q.qsize()}")
                peak, last_report, t0 = 0.0, now, time.process_time()
    except KeyboardInterrupt:
        print(f"\nStopped. Total triggers: {triggers}")
