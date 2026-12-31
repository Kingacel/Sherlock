import json

import numpy as np

from schemas import Extraction

from . import prompts

DIMS = 768


class LLMError(RuntimeError):
    """The model call failed or returned something unusable."""


def parse(text: str, kind: type):
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise LLMError("Model returned invalid JSON") from exc
    if not isinstance(data, kind):
        raise LLMError("Model returned the wrong shape")
    return data


def overlay(old, new):
    """Apply new values on top of old ones; an empty new value never erases a fact."""
    if isinstance(old, dict) and isinstance(new, dict):
        return {k: overlay(old.get(k), new.get(k)) for k in old.keys() | new.keys()}
    return old if new in (None, "", [], {}) else new


class GeminiLLM:
    def __init__(self, settings):
        from google import genai
        from google.genai import types

        self.s, self.types = settings, types
        self.client = genai.Client()  # reads GEMINI_API_KEY

    def _generate(self, model, system, contents, schema=None):
        try:
            config = self.types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json" if schema else None,
                response_schema=schema,
            )
            text = self.client.models.generate_content(model=model, contents=contents, config=config).text
        except Exception as exc:
            raise LLMError(f"Model request failed ({type(exc).__name__}: {str(exc)[:200]})") from exc
        if not text:
            raise LLMError("Model returned nothing")
        return text

    def extract(self, pdf: bytes) -> Extraction:
        part = self.types.Part.from_bytes(data=pdf, mime_type="application/pdf")
        out = self._generate(self.s.extract_model, prompts.EXTRACT, [part], Extraction)
        return Extraction.model_validate(parse(out, dict))

    def questions(self, missing: list[str]) -> list[str]:
        out = self._generate(self.s.extract_model, prompts.QUESTIONS, json.dumps(missing), list[str])
        return [q for q in parse(out, list) if isinstance(q, str) and q.strip()][:5]

    def merge(self, case: dict, qa: list[dict]) -> Extraction:
        body = json.dumps({"case": case, "qa": qa}, ensure_ascii=False)
        new = parse(self._generate(self.s.extract_model, prompts.MERGE, body, Extraction), dict)
        merged = overlay(case, new)
        if isinstance(new.get("gap_check"), dict):
            merged["gap_check"] = new["gap_check"]  # an emptied gap list is a real update
        return Extraction.model_validate(merged)

    def analyze(self, case: dict, matches: list[dict]) -> str:
        body = json.dumps({"current_case": case, "retrieved_cases": matches}, ensure_ascii=False)
        return self._generate(self.s.reason_model, prompts.ANALYZE, body)

    def embed(self, text: str) -> np.ndarray:
        res = self.client.models.embed_content(
            model=self.s.embed_model,
            contents=text,
            config=self.types.EmbedContentConfig(output_dimensionality=DIMS),
        )
        return np.array(res.embeddings[0].values, dtype="float32")
