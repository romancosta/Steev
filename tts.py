"""tts.py — Piper TTS wrapper (spec §1, §3).

Sentence-split streaming: synthesize per sentence, pipe raw PCM to aplay
so first audio starts before the full reply is synthesized.

Usage:
    tts = PiperTTS(cfg_tts, speaker_device)   # cfg_tts = config.yaml "tts" dict
    tts.speak("Hello there. How are you?")    # blocks until done (or stop())
    tts.stop()                                # barge-in: atomic kill, safe from any thread

Handles piper-tts 1.3+ (AudioChunk API) and 1.2 (synthesize_stream_raw).
"""

import logging
import re
import subprocess
import threading
import wave

log = logging.getLogger("steven.tts")

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


class PiperTTS:
    def __init__(self, cfg: dict, speaker_device: str):
        from piper import PiperVoice
        self.voice = PiperVoice.load(cfg["voice_path"])
        self.rate = self.voice.config.sample_rate  # lessac-medium = 22050
        self.device = speaker_device
        self._proc = None
        self._lock = threading.Lock()
        self._stopped = False
        log.info("Piper voice loaded: %s @ %dHz", cfg["voice_path"], self.rate)

    # ---------- synthesis ----------

    def _synth_bytes(self, text: str) -> bytes:
        """Return raw s16le mono PCM for text, across piper-tts API versions."""
        if hasattr(self.voice, "synthesize_stream_raw"):        # piper-tts 1.2
            return b"".join(self.voice.synthesize_stream_raw(text))
        chunks = self.voice.synthesize(text)                    # piper-tts >=1.3
        return b"".join(c.audio_int16_bytes for c in chunks)

    # ---------- playback ----------

    def _aplay(self) -> subprocess.Popen:
        return subprocess.Popen(
            ["aplay", "-q", "-D", self.device, "-t", "raw",
             "-f", "S16_LE", "-r", str(self.rate), "-c", "1"],
            stdin=subprocess.PIPE,
        )

    def speak(self, text: str):
        """Synthesize and play sentence-by-sentence. Returns True if completed,
        False if interrupted by stop()."""
        sentences = [s for s in _SENT_SPLIT.split(text.strip()) if s]
        if not sentences:
            return True
        self._stopped = False
        with self._lock:
            self._proc = self._aplay()
        try:
            for sent in sentences:
                if self._stopped:
                    return False
                pcm = self._synth_bytes(sent)
                if self._stopped:
                    return False
                try:
                    self._proc.stdin.write(pcm)
                    self._proc.stdin.flush()
                except (BrokenPipeError, ValueError):
                    return False  # killed mid-write by stop()
            try:
                self._proc.stdin.close()
                self._proc.wait(timeout=30)
            except Exception:
                pass
            return not self._stopped
        finally:
            with self._lock:
                self._proc = None

    def stop(self):
        """Barge-in: atomically kill playback. Safe from audio callback thread."""
        self._stopped = True
        with self._lock:
            if self._proc is not None:
                try:
                    self._proc.kill()
                except Exception:
                    pass

    # ---------- utilities ----------

    def render_wav(self, text: str, out_path: str):
        """Pre-render a WAV file (used for sounds/error.wav)."""
        pcm = self._synth_bytes(text)
        with wave.open(out_path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.rate)
            w.writeframes(pcm)
        log.info("Rendered %s (%.1fs)", out_path, len(pcm) / 2 / self.rate)


def play_wav(path: str, device: str):
    """Fire-and-forget WAV playback (earcon/error sounds)."""
    return subprocess.Popen(["aplay", "-q", "-D", device, path])
