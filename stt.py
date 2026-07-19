"""stt.py — Vosk streaming STT + endpointing for Steven.

Phase 6 contract:

    stt = Transcriber(cfg["stt"])
    stt.begin()                       # on IDLE->LISTENING (wake trigger)
    for frame in mic_frames:          # 1280-sample int16 @ 16 kHz (same as wake)
        result = stt.feed(frame)
        if result is not None:        # utterance ended (or timed out)
            text = result             # "" means timeout/nothing usable
            break

Endpointing per spec §3: Vosk final result + ~800 ms trailing silence
(RMS gate), OR hard timeout (15 s) -> returns whatever was captured.
"""
import json
import logging
import time

import numpy as np
from vosk import Model, KaldiRecognizer, SetLogLevel

log = logging.getLogger("steven.stt")

SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280  # matches wake.py; Vosk accepts any chunk size


class Transcriber:
    def __init__(self, cfg: dict):
        """cfg keys:
        model_path: e.g. models/vosk-model-small-en-us-0.15
        silence_ms: trailing-silence endpoint (default 800)
        max_utterance_s: hard timeout (default 15)
        rms_threshold: int16 RMS below this = silence (default 300; tune Phase 7)
        """
        SetLogLevel(-1)  # silence Vosk's stderr spam
        self.silence_ms = int(cfg.get("silence_ms", 800))
        self.max_s = float(cfg.get("max_utterance_s", 15))
        self.rms_threshold = float(cfg.get("rms_threshold", 300))
        t0 = time.monotonic()
        self.model = Model(cfg["model_path"])
        log.info("Vosk model loaded in %.1fs", time.monotonic() - t0)
        self.rec = None
        self._reset_session()

    # -- session lifecycle -------------------------------------------------
    def _reset_session(self):
        self._pieces = []          # finalized text segments
        self._t_start = None
        self._t_last_voice = None
        self._heard_voice = False

    def begin(self):
        """Call on wake trigger; arms a fresh utterance session."""
        # New recognizer each utterance: cheap (~ms) and guarantees clean state.
        self.rec = KaldiRecognizer(self.model, SAMPLE_RATE)
        self._reset_session()
        self._t_start = time.monotonic()
        self._t_last_voice = self._t_start
        log.debug("STT session started")

    # -- streaming ---------------------------------------------------------
    def feed(self, frame: np.ndarray):
        """Feed one int16 frame. Returns None while listening, or the final
        transcript string when the utterance has ended ("" if nothing usable).
        """
        now = time.monotonic()

        # RMS silence gate
        rms = float(np.sqrt(np.mean(frame.astype(np.float64) ** 2)))
        if rms >= self.rms_threshold:
            self._t_last_voice = now
            self._heard_voice = True

        if self.rec.AcceptWaveform(frame.tobytes()):
            txt = json.loads(self.rec.Result()).get("text", "").strip()
            if txt:
                self._pieces.append(txt)

        # Endpoint 1: heard speech, then trailing silence >= silence_ms,
        # and Vosk has finalized at least something.
        silent_ms = (now - self._t_last_voice) * 1000
        if self._heard_voice and silent_ms >= self.silence_ms and self._pieces:
            return self._finalize()

        # Endpoint 2: hard timeout
        if now - self._t_start >= self.max_s:
            log.warning("STT hard timeout (%.0fs)", self.max_s)
            return self._finalize()

        # Endpoint 3: never heard voice within silence window * 5 (~4s of
        # pure silence after wake) -> give up early instead of waiting 15s.
        if not self._heard_voice and silent_ms >= self.silence_ms * 5:
            log.info("No speech after wake; aborting session")
            return self._finalize()

        return None

    def _finalize(self) -> str:
        # Flush any partial Vosk is still holding
        txt = json.loads(self.rec.FinalResult()).get("text", "").strip()
        if txt:
            self._pieces.append(txt)
        out = " ".join(self._pieces).strip()
        log.info("Transcript: %r", out)
        self._reset_session()
        return out

    @property
    def partial(self) -> str:
        """Current partial hypothesis (for test/debug display)."""
        if self.rec is None:
            return ""
        return json.loads(self.rec.PartialResult()).get("partial", "")
