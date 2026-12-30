import io
import re
import unicodedata

import fitz  # PyMuPDF
from PIL import Image

from schemas import Extraction

PHONE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")


def to_pdf(data: bytes) -> tuple[bytes, str]:
    """Return (pdf_bytes, text_layer). Raises ValueError for unusable files."""
    try:
        if data.startswith(b"%PDF"):
            with fitz.open(stream=data, filetype="pdf") as doc:
                return data, "\n".join(page.get_text() for page in doc)
        image = Image.open(io.BytesIO(data))
        if image.format not in ("JPEG", "PNG"):
            raise ValueError("Only PDF, JPG and PNG are supported")
        out = io.BytesIO()
        image.convert("RGB").save(out, "PDF")
        return out.getvalue(), ""
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Unreadable or unsupported file") from exc


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def verify(case: Extraction, raw_text: str) -> Extraction:
    """Deterministic checks: verbatim quotes and phone-number scrubbing."""
    haystack = _norm(raw_text)
    for item in [*case.timeline, *case.evidence]:
        quote = _norm(item.source_quote)
        item.quote_verified = (bool(quote) and quote in haystack) if haystack else None
    fields = case.retrieval_fields
    if not fields.sanitized_matching_text.strip():
        # Rebuild from fields that do not normally hold names or addresses.
        facts = case.core_facts
        parts = [*fields.bm25_keywords, case.classification.crime_category, case.classification.event_subtype,
                 facts.entry_exit_method, *facts.instruments_or_weapons]
        fields.sanitized_matching_text = " ".join(p for p in parts if p)
    fields.sanitized_matching_text = PHONE.sub("[removed]", fields.sanitized_matching_text)
    fields.bm25_keywords = [PHONE.sub("[removed]", k) for k in fields.bm25_keywords]
    return case
