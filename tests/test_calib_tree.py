"""tools/calib_tree.py: the calibration tree takes the verified extraction where present, under the raw
name, plus the study's reports (B51)."""

import importlib
import sys

import pytest

from soa_tables import config

sys.path.insert(0, str(config.REPO_ROOT / "tools"))
calib_tree = importlib.import_module("calib_tree")


def make_collection(root, name, study):
    ext = root / name / "protocols" / study / "soa-tables" / "extracted"
    ext.mkdir(parents=True)
    return ext


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    ext = make_collection(tmp_path, "c", "S1")
    (ext / "S1_Table_01_extraction.json").write_text('{"v": "raw"}\n')
    (ext / "S1_Table_01_extraction.verified.json").write_text('{"v": "verified"}\n')
    (ext / "S1_Table_01_corrections.json").write_text('{"corrections": []}\n')
    (ext / "S1_Table_02_extraction.json").write_text('{"v": "raw only"}\n')
    (ext / "S1_extraction_log.md").write_text("log\n")
    (ext / "S1_flowcharts_extraction_log.md").write_text("flow log\n")
    (ext / "S1_extraction_viewer.html").write_text("html\n")
    monkeypatch.setitem(config.COLLECTIONS, "c", tmp_path / "c" / "protocols")
    return tmp_path


def test_verified_taken_under_raw_name(corpus):
    out = corpus / "calib"
    assert calib_tree.build(out, ["c"]) == (1, 2, 1)
    assert (out / "S1" / "S1_Table_01_extraction.json").read_text() == '{"v": "verified"}\n'
    assert (out / "S1" / "S1_Table_02_extraction.json").read_text() == '{"v": "raw only"}\n'
    assert sorted(p.name for p in (out / "S1").iterdir()) == [
        "S1_Table_01_extraction.json", "S1_Table_02_extraction.json",
        "S1_extraction_log.md", "S1_flowcharts_extraction_log.md"]


def test_non_empty_out_is_refused(corpus):
    out = corpus / "calib"
    (out / "old").mkdir(parents=True)
    with pytest.raises(SystemExit, match="not empty"):
        calib_tree.build(out, ["c"])


def test_study_in_two_collections_is_refused(corpus, monkeypatch):
    ext = make_collection(corpus, "d", "S1")
    (ext / "S1_Table_01_extraction.json").write_text("{}\n")
    monkeypatch.setitem(config.COLLECTIONS, "d", corpus / "d" / "protocols")
    with pytest.raises(SystemExit, match="S1 is in more than one"):
        calib_tree.build(corpus / "calib", ["c", "d"])
