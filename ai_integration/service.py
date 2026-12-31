"""AI_MODE: auto (default) | online | offline | off."""
import logging

from .matching_model.llm import GeminiLLM, LLMError
from .offline import OfflineAI

log = logging.getLogger(__name__)


class AIService:
    def __init__(self, settings):
        self.mode = settings.ai_mode if settings.ai_mode in ("auto", "online", "offline", "off") else "auto"
        self.online, self.local, self.error = None, OfflineAI(), None
        if self.mode in ("auto", "online"):
            try:
                self.online = GeminiLLM(settings)
            except Exception as exc:  # no key or library: the app must still start
                self.error = f"Online AI unavailable ({type(exc).__name__})"
                log.warning(self.error)
        # Vectors from different embedders must never share one index.
        self.uses_local_vectors = self.mode == "offline" or (self.mode == "auto" and not self.online)

    def _call(self, name, *args):
        if self.mode == "off":
            raise LLMError("AI is turned off (AI_MODE=off)")
        if self.online:
            try:
                return getattr(self.online, name)(*args)
            except Exception as exc:
                if self.mode == "online":
                    raise exc if isinstance(exc, LLMError) else LLMError(str(exc)[:200])
                log.warning("Online %s failed, using offline: %s", name, exc)
        elif self.mode == "online":
            raise LLMError(self.error or "Online AI unavailable")
        return getattr(self.local, name)(*args)

    def extract(self, pdf):
        return self._call("extract", pdf)

    def questions(self, missing):
        return self._call("questions", missing)

    def merge(self, case, qa):
        return self._call("merge", case, qa)

    def analyze(self, case, matches):
        return self._call("analyze", case, matches)

    def embed(self, text):
        if self.uses_local_vectors:
            return self.local.embed(text)
        if not self.online or self.mode == "off":
            raise LLMError("Embedding unavailable")  # search falls back to keywords
        return self.online.embed(text)
