"""Extraction schema 1.4 (B70): the rules on form that moved from the prompt to the schema.

The constraints (definitions/rules_1_4) apply only to files stamped 1.4; the published corpus is
stamped 1.0 to 1.3 and stays valid. Each test breaks one rule in a banked extraction."""

import copy
import importlib
import json
import sys

import jsonschema
import pytest

from soa_tables import config

SCHEMA = json.loads((config.REPO_ROOT / "schemas" / "soa-table-extraction.schema.json").read_text(encoding="utf-8"))
VALIDATOR = jsonschema.Draft7Validator(SCHEMA)
FIXTURE = (config.REPO_ROOT / "tests" / "fixtures" / "protocols" / "NCT03637764" / "soa-tables"
           / "extracted" / "NCT03637764_Table_02_extraction.json")


@pytest.fixture
def doc():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["schema_version"] = "1.4"
    return data


def grid_merged(d):
    cell = d["schedule_grid"][0]
    cell["is_merged_cell"] = True
    cell.pop("merged_cell_range", None)


def grid_range_only(d):
    cell = d["schedule_grid"][0]
    cell["is_merged_cell"] = False
    cell["merged_cell_range"] = "2:3"


def location(d, **kw):
    loc = d["annotations"][0]["marker_locations"][0]
    loc.pop("column_position", None)
    loc.update(kw)


def synthesized(d, property_type, name):
    prop = d["schedule_properties"][0]
    prop["property_type"] = property_type
    prop["property_name"] = name
    prop["hierarchical_level"] = None
    prop["property_name_source"]["synthesized"] = True


BREAKS = {
    "track without label": lambda d: d["table_metadata"].update(table_type="track"),
    "label without track": lambda d: d["table_metadata"].update(table_type="main_soa", track_label="A"),
    "continuation without parent": lambda d: d["table_metadata"].update(table_type="continuation"),
    "property_type missing": lambda d: d["schedule_properties"][0].pop("property_type"),
    "hierarchical_level missing": lambda d: d["schedule_properties"][0].pop("hierarchical_level"),
    "property_comment empty": lambda d: d["schedule_properties"][0].update(property_comment=""),
    "window with a level": lambda d: d["schedule_properties"][0].update(property_type="window", hierarchical_level=1),
    "synthesised name not the fixed name": lambda d: synthesized(d, "epoch", "Study Epoch"),
    "grid cell without value": lambda d: d["schedule_grid"][0].pop("cell_value"),
    "merged header cell without range": grid_merged,
    "range on an unmerged header cell": grid_range_only,
    "empty activity_schedule cell": lambda d: d["activity_schedule"][0].update(cell_value=""),
    "source_page missing": lambda d: d["activities"][0].pop("source_page"),
    "activity_name with leading space": lambda d: d["activities"][0].update(activity_name=" x"),
    "activity_name with double space": lambda d: d["activities"][0].update(activity_name="x  x"),
    "private-use character": lambda d: d["schedule_grid"][0].update(cell_value="\uf0b13"),
    "non-breaking hyphen": lambda d: d["annotations"][0].update(annotation_text="a\u2011b"),
    "abbreviation annotation": lambda d: d["annotations"][0].update(annotation_type="abbreviation"),
    "annotation without location": lambda d: d["annotations"][0].update(marker_locations=[]),
    "cell location without column": lambda d: location(d, location_type="schedule_cell"),
    "row location with column": lambda d: location(d, location_type="activity_name", column_position=2),
}


def test_the_fixture_is_valid_as_1_4(doc):
    VALIDATOR.validate(doc)


@pytest.mark.parametrize("name", BREAKS)
def test_a_broken_rule_fails_as_1_4_only(doc, name):
    BREAKS[name](doc)
    assert not VALIDATOR.is_valid(doc)
    old = copy.deepcopy(doc)
    old["schema_version"] = "1.3"
    VALIDATOR.validate(old)


@pytest.mark.parametrize("property_type, name", [("epoch", "Epoch"), ("period", "Period 2"), ("study_day", "Study Day"),
                                                 ("other", "Cycle length")])
def test_a_fixed_synthesised_name_is_valid(doc, property_type, name):
    synthesized(doc, property_type, name)
    VALIDATOR.validate(doc)


def test_gate_fails_repo_prompt_output_with_an_older_stamp(doc, monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(config.REPO_ROOT / "tools"))
    sys.modules.pop("gate", None)
    gate = importlib.import_module("gate")
    doc["extraction_metadata"]["prompt_version"] = gate.PROMPT_VERSION
    path = tmp_path / FIXTURE.name

    def schema_findings(version):
        doc["schema_version"] = version
        path.write_text(json.dumps(doc), encoding="utf-8")
        return [level for name, level, _ in gate.check_table(path, SCHEMA, {})[0] if name == "1 schema"]

    assert schema_findings("1.4") == []
    assert schema_findings("1.3") == ["FAIL"]
    sys.modules.pop("gate", None)
