"""dhad.tokens.report(): counts, ratios against a baseline, optional cost."""

from __future__ import annotations

from pathlib import Path

import pytest

import dhad


class Words:
    name = "words"

    def count(self, text: str) -> int:
        return len(text.split())


def test_counts_per_tokenizer() -> None:
    r = dhad.tokens.report("كتب الطالب الدرس", tokenizers=["chars", Words()])
    chars, words = r.stats
    assert (chars.tokenizer, chars.tokens, chars.characters) == ("chars", 16, 16)
    assert (words.tokenizer, words.tokens, words.words) == ("words", 3, 3)
    assert words.tokens_per_word == 1.0
    assert chars.baseline_tokens is None and chars.ratio_to_baseline is None and chars.cost is None


def test_ratio_to_an_english_baseline() -> None:
    (s,) = dhad.tokens.report("أ ب ج د", tokenizers=[Words()], baseline="a b").stats
    assert s.baseline_tokens == 2
    assert s.ratio_to_baseline == 2.0


def test_cost_only_with_a_price() -> None:
    one = dhad.tokens.report("أ ب", tokenizers=[Words(), "chars"], price_per_million=2.0)
    assert [s.cost for s in one.stats] == [pytest.approx(4e-6), pytest.approx(6e-6)]
    per = dhad.tokens.report("أ ب", tokenizers=[Words(), "chars"], price_per_million={"words": 1.0})
    assert [s.cost for s in per.stats] == [pytest.approx(2e-6), None]


def test_empty_text_has_zero_rates() -> None:
    (s,) = dhad.tokens.report("", tokenizers=["chars"]).stats
    assert (s.tokens, s.tokens_per_word, s.tokens_per_character) == (0, 0.0, 0.0)


@pytest.mark.parametrize("tokenizers", [[], "chars"])
def test_tokenizers_must_be_a_non_empty_list(tokenizers: object) -> None:
    with pytest.raises(ValueError):
        dhad.tokens.report("نص", tokenizers=tokenizers)  # type: ignore[arg-type]


def test_table_is_markdown_with_optional_columns() -> None:
    plain = dhad.tokens.report("أ ب", tokenizers=[Words()]).table()
    assert plain.splitlines()[0] == "| tokenizer | tokens | tokens/word | tokens/char |"
    full = dhad.tokens.report(
        "أ ب", tokenizers=[Words()], baseline="a", price_per_million=1
    ).table()
    assert "ratio" in full.splitlines()[0] and "cost" in full.splitlines()[0]
    assert full.splitlines()[2].startswith("| words | 2 | 1.00 |")


def test_parallel_sample() -> None:
    arabic, english = dhad.tokens.sample()
    assert any("ء" <= ch <= "ي" for ch in arabic)
    assert english.isascii()
    assert not any(ch.isdigit() for ch in arabic + english)  # no numbers, no claims


def test_prices_can_be_keyed_by_the_name_as_passed(tmp_path: Path) -> None:
    """Review finding: a price keyed by what the caller passed must apply."""
    from tokenizers import Tokenizer, models, pre_tokenizers

    tok = Tokenizer(models.WordLevel({"x": 0}, unk_token="x"))  # noqa: S106  (not a password)
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    path = str(tmp_path / "tokenizer.json")
    tok.save(path)
    (s,) = dhad.tokens.report("x", tokenizers=[path], price_per_million={path: 3.0}).stats
    assert s.tokenizer == "hf-file:tokenizer.json"
    assert s.cost == pytest.approx(3e-6)
