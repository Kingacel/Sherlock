import json

import numpy as np

from ..schemas import Extraction
from . import prompts

DIMS = 768


class GeminiLLM:
    def __init__(self, settings):
        from google import genai
        from google.genai import types

        self.s, self.types = settings, types
        self.client = genai.Client()  # reads GEMINI_API_KEY

    def _generate(self, model, system, contents, schema=None):
        config = self.types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json" if schema else None,
            response_schema=schema,
        )
        return self.client.models.generate_content(model=model, contents=contents, config=config).text

    def extract(self, pdf: bytes) -> Extraction:
        part = self.types.Part.from_bytes(data=pdf, mime_type="application/pdf")
        out = self._generate(self.s.extract_model, prompts.EXTRACT, [part], Extraction)
        return Extraction.model_validate_json(out)

    def questions(self, missing: list[str]) -> list[str]:
        out = self._generate(self.s.extract_model, prompts.QUESTIONS, json.dumps(missing), list[str])
        return json.loads(out)[:5]

    def merge(self, case: dict, qa: list[dict]) -> Extraction:
        body = json.dumps({"case": case, "qa": qa}, ensure_ascii=False)
        out = self._generate(self.s.extract_model, prompts.MERGE, body, Extraction)
        return Extraction.model_validate_json(out)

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
