from file_search.keywords import KeywordList


def test_add_splits_and_respects_quotes():
    kl = KeywordList()
    assert kl.add_text('alpha, "two words" beta') == ["alpha", "two words", "beta"]
    assert kl.items == ["alpha", "two words", "beta"]


def test_duplicates_ignored():
    kl = KeywordList()
    kl.add_text("a, b")
    assert kl.add_text("b, c, a") == ["c"]
    assert len(kl) == 3


def test_remove_clear_and_empty_input():
    kl = KeywordList()
    assert kl.add_text("  ,  ") == []
    kl.add_text("x y z")
    kl.remove("y")
    kl.remove("missing")
    assert kl.items == ["x", "z"]
    kl.clear()
    assert kl.items == []
