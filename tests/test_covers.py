"""
'covers' and 'cell_covers' (B49): a combined column that stands for a set of main columns, and per cell which of
them apply.

Case: NCT05020015 (cell_gene_therapy). Table 2 (main_soa, Biomarker Sampling) prints one column 'M2, M3, M4 and
M6' (position 11) over Table 1's separate M2, M3, M4, M6 columns (positions 12-15). Its 9 cells: 3 'X' (all four
by rule) and 6 subsets ('M2 and M6', 'M3 and M6', 'M2, M3 and M6') a person states. The entries below are written
for these tests on the real rows and columns; they are not the published decisions. Skipped without the
published resolved files.
"""
import copy
import json
from pathlib import Path

import jsonschema
import pytest

from soa_tables import config
from soa_tables.consolidate import consolidate_tables
from soa_tables.visualize import generate_consolidated_html

SCHEMAS = Path(__file__).parent.parent / "schemas"
PID = "NCT05020015"


def _published():
    if "cell_gene_therapy" not in config.COLLECTIONS:
        return []
    return config.find_resolved_files(PID, "cell_gene_therapy")


FILES = _published()
pytestmark = pytest.mark.skipif(not FILES, reason="needs the published NCT05020015 resolved files (cell_gene_therapy)")


def _schema(name: str) -> dict:
    return json.loads((SCHEMAS / name).read_text())


def _table(num: int) -> dict:
    return next(json.loads(f.read_text()) for f in FILES
                if json.loads(f.read_text())["table_metadata"]["table_number"] == num)


def _col(num: int, position: int, label: str = None) -> dict:
    found = next(c["composite_label"] for c in _table(num)["schedule_columns"] if c["column_position"] == position)
    return {"table_number": num, "column_position": position, "composite_label": found if label is None else label}


def _cell(num: int, activity_id: str, position: int, value: str = None, name: str = None) -> dict:
    t = _table(num)
    found_name = next(a["activity_name"] for a in t["activities"] if a["activity_id"] == activity_id)
    found_value = next(c["cell_value"] for c in t["activity_schedule"]
                       if c["activity_id"] == activity_id and c["column_position"] == position)
    return {"table_number": num, "activity_id": activity_id, "activity_name": found_name if name is None else name,
            "column_position": position, "cell_value": found_value if value is None else value}


M2, M3, M4, M6 = 12, 13, 14, 15  # Table 1 positions
COMBINED = 11                    # Table 2 position


def _covers(*positions) -> list:
    return [{"op": "covers", "source": _col(2, COMBINED), "target": _col(1, p)} for p in positions]


def _cell_covers(activity_id: str, *positions) -> dict:
    return {"op": "cell_covers", "source": _cell(2, activity_id, COMBINED), "target": [_col(1, p) for p in positions]}


def _entries(*entries: dict) -> list:
    return [{"id": f"ccorr-{i:03d}", **e, "reason": "test", "by": "test", "at": "2026-12-04T00:00:00Z"}
            for i, e in enumerate(entries, 1)]


def _doc(*entries: dict) -> dict:
    doc = {"schema_name": "soa-consolidation-corrections", "schema_version": "1.2", "protocol_id": PID,
           "corrections": _entries(*entries)}
    jsonschema.validate(doc, _schema("soa-consolidation-corrections.schema.json"))
    return doc


def _raw(*entries: dict) -> dict:
    """A sidecar not passed through the JSON schema, for the checks consolidation makes itself."""
    return {"schema_name": "soa-consolidation-corrections", "schema_version": "1.2", "protocol_id": PID,
            "corrections": _entries(*entries)}


# The six stated cells of Table 2 position 11, as printed
STATED = {"act-002": (M2, M6), "act-004": (M3, M6), "act-005": (M2, M3, M6),
          "act-006": (M3, M6), "act-007": (M2, M6), "act-009": (M3, M6)}
RULE = ("act-001", "act-008", "act-010")


def _full_doc() -> dict:
    return _doc(*_covers(M2, M3, M4, M6), *(_cell_covers(a, *p) for a, p in STATED.items()))


def _by_col(out: dict) -> dict:
    return {(s["table_num"], s["column_position"]): c
            for seg in out["timeline_segments"].values() for c in seg for s in c["source_columns"]}


def _xact(out: dict, activity_id: str) -> str:
    return next(ua["xact_id"] for ua in out["unified_activities"]
                for r in ua["source_refs"] if (r["table_num"], r["activity_id"]) == (2, activity_id))


def _cells(out: dict, xcol_id: str) -> dict:
    return {c["xact_id"]: c for c in out["schedule_matrix"] if c["xcol_id"] == xcol_id}


def test_covers_and_cell_covers_add_facts_without_moving_anything():
    plain = consolidate_tables(PID, FILES)
    out = consolidate_tables(PID, FILES, _full_doc())
    cols = _by_col(out)
    combined = cols[(2, COMBINED)]
    main = {p: cols[(1, p)]["xcol_id"] for p in (M2, M3, M4, M6)}
    assert combined["covers"] == [{"xcol_id": main[p], "correction_id": f"ccorr-00{i}"}
                                  for i, p in enumerate((M2, M3, M4, M6), 1)]
    for i, p in enumerate((M2, M3, M4, M6), 1):
        assert cols[(1, p)]["covered_by"] == [{"xcol_id": combined["xcol_id"], "correction_id": f"ccorr-00{i}"}]
    cells = _cells(out, combined["xcol_id"])
    assert len(cells) == 9
    for i, (activity_id, positions) in enumerate(STATED.items(), 5):
        assert cells[_xact(out, activity_id)]["covers"] == {
            "xcol_ids": [main[p] for p in positions], "basis": "stated", "correction_id": f"ccorr-{i:03d}"}
    for activity_id in RULE:
        assert cells[_xact(out, activity_id)]["covers"] == {
            "xcol_ids": [main[p] for p in (M2, M3, M4, M6)], "basis": "rule"}
    # D4: the cells stay in their own column as printed; nothing else changes
    strip = lambda m: [{k: v for k, v in c.items() if k != "covers"} for c in m]  # noqa: E731
    assert strip(out["schedule_matrix"]) == plain["schedule_matrix"]
    assert [c["xcol_id"] for seg in out["timeline_segments"].values() for c in seg] == \
        [c["xcol_id"] for seg in plain["timeline_segments"].values() for c in seg]
    assert out["schema_version"] == "1.10"
    jsonschema.validate(out, _schema("soa-tables-consolidated.schema.json"))


def test_an_unstated_cell_is_unknown_and_x_follows_the_rule():
    out = consolidate_tables(PID, FILES, _doc(*_covers(M2, M3, M4, M6), _cell_covers("act-002", M2, M6)))
    cells = _cells(out, _by_col(out)[(2, COMBINED)]["xcol_id"])
    assert cells[_xact(out, "act-002")]["covers"]["basis"] == "stated"
    assert "covers" not in cells[_xact(out, "act-004")]
    assert all(cells[_xact(out, a)]["covers"]["basis"] == "rule" for a in RULE)
    jsonschema.validate(out, _schema("soa-tables-consolidated.schema.json"))


@pytest.mark.parametrize("entries, message", [
    (_covers(M2), "covers 1 main column"),
    ([*_covers(M2, M3), {"op": "covers", "source": _col(2, COMBINED), "target": _col(1, M2)}], "already stated"),
    ([{"op": "covers", "source": _col(1, M2), "target": _col(2, COMBINED)},
      {"op": "covers", "source": _col(1, M3), "target": _col(2, COMBINED)}], "read after"),
    ([{"op": "covers", "source": _col(2, COMBINED), "target": _col(2, 10)},
      {"op": "covers", "source": _col(2, COMBINED), "target": _col(2, 9)}], "both in table 2"),
    ([*_covers(M2, M3), {"op": "covers", "source": _col(2, COMBINED, "M2-M6"), "target": _col(1, M4)}], "is labelled"),
    ([*_covers(M2, M3), {"op": "covers", "source": _col(2, COMBINED),
                         "target": {"table_number": 1, "activity_id": "act-001", "activity_name": "x"}}],
     "'covers' takes columns"),
    ([_cell_covers("act-002", M2, M6)], "has no 'covers' entries"),
    ([*_covers(M2, M3, M4, M6), {**_cell_covers("act-001", M2), "source": _cell(2, "act-001", COMBINED)}],
     "covers all covered columns by rule"),
    ([*_covers(M2, M3), _cell_covers("act-002", M2, M6)], "is not a column that"),
    ([*_covers(M2, M6), _cell_covers("act-002", M2, M2)], "named twice"),
    ([*_covers(M2, M6), _cell_covers("act-002", M2, M6), _cell_covers("act-002", M2)], "already stated"),
    ([*_covers(M2, M6), {**_cell_covers("act-002", M2, M6), "source": _cell(2, "act-002", COMBINED, "M2")}],
     "reads 'M2 and M6'"),
    ([*_covers(M2, M6), {**_cell_covers("act-002", M2, M6), "source": _cell(2, "act-002", COMBINED, name="x")}],
     "is named"),
    ([*_covers(M2, M6), {**_cell_covers("act-002", M2, M6), "source": {**_cell(2, "act-002", COMBINED),
                                                                         "activity_id": "act-003",
                                                                         "activity_name": "Blood (HLA and KIR typing)"}}],
     "hit 0 cells"),
    ([*_covers(M2, M6), {**_cell_covers("act-002", M2, M6), "target": [_col(1, M2, "M2"), _col(1, M6)]}],
     "is labelled"),
    ([*_covers(M2, M6), {"op": "cell_covers", "source": _col(2, COMBINED), "target": _col(1, M2)}],
     "'cell_covers' takes a cell"),
    ([*_covers(M2, M6), {"op": "covers", "source": _cell(2, "act-002", COMBINED), "target": [_col(1, M2)]}],
     "only 'cell_covers' takes"),
], ids=["one covered column", "pair twice", "target read after source", "same table", "source label mismatch", "covers with a row", "cell in a column without covers", "cell reads X",
        "target outside the covered set", "target twice", "cell twice", "value mismatch", "name mismatch",
        "empty cell", "target label mismatch", "cell_covers with columns", "covers with a cell"])
def test_a_wrong_covers_stops_consolidation(entries, message):
    # The table-type check is _check_column's, shared with 'within' (tested there); all three tables of this
    # protocol are main_soa.
    with pytest.raises(ValueError, match=message):
        consolidate_tables(PID, FILES, _raw(*entries))


def test_the_schema_ties_shapes_to_the_ops():
    schema = _schema("soa-consolidation-corrections.schema.json")
    for entry in ({"op": "covers", "source": _cell(2, "act-002", COMBINED), "target": _col(1, M2)},
                  {"op": "cell_covers", "source": _cell(2, "act-002", COMBINED), "target": _col(1, M2)},
                  {"op": "cell_covers", "source": _col(2, COMBINED), "target": [_col(1, M2)]},
                  {"op": "cell_covers", "source": _cell(2, "act-002", COMBINED), "target": []},
                  {"op": "keep", "source": _cell(2, "act-002", COMBINED), "target": _col(1, M2)}):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(_raw(entry), schema)


def test_the_consolidated_schema_ties_correction_id_to_stated():
    schema = _schema("soa-tables-consolidated.schema.json")
    out = consolidate_tables(PID, FILES, _full_doc())
    for basis, extra in (("rule", {"correction_id": "ccorr-005"}), ("stated", {})):
        broken = copy.deepcopy(out)
        cell = next(c for c in broken["schedule_matrix"] if c.get("covers", {}).get("basis") == basis)
        cell["covers"] = {k: v for k, v in cell["covers"].items() if k != "correction_id"}
        cell["covers"].update(extra)
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(broken, schema)


def _row_names() -> dict:
    return {(t["table_metadata"]["table_number"], a["activity_id"]): a["activity_name"]
            for t in (json.loads(f.read_text()) for f in FILES) for a in t["activities"]}


def test_view_shows_covers_and_the_cell_sets():
    doc = _doc(*_covers(M2, M3, M4, M6), _cell_covers("act-002", M2, M6))
    out = consolidate_tables(PID, FILES, doc)
    cols = _by_col(out)
    html = generate_consolidated_html(out, row_names=_row_names(), corrections_doc=doc)
    assert "main columns, stated in the sidecar" in html
    assert f"&#8614; {cols[(1, M2)]['xcol_id']}</span>" in html
    assert "applies to (stated, ccorr-005):" in html
    assert "applies to (X, all covered columns by rule):" in html
    assert "applies to: not stated" in html
    plain = generate_consolidated_html(consolidate_tables(PID, FILES), row_names=_row_names())
    assert "main columns, stated in the sidecar" not in plain
    assert "applies to" not in plain


# ---------------------------------------------------------------- RDF

def _rdf_case():
    R = pytest.importorskip("soa_tables.rdf")
    I = pytest.importorskip("soa_tables.identity")
    from soa_tables import visualize as V
    soa = FILES[0].parents[1]
    register = config.COLLECTIONS_ROOT.parent / "register.csv"
    sha = None
    if not (soa.parent / f"{PID}.pdf").is_file():
        import csv
        sha = next(r["sha256"] for r in csv.DictReader(register.open()) if r["protocol_key"] == PID)
    inp = dict(R.load_inputs(soa, sha256=sha))
    doc = _full_doc()
    inp["corrections_doc"] = doc
    inp["consolidated"] = consolidate_tables(PID, FILES, doc)
    row_names = {(r["table_metadata"]["table_number"], a["activity_id"]): a["activity_name"]
                 for r in inp["resolved"] for a in r["activities"]}
    inp["items"] = V.build_matches_model(inp["consolidated"], row_names, doc)["items"]
    ds = R.build_dataset(inp, "a" * 40, "b" * 40)
    minted = I.mint_all(inp["resolved"], inp["consolidated"], inp["items"], doc)
    return R, inp, ds, minted


def test_rdf_round_trip_and_shapes():
    R, inp, ds, minted = _rdf_case()
    pyshacl = pytest.importorskip("pyshacl")
    import rdflib
    trig = R.to_trig(ds)
    original = R.canonical(inp["consolidated"], inp["resolved"], minted)
    rebuilt = R.graph_to_json(R.parse_trig(trig))
    assert original == rebuilt, R.differences(original, rebuilt)
    g = R.transcription_graph(R.parse_trig(trig))
    shapes = rdflib.Graph().parse(R.SHAPES, format="turtle")
    conforms, _, text = pyshacl.validate(g, shacl_graph=shapes, ont_graph=shapes)
    assert conforms, text
    # 4 on the combined column, 6 stated cells (2+2+3+2+2+2 = 13 triples), 3 rule cells (3 x 4 = 12 triples)
    assert len(list(g.subject_objects(R.ST.coversColumn))) == 4 + 13 + 12
    ops = sorted(str(o) for o in g.objects(None, R.ST.op))
    assert ops.count(str(R.ST["DecisionOp-covers"])) == 4 and ops.count(str(R.ST["DecisionOp-cell_covers"])) == 6


def test_rdf_rule_cell_that_is_not_the_rule_stops():
    from rdflib import RDF
    R, inp, ds, minted = _rdf_case()
    g = R.transcription_graph(ds)
    cell = next(s for s, o in g.subject_objects(R.ST.coversColumn)
                if (s, RDF.type, R.ST.ConsolidatedCell) in g and not list(g.subjects(R.ST.decisionTarget, s)))
    g.remove((cell, R.ST.coversColumn, next(g.objects(cell, R.ST.coversColumn))))
    with pytest.raises(ValueError, match="not the rule"):
        R.graph_to_json(ds)


def test_rdf_cell_decision_without_triples_stops():
    R, inp, ds, minted = _rdf_case()
    g = R.transcription_graph(ds)
    cell = next(o for d in g.subjects(R.ST.op, R.ST["DecisionOp-cell_covers"]) for o in g.objects(d, R.ST.decisionTarget))
    g.remove((cell, R.ST.coversColumn, None))
    with pytest.raises(ValueError, match="no st:coversColumn"):
        R.graph_to_json(ds)


def test_rdf_column_covers_without_decision_stops():
    R, inp, ds, minted = _rdf_case()
    g = R.transcription_graph(ds)
    d = next(g.subjects(R.ST.op, R.ST["DecisionOp-covers"]))
    for t in list(g.triples((d, None, None))):
        g.remove(t)
    with pytest.raises(ValueError, match="st:coversColumn on columns and the 'covers' decisions disagree"):
        R.graph_to_json(ds)
