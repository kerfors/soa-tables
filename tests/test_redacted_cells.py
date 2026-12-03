"""
Redacted cells (B47, decided 2026-12-03).

A cell wholly covered by a redaction box is transcribed as '[redacted in source]'
(prompt §6): something is printed there, so the cell is not empty. Resolution
types it 'redacted'. A partly covered cell keeps its visible text, with the
stamp where the box is, and keeps the type of that text.
"""
import json

import pytest

from soa_tables import config
from soa_tables.resolve import REDACTED_CELL_VALUE, classify_cell_value


def test_a_wholly_redacted_cell_is_typed_redacted():
    assert classify_cell_value("[redacted in source]") == "redacted"
    assert classify_cell_value(" [redacted in source] ") == "redacted"


@pytest.mark.parametrize("value, expected", [
    ("If positive at [redacted in source], or as clinically indicated", "conditional"),
    ("Day -34 [remainder redacted in source]", "timing_text"),
    ("[redacted in source] )", "other"),
    ("X", "marker"),
    ("", "empty"),
])
def test_a_partly_redacted_cell_keeps_the_type_of_its_text(value, expected):
    assert classify_cell_value(value) == expected


RESOLVED = sorted(config.COLLECTIONS_ROOT.glob("*/protocols/*/soa-tables/resolved/*_resolved.json"))


@pytest.mark.skipif(not RESOLVED, reason="needs the collections")
def test_redacted_type_and_stamp_agree_in_the_collections():
    wrong = []
    for path in RESOLVED:
        for cell in json.loads(path.read_text())["activity_schedule"]:
            if (cell["cell_value"].strip() == REDACTED_CELL_VALUE) != (cell["cell_value_type"] == "redacted"):
                wrong.append(f"{path.name}:{cell['row_position']}/{cell['column_position']}")
    assert wrong == []
