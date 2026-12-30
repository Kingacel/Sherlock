from shared.schemas import Case, Match


def test_contracts():
    assert Case("1", "text").case_id == "1"
    assert Match("1", 0.5).score == 0.5
