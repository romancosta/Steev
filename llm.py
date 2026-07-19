"""llm.py v3 — Gemini chain + Groq fallback (llama-3.3-70b-versatile).

Contract unchanged: LLMClient(cfg).ask(text) -> str, .reset().

config.yaml llm section (unchanged, groq_model optional):
  provider: gemini
  models: [gemini-3.5-flash, gemini-3-flash, gemini-3.1-flash-lite]
  grounding: true
  groq_model: llama-3.3-70b-versatile   # optional override
  system_prompt: "..."
  timeout_s: 10
  max_context_turns: 6

Order: Gemini chain (grounded) -> Gemini chain (ungrounded) -> Groq (ungrounded,
no search). Groq only reached if all Gemini models are currently exhausted.
"""

import datetime
import logging
import os
import zoneinfo

log = logging.getLogger("steven.llm")

_PT = zoneinfo.ZoneInfo("America/Los_Angeles")


class LLMError(Exception):
    pass


def _next_pt_midnight() -> datetime.datetime:
    now = datetime.datetime.now(_PT)
    return (now + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


class LLMClient:
    def __init__(self, cfg: dict):
        from google import genai
        from google.genai import types
        self._types = types
        self.client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        self.models = cfg.get("models") or [cfg.get("model", "gemini-2.5-flash-lite")]
        self.grounding = bool(cfg.get("grounding", True))
        self.system_prompt = cfg.get("system_prompt", "You are Steven, a concise voice assistant. Answer in 1-3 short spoken sentences.")
        self.timeout_s = int(cfg.get("timeout_s", 10))
        self.max_turns = int(cfg.get("max_context_turns", 6))
        self.history = []
        self.exhausted = {}

        self.groq_model = cfg.get("groq_model", "llama-3.3-70b-versatile")
        groq_key = os.environ.get("GROQ_API_KEY")
        self.groq_client = None
        if groq_key:
            from groq import Groq
            self.groq_client = Groq(api_key=groq_key)
        else:
            log.warning("GROQ_API_KEY not set; Groq fallback disabled")

        log.info("LLM ready: gemini chain=%s grounding=%s groq=%s", self.models, self.grounding, bool(self.groq_client))

    def _available(self):
        now = datetime.datetime.now(_PT)
        for m in self.models:
            until = self.exhausted.get(m)
            if until and now < until:
                continue
            self.exhausted.pop(m, None)
            yield m

    def _config(self, grounded=True):
        t = self._types
        tools = [t.Tool(google_search=t.GoogleSearch())] if (self.grounding and grounded) else None
        return t.GenerateContentConfig(
            system_instruction=self.system_prompt,
            tools=tools,
            http_options=t.HttpOptions(timeout=self.timeout_s * 1000),
        )

    def ask(self, user_text: str) -> str:
        try:
            return self._ask(user_text, self.grounding)
        except LLMError:
            if self.grounding:
                log.warning("chain failed grounded; retrying ungrounded")
                try:
                    return self._ask(user_text, False)
                except LLMError:
                    pass
            return self._ask_groq(user_text)

    def _ask(self, user_text: str, grounded: bool) -> str:
        t = self._types
        contents = self.history + [t.Content(role="user", parts=[t.Part(text=user_text)])]
        last_err = None
        for model in self._available():
            try:
                resp = self.client.models.generate_content(
                    model=model, contents=contents, config=self._config(grounded))
                reply = (resp.text or "").strip()
                if not reply:
                    raise LLMError(f"{model}: empty response")
                self.history = contents + [t.Content(role="model", parts=[t.Part(text=reply)])]
                self.history = self.history[-2 * self.max_turns:]
                if model != self.models[0]:
                    log.warning("answered via fallback model %s", model)
                return reply
            except Exception as e:
                msg = str(e)
                if any(s in msg for s in ("429","RESOURCE_EXHAUSTED","404","NOT_FOUND","503","UNAVAILABLE")):
                    daily = "PerDay" in msg or "404" in msg or "NOT_FOUND" in msg
                    until = _next_pt_midnight() if daily else datetime.datetime.now(_PT) + datetime.timedelta(seconds=60)
                    self.exhausted[model] = until
                    log.warning("%s rate-limited; disabled until %s", model, until)
                    last_err = e
                    continue
                raise LLMError(f"gemini request failed: {msg}") from e
        raise LLMError(f"all gemini models exhausted: {last_err}")

    def _ask_groq(self, user_text: str) -> str:
        if not self.groq_client:
            raise LLMError("all models exhausted; groq unavailable")
        msgs = [{"role": "system", "content": self.system_prompt}]
        for c in self.history:
            role = "assistant" if c.role == "model" else "user"
            msgs.append({"role": role, "content": c.parts[0].text})
        msgs.append({"role": "user", "content": user_text})
        try:
            resp = self.groq_client.chat.completions.create(
                model=self.groq_model, messages=msgs, timeout=self.timeout_s)
            reply = (resp.choices[0].message.content or "").strip()
            if not reply:
                raise LLMError("groq: empty response")
            log.warning("answered via groq fallback (%s)", self.groq_model)
            t = self._types
            self.history = self.history + [
                t.Content(role="user", parts=[t.Part(text=user_text)]),
                t.Content(role="model", parts=[t.Part(text=reply)]),
            ]
            self.history = self.history[-2 * self.max_turns:]
            return reply
        except Exception as e:
            raise LLMError(f"groq request failed: {e}") from e

    def reset(self):
        self.history = []
