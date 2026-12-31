"""Local, rule-based fallback. No network and no model. English keywords only."""
import hashlib
import io
import re

import fitz
import numpy as np

from schemas import Extraction

TOOLS = ["gas cutter", "crowbar", "knife", "iron rod", "duplicate key", "screwdriver", "gun", "rope", "hammer"]
VEHICLES = ["motorcycle", "scooter", "car", "van", "lorry", "autorickshaw", "bicycle"]
CRIMES = ["burglary", "theft", "robbery", "assault", "fraud", "murder", "kidnapping", "arson", "cheating"]
METHODS = ["lock", "shutter", "window", "rear door", "roof", "wall", "otp", "phishing"]


def found(words, text):
    return [w for w in words if re.search(rf"\b{re.escape(w)}\b", text, re.I)]


def first(pattern, text):
    m = re.search(pattern, text, re.I)
    return m.group(1).strip() if m else None


class OfflineAI:
    def extract(self, pdf: bytes) -> Extraction:
        with fitz.open(stream=io.BytesIO(pdf), filetype="pdf") as doc:
            text = "\n".join(page.get_text() for page in doc)
        if not text.strip():
            from .matching_model.llm import LLMError
            raise LLMError("Offline mode cannot read scanned pages or photos. Use a PDF with selectable text.")
        keys = found(TOOLS + VEHICLES + CRIMES + METHODS, text)
        if not keys:
            return Extraction()
        lines = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", text) if found(keys, s)][:8]
        crime = next(iter(found(CRIMES, text)), None)
        missing = [name for name, ok in (("entry_exit_method", found(METHODS, text)),
                                         ("tools_vehicles_used", found(TOOLS + VEHICLES, text))) if not ok]
        return Extraction.model_validate({
            "doc_metadata": {
                "fir_number": first(r"FIR\s*(?:No\.?|Number)\s*[:\-]?\s*([\w/\-]+)", text),
                "police_station": first(r"Police Station\s*[:\-]\s*([^\n,.]+)", text),
                "applicable_sections": re.findall(r"(?:u/s|section)\s*(\d+[A-Z]?)", text, re.I),
            },
            "classification": {"crime_category": crime},
            "core_facts": {"instruments_or_weapons": found(TOOLS, text), "vehicles_used": found(VEHICLES, text)},
            "timeline": [{"step": i, "event": s, "source_quote": s} for i, s in enumerate(lines, 1)],
            "gap_check": {"missing_critical_fields": missing, "unverified_or_conflicting_claims": [
                "Extracted offline by keyword rules. Check and complete every field."]},
            # Only matched keywords: no names or addresses can leak into the search text.
            "retrieval_fields": {"bm25_keywords": keys, "sanitized_matching_text": " ".join(keys)},
        })

    def questions(self, missing):
        return [f"Please add details on: {m.replace('_', ' ')}" for m in missing[:5]]

    def merge(self, case: dict, qa: list[dict]) -> Extraction:
        merged = Extraction.model_validate(case or {})
        answers = " ".join(q.get("answer_text") or "" for q in qa)
        facts, fields = merged.core_facts, merged.retrieval_fields
        facts.modus_operandi_summary = " ".join(filter(None, [facts.modus_operandi_summary, answers]))
        extra = found(TOOLS + VEHICLES + METHODS, answers)
        fields.bm25_keywords = list(dict.fromkeys(fields.bm25_keywords + extra))
        fields.sanitized_matching_text = " ".join(dict.fromkeys([fields.sanitized_matching_text, *extra])).strip()
        merged.gap_check.missing_critical_fields = []
        return merged

    def analyze(self, case: dict, matches: list[dict]) -> str:
        timeline = "\n".join(f"- {t.get('event', '')}" for t in case.get("timeline") or []) or "- None recorded"
        rows = "\n".join(
            f"- Match {i}: {(m['case']['historical_resolution'] or {}).get('breakthrough_resolution') or 'no resolution text'}"
            for i, m in enumerate(matches, 1)) or "- No case was retrieved."
        return ("OFFLINE SUMMARY (template, no AI reasoning)\n\n"
                f"1. Case summary\n{timeline}\n\n2. Matched cases\n{rows}\n\n"
                "3. Action plan\n- Verify the facts against the FIR and review each match by hand.\n\n"
                "4. Blind spots\n- Keyword matching can miss paraphrases and non-English text.")

    def embed(self, text: str) -> np.ndarray:
        vec = np.zeros(768, dtype="float32")
        for word in re.findall(r"\w+", text.lower()):
            vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % 768] += 1
        return vec
