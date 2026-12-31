import io

import pytest
from conftest import TEXT, make_case
from PIL import Image

from ai_integration.data_processing.intake import to_pdf, verify
from schemas import Extraction


def test_quote_verification_and_phone_scrub():
    case = make_case("caller 9876543210 reported burglary")
    assert verify(case, TEXT).timeline[0].quote_verified is True
    assert "9876543210" not in case.retrieval_fields.sanitized_matching_text
    assert verify(case, "other text").timeline[0].quote_verified is False
    assert verify(case, "").timeline[0].quote_verified is None


def test_image_is_wrapped_and_junk_rejected():
    buf = io.BytesIO()
    Image.new("RGB", (20, 20)).save(buf, "PNG")
    assert to_pdf(buf.getvalue())[0].startswith(b"%PDF")
    with pytest.raises(ValueError):
        to_pdf(b"not a document")


def test_missing_and_bad_values_fall_back():
    case = Extraction.model_validate({
        "doc_metadata": None,
        "timeline": [{"event": None}, "junk"],
        "evidence": [{"item": "lock", "reliability": "high", "category": "unknown"}],
        "core_facts": {"instruments_or_weapons": "gas cutter", "time_window": None},
    })
    assert len(case.timeline) == 1
    assert (case.evidence[0].reliability, case.evidence[0].category) == ("High", "circumstantial")
    assert verify(case, "").retrieval_fields.sanitized_matching_text == "gas cutter"
    assert Extraction.model_validate({}) == Extraction()
