"""tools/gate.py check 6b (B29): a mark-free row at a page top, at the level of the marked last row of
the previous page, and not a group row — a label cell split by the page break."""

import importlib
import json
import sys

import pytest

from soa_tables import config

sys.path.insert(0, str(config.REPO_ROOT / "tools"))

FIXTURE = (config.REPO_ROOT / "tests" / "fixtures" / "protocols" / "NCT03637764" / "soa-tables"
           / "extracted" / "NCT03637764_Table_01_extraction.json")


@pytest.fixture
def gate():
    sys.modules.pop("gate", None)
    yield importlib.import_module("gate")
    sys.modules.pop("gate", None)


def check6b(gate, tmp_path, data):
    path = tmp_path / FIXTURE.name
    path.write_text(json.dumps(data))
    schema = json.loads(gate.SCHEMA.read_text())
    findings, _ = gate.check_table(path, schema, {})
    return [(level, msg) for name, level, msg in findings if name == "6b page break"]


def act(row, page, level, name):
    return {"table_number": 1, "row_position": row, "source_page": page, "activity_name": name,
            "activity_name_source": {"cell_text": name, "indentation_level": level}}


def two_pages(rows, marked):
    """rows: (row, page, level, name); marked: rows that carry a mark."""
    data = json.loads(FIXTURE.read_text())
    data["table_metadata"]["page_start"], data["table_metadata"]["page_end"] = 14, 15
    data["activities"] = [act(*r) for r in rows]
    data["activity_schedule"] = [{"table_number": 1, "row_position": r, "column_position": 2, "cell_value": "X"}
                                 for r in marked]
    return data


SPLIT = [(29, 14, 0, "PK/PD Analyses"), (30, 14, 1, "Blood sampling for PK"), (31, 15, 1, "PD: plasma Cu"),
         (32, 15, 0, "Safety Assessments"), (33, 15, 1, "Urinalysis")]


def test_fixture_passes(gate, tmp_path):
    assert check6b(gate, tmp_path, json.loads(FIXTURE.read_text())) == []


def test_split_label_cell_is_reported(gate, tmp_path):
    hits = check6b(gate, tmp_path, two_pages(SPLIT, marked=[30, 33]))
    assert [level for level, _ in hits] == ["CHECK"]
    assert hits[0][1].startswith("row 31 'PD: plasma Cu' opens doc page 15 mark-free under row 30")


def test_row_with_its_own_marks_passes(gate, tmp_path):
    assert check6b(gate, tmp_path, two_pages(SPLIT, marked=[30, 31, 33])) == []


def test_group_row_at_page_top_passes(gate, tmp_path):
    rows = [(30, 14, 1, "Blood sampling for PK"), (31, 15, 1, "Safety"), (32, 15, 2, "Urinalysis")]
    assert check6b(gate, tmp_path, two_pages(rows, marked=[30, 32])) == []


def test_different_level_passes(gate, tmp_path):
    rows = [(30, 14, 1, "LY PK sample"), (31, 15, 0, "Participant Devices"), (32, 15, 0, "Diary")]
    assert check6b(gate, tmp_path, two_pages(rows, marked=[30, 32])) == []


def test_mark_free_previous_row_passes(gate, tmp_path):
    assert check6b(gate, tmp_path, two_pages(SPLIT, marked=[33])) == []
