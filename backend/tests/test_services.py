import io

import pytest
from conftest import TEXT, FakeLLM, make_case
from PIL import Image

from app.services.intake import to_pdf, verify
from app.services.matcher import HybridCaseIndex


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


def test_hybrid_search_ranks_and_persists(tmp_path):
    embed = FakeLLM().embed
    index = HybridCaseIndex(str(tmp_path), embed)
    assert index.search([], "anything") == []
    index.add([make_case(t, solved=True).model_dump() for t in ("online bank fraud", "gas cutter burglary")])
    reloaded = HybridCaseIndex(str(tmp_path), embed)
    top = reloaded.search(["gas cutter"], "gas cutter burglary", 1)[0]
    assert top["case"]["retrieval_fields"]["sanitized_matching_text"] == "gas cutter burglary"
