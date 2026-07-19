"""main.py v2 — Steven orchestration.

Changes from v1:
- llm.ask(text) — llm.py owns history (Phase 4 as-built).
- Follow-up window: after a completed reply, listen 2s without wake word.
- Adaptive noise threshold: rolling ambient RMS measured in IDLE;
  stt threshold = clamp(3x ambient, 400..1500). Never sampled during
  wake/earcon/speech, so no contamination.
"""

import glob, random
import logging
import logging.handlers
import os
import threading
import time

import numpy as np
import yaml
from dotenv import load_dotenv

from audio_io import Mic, play_wav
from state import State, Machine
from wake import WakeDetector
from stt import Transcriber
from llm import LLMClient
from tts import PiperTTS

BASE = os.path.dirname(os.path.abspath(__file__))

FOLLOWUP_S = 2.5          # window to start a follow-up, no wake word
THRESH_MIN, THRESH_MAX = 400, 1500
AMBIENT_MULT = 3.0
EMA_ALPHA = 0.02          # slow ambient tracker (~4s to adapt)


def setup_logging(level: str):
    os.makedirs(os.path.join(BASE, "logs"), exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s")
    fh = logging.handlers.RotatingFileHandler(
        os.path.join(BASE, "logs", "steven.log"), maxBytes=2_000_000, backupCount=3)
    sh = logging.StreamHandler()
    for h in (fh, sh):
        h.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.addHandler(fh)
    root.addHandler(sh)


def rms(frame: np.ndarray) -> float:
    return float(np.sqrt(np.mean(frame.astype(np.float64) ** 2)))


class Steven:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.machine = Machine()
        self.mic = Mic(cfg["audio"]["mic_device"])
        self.speaker = cfg["audio"]["speaker_device"]
        self.wake = WakeDetector(cfg["wake"])
        self.stt = Transcriber(cfg["stt"])
        self.llm = LLMClient(cfg["llm"])
        self.tts = PiperTTS(cfg["tts"], self.speaker)
        self.greetings = glob.glob(os.path.join(BASE, "sounds", "greet*.wav"))
        self.error_wav = os.path.join(BASE, "sounds", "error.wav")
        self._speak_done = threading.Event()
        self._followup = False
        self.ambient = float(cfg["stt"].get("rms_threshold", 500)) / AMBIENT_MULT
        self.log = logging.getLogger("steven.main")

    # ---------- adaptive threshold ----------

    def _update_ambient(self, frame):
        r = rms(frame)
        if r < self.ambient * AMBIENT_MULT:      # only fold in quiet frames
            self.ambient = (1 - EMA_ALPHA) * self.ambient + EMA_ALPHA * r

    def _apply_threshold(self) -> float:
        t = max(THRESH_MIN, min(THRESH_MAX, self.ambient * AMBIENT_MULT))
        for attr in ("rms_threshold", "silence_threshold", "threshold"):
            if hasattr(self.stt, attr):
                setattr(self.stt, attr, t)
                break
        self.log.info("noise floor %.0f -> stt threshold %.0f", self.ambient, t)
        return t

    # ---------- state handlers ----------

    def idle(self) -> State:
        frame = self.mic.read()
        if frame is None:
            return State.IDLE
        self._update_ambient(frame)
        if self.wake.process(frame):
            self._apply_threshold()
            play_wav(random.choice(self.greetings), self.speaker)
            self.mic.drain()
            self.stt.begin()
            self._followup = False
            return State.LISTENING
        return State.IDLE

    def listening(self) -> State:
        if self._followup:
            # wait up to FOLLOWUP_S for speech to start; else back to idle
            deadline = time.time() + FOLLOWUP_S
            started = False
            thresh = self._apply_threshold()
            while time.time() < deadline:
                frame = self.mic.read(timeout=0.2)
                if frame is None:
                    continue
                if rms(frame) > thresh:
                    started = True
                    self.stt.begin()
                    res = self.stt.feed(frame)   # don't lose the first frame
                    if isinstance(res, str):
                        return self._route_transcript(res)
                    break
            self._followup = False
            if not started:
                self.log.info("no follow-up — idle")
                return State.IDLE
            # fall through to normal listening below

        frame = self.mic.read()
        if frame is None:
            return State.LISTENING
        result = self.stt.feed(frame)
        if result is None:
            return State.LISTENING
        return self._route_transcript(result)

    def _route_transcript(self, result: str) -> State:
        if result.strip() == "":
            self.log.info("empty utterance — idle")
            return State.IDLE
        self._transcript = result
        return State.THINKING

    def thinking(self) -> State:
        self.log.info("user: %s", self._transcript)
        try:
            reply = self.llm.ask(self._transcript)
        except Exception:
            self.log.exception("LLM request failed")
            play_wav(self.error_wav, self.speaker)
            return State.IDLE
        if not reply or not reply.strip():
            play_wav(self.error_wav, self.speaker)
            return State.IDLE
        self._reply = reply
        self.log.info("assistant: %s", reply[:200])
        self.mic.drain()
        return State.SPEAKING

    def speaking(self) -> State:
        self._speak_done.clear()

        def worker():
            try:
                self.tts.speak(self._reply)
            except Exception:
                self.log.exception("TTS failure")
            finally:
                self._speak_done.set()

        threading.Thread(target=worker, daemon=True).start()
        self.wake.reset()

        while not self._speak_done.is_set():
            frame = self.mic.read(timeout=0.2)
            if frame is None:
                continue
            if self.wake.process(frame):          # barge-in (known-flaky; revisit)
                self.log.info("barge-in: killing playback")
                self.tts.stop()
                self._speak_done.wait(timeout=3)
                play_wav(random.choice(self.greetings), self.speaker)
                self.mic.drain()
                self.stt.begin()
                self._followup = False
                return State.LISTENING

        self.mic.drain()
        self._followup = True                     # 2s wake-free follow-up window
        return State.LISTENING

    # ---------- loop ----------

    def run(self):
        self.mic.start()
        self.log.info("Steven up — say the wake word.")
        handlers = {
            State.IDLE: self.idle,
            State.LISTENING: self.listening,
            State.THINKING: self.thinking,
            State.SPEAKING: self.speaking,
        }
        try:
            while True:
                try:
                    nxt = handlers[self.machine.state]()
                    if nxt is not self.machine.state:
                        self.machine.to(nxt)
                except KeyboardInterrupt:
                    raise
                except Exception:
                    self.log.exception("unhandled error in %s — resetting", self.machine.state)
                    self.machine.reset()
                    self.mic.drain()
                    self._followup = False
                    time.sleep(0.5)
        except KeyboardInterrupt:
            self.log.info("shutdown requested")
        finally:
            self.tts.stop()
            self.mic.stop()


def main():
    load_dotenv(os.path.join(BASE, ".env"))
    with open(os.path.join(BASE, "config.yaml")) as f:
        cfg = yaml.safe_load(f)
    setup_logging(cfg.get("log", {}).get("level", "INFO"))
    Steven(cfg).run()


if __name__ == "__main__":
    main()
