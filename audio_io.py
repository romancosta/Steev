"""audio_io.py — one mic stream feeding a frame queue; earcon playback (spec §3, §4).

Frame contract (Phase 2/3): 16 kHz mono int16, 1280-sample (80 ms) chunks.
Mic hardware can't do native 16k — the `mic` plug PCM from Phase 1 resamples,
so requesting samplerate=16000 through it works.

Callback thread only pushes frames; the state machine consumes from the queue.
If the queue backs up (consumer stalled), oldest frames are dropped with a warning.
"""

import logging
import queue
import subprocess

import numpy as np
import sounddevice as sd

log = logging.getLogger("steven.audio")

RATE = 16000
FRAME = 1280  # 80 ms


class Mic:
    def __init__(self, device: str, maxlen: int = 100):  # 100 frames = 8 s buffer
        self.device = device
        self.q: "queue.Queue[np.ndarray]" = queue.Queue(maxsize=maxlen)
        self._stream = None

    def _cb(self, indata, frames, t, status):
        if status:
            log.warning("mic status: %s", status)
        frame = indata[:, 0].copy()  # int16 mono
        try:
            self.q.put_nowait(frame)
        except queue.Full:
            try:
                self.q.get_nowait()  # drop oldest
                self.q.put_nowait(frame)
                log.warning("mic queue full — dropped a frame")
            except queue.Empty:
                pass

    def start(self):
        self._stream = sd.InputStream(
            device=self.device, samplerate=RATE, channels=1,
            dtype="int16", blocksize=FRAME, callback=self._cb,
        )
        self._stream.start()
        log.info("mic stream started on %s (%d Hz, %d-sample frames)", self.device, RATE, FRAME)

    def read(self, timeout: float = 1.0):
        """Next frame or None on timeout (lets the loop service shutdown/etc.)."""
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def drain(self):
        """Flush stale frames (e.g., audio captured during THINKING)."""
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass

    def stop(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None


def play_wav(path: str, device: str, block: bool = True):
    """Play a pre-rendered WAV (earcon/error) via aplay. Short files, so blocking is fine."""
    try:
        p = subprocess.Popen(["aplay", "-q", "-D", device, path])
        if block:
            p.wait(timeout=10)
    except Exception:
        log.exception("earcon playback failed: %s", path)
