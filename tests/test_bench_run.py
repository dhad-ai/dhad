"""The benchmark runner (bench/run.py), without network: file:// URLs only."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

_PATH = Path(__file__).resolve().parent.parent / "bench" / "run.py"


@pytest.fixture(scope="module")
def run() -> ModuleType:
    if not _PATH.exists():
        pytest.skip("bench/ not shipped in this distribution")
    spec = importlib.util.spec_from_file_location("bench_run", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["bench_run"] = module
    spec.loader.exec_module(module)
    return module


def dataset(tmp_path: Path, source: Path, digest: str) -> Path:
    path = tmp_path / "dataset.json"
    item = {"id": "doc", "file": "doc.txt", "source_url": source.as_uri(), "sha256": digest,
            "license": "test", "pages": [1]}  # fmt: skip
    path.write_text(json.dumps([item]), encoding="utf-8")
    return path


def test_download_only_when_allowed_and_hash_checked(run: ModuleType, tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_bytes(b"content")
    good = hashlib.sha256(b"content").hexdigest()
    (doc,) = run.load_dataset(dataset(tmp_path, source, good))
    data = tmp_path / "data"
    with pytest.raises(SystemExit, match="--download"):
        run.fetch(doc, data, download=False)
    assert run.fetch(doc, data, download=True).read_bytes() == b"content"
    assert run.fetch(doc, data, download=False).exists()  # cached, hash checked again


def test_wrong_hash_is_rejected(run: ModuleType, tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_bytes(b"tampered")
    (doc,) = run.load_dataset(dataset(tmp_path, source, "0" * 64))
    with pytest.raises(SystemExit, match="does not match"):
        run.fetch(doc, tmp_path / "data", download=True)


def test_duplicate_ids_are_rejected(run: ModuleType, tmp_path: Path) -> None:
    item = {"id": "a", "file": "a", "source_url": "x", "sha256": "", "license": "", "pages": []}
    path = tmp_path / "d.json"
    path.write_text(json.dumps([item, item]), encoding="utf-8")
    with pytest.raises(ValueError, match="unique"):
        run.load_dataset(path)


def test_pages_without_output_score_as_missing(run: ModuleType) -> None:
    truth = {("d", 1): "المادة 5 في 1446/01/01", ("d", 2): "نص"}
    rows = run.score_pages(truth, {("d", 1): "المادة 5 في 1446/01/01"})
    assert [(r["page"], r["cer"], r["numbers_found"]) for r in rows] == [(1, 0.0, 2), (2, 1.0, 0)]
    assert run.summarize(rows)["numbers_total"] == 2


def test_search_normalization_can_change_retrieval(run: ModuleType) -> None:
    passages = {("d", 1): "إجازة الموظف السنوية", ("d", 2): "رواتب الموظفين"}
    questions = [{"question": "اجازة", "doc": "d", "pages": [1]}]
    assert run.retrieval(passages, questions, normalize=False)["recall@1"] == 0.0
    assert run.retrieval(passages, questions, normalize=True)["recall@1"] == 1.0


def test_an_image_has_no_text_layer_for_the_baseline(run: ModuleType, tmp_path: Path) -> None:
    image = tmp_path / "scan.jpg"
    image.write_bytes(b"\xff\xd8\xff")
    assert run.extract_pypdfium2(image, (1,)) == {1: ""}


def test_display_system_restores_lam_alef_stored_alef_first(run: ModuleType) -> None:
    swapped = "األداء"  # alef, hamza-alef, lam: as some PDFs store it
    assert run.display({("d", 1): swapped}) == {("d", 1): "الأداء"}
