"""The benchmark's metrics (bench/metrics.py): exact values on small inputs."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

_PATH = Path(__file__).resolve().parent.parent / "bench" / "metrics.py"


def _load() -> ModuleType:
    if not _PATH.exists():
        pytest.skip("bench/ not shipped in this distribution")
    spec = importlib.util.spec_from_file_location("bench_metrics", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["bench_metrics"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def m() -> ModuleType:
    return _load()


# ------------------------------------------------------------ error rates
def test_cer_counts_edits_over_expected_length(m: ModuleType) -> None:
    assert m.cer("abcd", "abcd") == 0.0
    assert m.cer("abcd", "abxd") == 0.25
    assert m.cer("abcd", "") == 1.0
    assert m.cer("", "") == 0.0


def test_whitespace_runs_count_as_one_space(m: ModuleType) -> None:
    assert m.cer("كتب  العلم\nالنافع", "كتب العلم النافع") == 0.0


def test_wer_counts_word_edits(m: ModuleType) -> None:
    assert m.wer("ذهب الطالب إلى المكتبة", "ذهب الطالب الى المكتبة") == 0.25
    assert m.wer("a b c", "c b a") == pytest.approx(2 / 3)
    assert m.wer("a b", "a b extra") == 0.5


def test_distance_is_symmetric_and_exact(m: ModuleType) -> None:
    assert m.distance("kitten", "sitting") == 3
    assert m.distance("sitting", "kitten") == 3
    assert m.distance(["a", "b"], ["b"]) == 1


# ------------------------------------------------------------ numbers and dates
def test_numbers_are_compared_in_ascii_digits(m: ModuleType) -> None:
    assert m.numbers("في ١٤٤٦/٠٤/٠١ هـ المادة 12 و ۳٫٥") == ["1446/04/01", "12", "3.5"]


def test_number_recall_is_a_multiset_match(m: ModuleType) -> None:
    expected = "المبلغ 500 ريال و 500 ريال في 1446/04/01"
    assert m.number_recall(expected, expected) == (3, 3)
    assert m.number_recall(expected, "المبلغ 500 ريال في 1446/04/01") == (2, 3)
    assert m.number_recall(expected, "المبلغ 500 و 500 في 1446/01/04") == (2, 3)  # reordered date
    assert m.number_recall("لا أرقام", "1 2 3") == (0, 0)


# ------------------------------------------------------------ retrieval
def test_bm25_ranks_the_matching_passage_first(m: ModuleType) -> None:
    passages = ["القطط حيوانات أليفة", "نظام العمل يحدد ساعات العمل", "الطقس حار في الصيف"]
    index = m.BM25(passages)
    assert index.top("ساعات العمل", k=1) == [1]
    assert index.top("كلمة غير موجودة", k=3) == []


def test_bm25_prefers_rarer_terms(m: ModuleType) -> None:
    passages = ["العمل العمل", "العمل الإجازة", "العمل"]
    assert m.BM25(passages).top("الإجازة العمل", k=1) == [1]


def test_recall_at_k(m: ModuleType) -> None:
    ranked = [[3, 1, 2], [0, 4], []]
    gold = [{1}, {9}, {0}]
    assert m.recall_at_k(ranked, gold, k=1) == 0.0
    assert m.recall_at_k(ranked, gold, k=2) == pytest.approx(1 / 3)
    with pytest.raises(ValueError, match="same length"):
        m.recall_at_k(ranked, gold[:2], k=1)
