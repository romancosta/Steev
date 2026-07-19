"""test_llm.py — Phase 4 acceptance test.

Modes:
  python test_llm.py                    # single canned request
  python test_llm.py --chat             # typed REPL (tests rolling context)
  python test_llm.py --voice            # full chain: wake -> STT -> LLM (text out)

Run from /home/admin/steven with venv active.
"""

import argparse
import logging
import os
import yaml
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
load_dotenv()

from llm import LLMClient, LLMError  # noqa: E402


def load_cfg():
    with open("config.yaml") as f:
        return yaml.safe_load(f)["llm"]


def single(llm):
    print(">> Who are you? Answer in one sentence.")
    print("<<", llm.ask("Who are you? Answer in one sentence."))


def chat(llm):
    print("Typed chat. Ctrl+C or empty line to exit.")
    while True:
        try:
            q = input(">> ").strip()
        except (KeyboardInterrupt, EOFError):
            break
        if not q:
            break
        try:
            print("<<", llm.ask(q))
        except LLMError as e:
            print("!! LLM error:", e)


def voice(llm):
    # Reuses Phase 2/3 components: wake detector + STT
    from wake import WakeDetector          # phase 2
    from stt import Transcriber            # phase 3
    import sounddevice as sd
    import queue
    import numpy as np

    cfg = yaml.safe_load(open("config.yaml"))
    frames = queue.Queue()

    def cb(indata, n, t, status):
        frames.put(bytes(indata))

    wd = WakeDetector(cfg["wake"])
    stt = Transcriber(cfg["stt"])
    print("Listening for wake word... (Ctrl+C to quit)")
    with sd.RawInputStream(samplerate=16000, blocksize=1280, dtype="int16",
                           channels=1, device=cfg["audio"]["mic_device"],
                           callback=cb):
        while True:
            frame = frames.get()
            if not wd.process(np.frombuffer(frame, dtype=np.int16)):
                continue
            print("[wake] speak now...")
            stt.begin()
            text = None
            while text is None:
                text = stt.feed(np.frombuffer(frames.get(), dtype=np.int16))
            if not text:
                print("[no speech]")
                continue
            print(">>", text)
            try:
                print("<<", llm.ask(text))
            except LLMError as e:
                print("!! LLM error:", e)
            print("Listening for wake word...")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--chat", action="store_true")
    p.add_argument("--voice", action="store_true")
    a = p.parse_args()

    if not os.environ.get("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY missing — check .env")
    llm = LLMClient(load_cfg())
    if a.voice:
        voice(llm)
    elif a.chat:
        chat(llm)
    else:
        single(llm)
