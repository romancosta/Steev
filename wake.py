"""wake.py — openWakeWord wrapper for Steven.

Replaces the Porcupine layer from the original spec (Picovoice free tier
discontinued). Interface kept minimal so Phase 6 orchestration only needs:

    wake = WakeDetector(cfg["wake"])
    if wake.process(frame):  # frame = np.int16, FRAME_SAMPLES long
        ...

Frames must be 16 kHz mono S16LE. openWakeWord expects 80 ms chunks
(1280 samples); audio_io should deliver that size in IDLE state.
"""
import logging

import numpy as np
from openwakeword.model import Model

log = logging.getLogger("steven.wake")

SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280  # 80 ms @ 16 kHz — required chunk size for oww


class WakeDetector:
    def __init__(self, cfg: dict):
        """cfg keys:
        model: pretrained name (e.g. "hey_jarvis") OR path to custom
               .tflite/.onnx (e.g. "models/hey_steve.tflite")
        threshold: activation score 0-1 (start 0.5; tune Phase 7)
        cooldown_frames: frames to ignore after a trigger (debounce)
        framework: "tflite" (default, fastest on Pi) or "onnx"
        """
        self.threshold = float(cfg.get("threshold", 0.5))
        self.cooldown_frames = int(cfg.get("cooldown_frames", 25))  # ~2 s
        self._cooldown = 0
        model = cfg["model"]
        self.model = Model(
            wakeword_models=[model],
            inference_framework=cfg.get("framework", "tflite"),
        )
        # oww keys predictions by model name (path stem for custom models)
        self.key = list(self.model.models.keys())[0]
        log.info("WakeDetector ready: model=%s threshold=%.2f", self.key, self.threshold)

    def process(self, frame: np.ndarray) -> bool:
        """Feed one 1280-sample int16 frame. Returns True on wake trigger."""
        if frame.dtype != np.int16 or len(frame) != FRAME_SAMPLES:
            raise ValueError(f"expected {FRAME_SAMPLES} int16 samples, got {frame.dtype}/{len(frame)}")
        score = self.model.predict(frame)[self.key]
        if self._cooldown > 0:
            self._cooldown -= 1
            return False
        if score >= self.threshold:
            log.info("Wake triggered (score=%.3f)", score)
            self._cooldown = self.cooldown_frames
            self.model.reset()  # clear internal buffers so echo doesn't retrigger
            return True
        return False

    def reset(self):
        self.model.reset()
        self._cooldown = 0
