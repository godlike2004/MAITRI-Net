"""Layer 5B - adaptive conversational assistant.
Uses a local Ollama model when reachable (offline, pretrained), otherwise the rule-based
CBT-inspired fallback. Never requires internet or a cloud API."""
import random
import threading
import time

import httpx

from backend.config import settings
from backend.conversation import fallback
from backend.conversation import scripts_library as S

SYSTEM_PROMPT = (
    "You are MAITRI, a calm, warm supportive companion for an astronaut on a long mission. "
    "Use brief CBT-inspired supportive language (validate, gently reframe, suggest a small action). "
    "Keep replies under 70 words. You are not a clinician and must not diagnose; if the user mentions "
    "self-harm, urge them to contact the flight surgeon or crew immediately. "
    "Current sensor-based context (estimates only): {ctx}"
)


class ConversationEngine:
    """The LLM is only used once a background warm-up call has succeeded, so a cold model load
    (tens of seconds on CPU) never blocks the chat: until then the rule-based engine answers."""

    def __init__(self):
        self._ollama_ok = None      # model installed?
        self._warm = False          # model loaded in memory and answering
        self._warming = False
        self._checked = 0.0

    def ollama_available(self, force=False):
        if not force and self._ollama_ok is not None and time.time() - self._checked < 20:
            return self._ollama_ok and self._warm
        try:
            r = httpx.get(settings.ollama_url + "/api/tags", timeout=0.8)
            names = [m["name"] for m in r.json().get("models", [])]
            self._ollama_ok = any(n.startswith(settings.ollama_model) for n in names)
        except Exception:
            self._ollama_ok = False
            self._warm = False
        self._checked = time.time()
        if self._ollama_ok and not self._warm:
            self.warm_up()
        return self._ollama_ok and self._warm

    def warm_up(self):
        """Load the model in a background thread (keep_alive 30 min)."""
        if self._warming:
            return
        self._warming = True

        def run():
            try:
                httpx.post(settings.ollama_url + "/api/generate", timeout=180.0, json={
                    "model": settings.ollama_model, "prompt": "Hi", "stream": False, "keep_alive": "30m",
                    "options": {"num_predict": 1}})
                self._warm = True
            except Exception:
                self._warm = False
            finally:
                self._warming = False
        threading.Thread(target=run, daemon=True).start()

    def _ctx_str(self, ctx):
        parts = []
        if ctx.get("epi") is not None:
            parts.append(f"EPI={ctx['epi']:.2f} ({ctx.get('state')})")
        if ctx.get("emotion"):
            parts.append(f"facial emotion={ctx['emotion']}")
        if ctx.get("stress") is not None:
            parts.append(f"vocal stress={ctx['stress']:.2f}")
        if ctx.get("hr"):
            parts.append(f"HR~{ctx['hr']:.0f}bpm")
        return ", ".join(parts) or "no sensor data yet"

    def reply(self, text, ctx, history=None):
        """Returns dict(text, engine, action, latency_s)."""
        t0 = time.time()
        rule = fallback.respond(text, ctx)
        # Safety-critical and tool-like intents are always handled by the deterministic engine.
        if rule.get("crisis") or rule.get("action") == "breathing" or fallback.detect_intent(text) in ("grounding", "status"):
            return dict(text=rule["text"], engine="rule-based", action=rule.get("action"),
                        crisis=rule.get("crisis", False), latency_s=time.time() - t0)
        if self.ollama_available():
            try:
                msgs = [{"role": "system", "content": SYSTEM_PROMPT.format(ctx=self._ctx_str(ctx))}]
                for m in (history or [])[-6:]:
                    msgs.append({"role": "user" if m["role"] == "user" else "assistant", "content": m["text"]})
                msgs.append({"role": "user", "content": text})
                r = httpx.post(settings.ollama_url + "/api/chat", timeout=25.0, json={
                    "model": settings.ollama_model, "messages": msgs, "stream": False, "keep_alive": "30m",
                    "options": {"temperature": 0.6, "num_predict": 110}})
                out = r.json()["message"]["content"].strip()
                if out:
                    return dict(text=out, engine=f"ollama:{settings.ollama_model}", action=None,
                                latency_s=time.time() - t0)
            except Exception:
                self._ollama_ok = False
        return dict(text=rule["text"], engine="rule-based", action=rule.get("action"), latency_s=time.time() - t0)

    def quick(self, kind, ctx):
        if kind == "breathing":
            return dict(text=S.BREATHING["intro"], engine="rule-based", action="breathing")
        if kind == "grounding":
            return dict(text=S.GROUNDING, engine="rule-based", action=None)
        if kind == "status":
            return dict(text=fallback.status_text(ctx), engine="rule-based", action=None)
        if kind == "motivation":
            return dict(text=random.choice(S.MOTIVATION), engine="rule-based", action=None)
        raise ValueError(kind)
