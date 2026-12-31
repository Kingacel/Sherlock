from conftest import FakeLLM, make_case

from ai_integration.retrieval.matcher import HybridCaseIndex


def test_hybrid_search_ranks_and_persists(tmp_path):
    embed = FakeLLM().embed
    index = HybridCaseIndex(str(tmp_path), embed)
    assert index.search([], "anything") == []
    index.add([make_case(t, solved=True).model_dump() for t in ("online bank fraud", "gas cutter burglary")])
    reloaded = HybridCaseIndex(str(tmp_path), embed)
    top = reloaded.search(["gas cutter"], "gas cutter burglary", 1)[0]
    assert top["case"]["retrieval_fields"]["sanitized_matching_text"] == "gas cutter burglary"


def test_broken_index_and_non_latin_text_do_not_crash(tmp_path):
    embed = FakeLLM().embed
    index = HybridCaseIndex(str(tmp_path), embed)
    case = make_case("മോഷണം", solved=True).model_dump()
    case["retrieval_fields"]["bm25_keywords"] = []
    index.add([case])
    assert index.search([], "മോഷണം")
    (tmp_path / "cases.json").write_text("{broken")
    broken = HybridCaseIndex(str(tmp_path), embed)
    assert broken.error and broken.search([], "x") == []
