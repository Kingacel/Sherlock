import pytest

from ai_integration.matching_model.llm import LLMError, overlay, parse


def test_bad_output_is_rejected():
    with pytest.raises(LLMError):
        parse("not json", dict)


def test_empty_values_never_erase_facts():
    assert overlay({"a": "x", "b": [1]}, {"a": None, "b": []}) == {"a": "x", "b": [1]}
