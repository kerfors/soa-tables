"""
Review page — the extraction against its rendered source pages.

PDF-free tests run on the banked NCT04677179 fixture; the tests that need the
collection's PDF (page geometry, column mapping, the full build) skip when the
usdm_data collection is not checked out beside the code, as test_page_geometry
does. The one fact pinned against the corpus is the tiled-table column map:
NCT04677179 Table 2 prints V10-V19 on its first page and V20-V29 on a later
one, so page column c is NOT column_position c+1 — the map must be read from
the header row, and the mark check that ignored this reported 63 false rows.
"""
import json
import shutil
from pathlib import Path

import pytest

from soa_tables import config
from soa_tables.review_page import (_across_tables, _column_map, _markers, build_review_model,
                                  render_review_html)

FIXTURE = Path(__file__).parent / "fixtures" / "protocols" / "NCT04677179" / "soa-tables"
SOA_PDF = config.find_soa_pdf("NCT04677179", "usdm_data") if "usdm_data" in config.COLLECTIONS else None
SOA_PAGES = SOA_PDF.parent / "NCT04677179_soa_pages" if SOA_PDF else None
needs_pdf = pytest.mark.skipif(
    not (shutil.which("pdftoppm") and SOA_PDF), reason="needs poppler and the usdm_data PDFs")
needs_pages = pytest.mark.skipif(
    not (SOA_PAGES and (SOA_PAGES / "pages.json").exists()),
    reason="needs the pre-rendered NCT04677179_soa_pages (tools/page_map.py --render)")


def test_markers_are_split_from_the_comma_separated_string():
    assert _markers("n3") == ["n3"]
    assert _markers("a, b ,c") == ["a", "b", "c"]
    assert _markers(None) == [] and _markers("") == []


def test_across_tables_reads_folds_from_the_consolidated_golden():
    cons = json.loads((FIXTURE / "consolidated" / "NCT04677179_consolidated.json").read_text())
    across = _across_tables(cons)
    multi = [ua for ua in cons["unified_activities"] if len(ua["source_refs"]) > 1]
    assert len(across["folds"]) == len(multi)
    fold = next(f for f in across["folds"] if f["name"] == "Concomitant medications")
    assert [s["table"] for s in fold["sources"]] == [1, 2, 3, 4]
    assert fold["status"] == "exact"
    assert "review_queue" not in across        # matches are decided in the consolidated view (item 28b)
    assert _across_tables(None) == {"folds": [], "stats": {}}


@needs_pdf
def test_column_map_is_read_from_the_header_row_on_a_tiled_table():
    from soa_tables.page_grid import page_grid, page_words
    ext = json.loads((FIXTURE / "extracted" / "NCT04677179_Table_02_extraction.json").read_text())
    props = {p["row_position"]: p for p in ext["schedule_properties"]}
    grid = {}
    for g in ext["schedule_grid"]:
        grid.setdefault(g["row_position"], {})[g["column_position"]] = g["cell_value"]
    # PDF page 8 = document page 24 (first page of Table 2), page 12 = its V20-V29 tile.
    first = _column_map(page_grid(SOA_PDF, 8), page_words(SOA_PDF, 8), props, grid)
    later = _column_map(page_grid(SOA_PDF, 12), page_words(SOA_PDF, 12), props, grid)
    assert first[2] == "header" and later[2] == "header"
    assert first[1][1:11] == list(range(2, 12))     # V10..V19 -> column positions 2..11
    assert later[1][1:11] == list(range(12, 22))    # V20..V29 -> column positions 12..21
    assert first[1][11] is None                     # the Comment column carries no visit
    assert 1 in first[0].values()                   # the visit-number band was found


def _one_band_page(label: str, cells: list[str]):
    """A synthetic page: one row band, a label column and one column per cell text."""
    from soa_tables.page_grid import PageGrid, Word
    columns = [(10.0 * c, 10.0 * c + 10) for c in range(len(cells) + 1)]
    g = PageGrid(page=1, dpi=72, width_pt=columns[-1][1], height_pt=10.0, columns=columns, rows=[(0.0, 10.0)])
    words = [Word(x0 + 1, 1.0, x1 - 1, 9.0, text) for (x0, x1), text in zip(columns, [label] + cells) if text]
    return g, words


def test_column_map_reads_no_column_from_a_value_the_header_row_repeats():
    g, words = _one_band_page("Day", ["D1", "D1", "D8"])
    props = {1: {"property_name": "Day"}}
    bands, col_map, method = _column_map(g, words, props, {1: {2: "D1", 3: "D1", 4: "D8"}})
    assert method == "header" and col_map == [None, None, None, 4]
    assert bands == {0: 1}


def test_column_map_out_of_order_or_only_repeated_values_is_ambiguous():
    props = {1: {"property_name": "Visit"}}
    g, words = _one_band_page("Visit", ["V3", "V2", "V1"])
    assert _column_map(g, words, props, {1: {2: "V1", 3: "V2", 4: "V3"}})[1:] == ([None] * 4, "ambiguous")
    g, words = _one_band_page("Visit", ["V1", "V1", "V1"])
    assert _column_map(g, words, props, {1: {2: "V1", 3: "V1", 4: "V1"}})[1:] == ([None] * 4, "ambiguous")


needs_nct03637764 = pytest.mark.skipif(
    not (shutil.which("pdftoppm") and "usdm_data" in config.COLLECTIONS
         and config.find_soa_pdf("NCT03637764", "usdm_data")),
    reason="needs poppler and the NCT03637764 SoA PDF")


@needs_nct03637764
def test_mark_check_on_a_header_row_that_repeats_its_values():
    """B23 29b. Table 2 document p.22: the page grid has more columns than the extraction and
    the header rows repeat their values, so only unique values place a column. Spans with a
    column the mapping could not read are not compared; no difference is left."""
    model = build_review_model("NCT03637764", "usdm_data")
    t2 = [t for t in model["tables"] if t["number"] == 2][0]
    page = [p for p in t2["pages"] if p["doc_page"] == 22][0]
    read = [c for c in page["col_map"] if c is not None]
    assert page["col_method"] == "header" and read == sorted(set(read)) and read
    assert t2["checks"]["mark_disagreements"] == []


needs_nct04573309 = pytest.mark.skipif(
    not (shutil.which("pdftoppm") and "usdm_data" in config.COLLECTIONS
         and config.find_soa_pdf("NCT04573309", "usdm_data")),
    reason="needs poppler and the NCT04573309 SoA PDF")


@needs_nct04573309
def test_marks_read_from_the_image_in_an_uncompared_span_are_set_aside_not_agreed():
    """Table 1 draws arrows as graphics over spans the column map reads only in part. Those
    marks are counted as set aside (not checked), not taken as agreeing with the page."""
    model = build_review_model("NCT04573309", "usdm_data")
    t1 = [t for t in model["tables"] if t["number"] == 1][0]
    assert t1["checks"]["marks_not_in_text"] == 31
    assert t1["checks"]["mark_disagreements"] == []


@needs_nct04573309
def test_mark_check_names_every_extracted_mark_once_and_agrees_with_the_checks_tab():
    """B63: the outcome file holds one entry per extracted mark; its counts are the Checks tab's
    (set aside = not compared, not in text layer); a value is compared only where presence agreed."""
    from collections import Counter
    model = build_review_model("NCT04573309", "usdm_data")
    assert [t["table_number"] for t in model["mark_check"]["tables"]] == [t["number"] for t in model["tables"]]
    for t, mc in zip(model["tables"], model["mark_check"]["tables"]):
        keys = [(x["row"], x["col"]) for x in mc["marks"]]
        assert len(keys) == len(set(keys)) == t["checks"]["marks"]
        by = Counter((x["presence"], x.get("reason")) for x in mc["marks"])
        diffs = t["checks"]["mark_disagreements"]
        assert by[("not_compared", "not_in_text_layer")] == t["checks"]["marks_not_in_text"]
        assert by[("differs", None)] == sum(1 for d in diffs if d["extracted"])
        assert len(mc["page_only"]) == sum(1 for d in diffs if not d["extracted"])
        assert all((x["value"] != "not_compared") == (x["presence"] == "agreed") for x in mc["marks"])
        assert all(("reason" in x) == (x["presence"] == "not_compared") for x in mc["marks"])
    t1 = model["mark_check"]["tables"][0]
    assert sum(1 for x in t1["marks"] if x.get("reason") == "not_in_text_layer") == 31
    assert "mark_checks" not in model["tables"][0] and "page_only" not in model["tables"][0]


def test_value_key_ignores_spacing_dash_kind_and_font_forms_not_case():
    from soa_tables.review_page import _value_key
    assert _value_key("40 mg") == _value_key("40\nmg") == "40mg"
    assert _value_key("D \u20135") == _value_key("D -5")
    assert _value_key("A,B (-2\uf0ae+3)") == _value_key("A,B (-2→+3)")
    assert _value_key("P02") != _value_key("P03")
    assert _value_key("x") != _value_key("X")


def test_page_value_drops_the_cells_own_markers_and_the_rows_annotation_words():
    from soa_tables.page_grid import Word
    from soa_tables.review_page import _page_value
    w = lambda x0, text: Word(x0, 1.0, x0 + 5, 9.0, text)
    assert _page_value([w(1, "X*,#")], ["*", "#"], set(), "X") == "X"
    assert _page_value([w(1, "P04"), w(7, "d,g")], ["d", "g"], set(), "P04") == "P04"
    assert _page_value([w(1, "X"), w(7, "seated")], [], {"seated"}, "X") == "X"
    assert _page_value([w(1, "X"), w(10, "seated")], [], {"seated"}, "X seated") == "X seated"
    assert _page_value([w(1, "X*")], [], set(), "X") == "X*"   # a marker the cell does not carry stays


@needs_nct03637764
def test_value_check_compares_codes_outside_the_mark_difference_count():
    """B23 29c. Table 2 document p.22 prints codes ('P02', 'P04') in marked cells; each mark both
    sides have is compared by value, and a value note never adds a mark difference."""
    model = build_review_model("NCT03637764", "usdm_data")
    t2 = [t for t in model["tables"] if t["number"] == 2][0]
    assert t2["checks"]["values_compared"] > 0
    assert [n for n in t2["checks"]["value_notes"] if n["doc_page"] == 22] == []
    assert t2["checks"]["mark_disagreements"] == []


@needs_nct03637764
def test_marker_carriers_list_every_element_that_carries_a_note_marker():
    """B23 7a. The 'take the alternative' draft for a note-scope call drafts an entry for every
    element that carries the note's marker; the model lists them with their markers as stored."""
    model = build_review_model("NCT03637764", "usdm_data")
    t2 = [t for t in model["tables"] if t["number"] == 2][0]
    ext = json.loads([f for f in config.find_extraction_files("NCT03637764", "usdm_data")
                      if "_Table_02_" in f.name][0].read_text())
    expected = sorted((target, e["row_position"], e.get("column_position") if target in ("activity_schedule", "schedule_grid") else None)
                      for target in ("activities", "activity_schedule", "schedule_properties", "schedule_grid")
                      for e in ext[target] if "j" in _markers(e.get("annotation_markers")))
    got = sorted((c["target"], c["match"]["row_position"], c["match"].get("column_position"))
                 for c in t2["marker_carriers"]["j"])
    assert got == expected and {c["target"] for c in t2["marker_carriers"]["j"]} >= {"activities", "activity_schedule"}
    assert all("j" in c["markers"] for c in t2["marker_carriers"]["j"])


def test_unreadable_pages_carry_the_audit_reason_first_reason_wins():
    from soa_tables.review_page import _unreadable_pages
    audit = {"pages_with_rotated_text": [1, 2], "pages_without_text_layer": [2, 3],
             "pages_without_grid": [3, 9]}
    out = _unreadable_pages(audit)
    assert sorted(out) == [1, 2, 3, 9]
    assert out[1].startswith("table printed rotated") and out[2].startswith("table printed rotated")
    assert out[3].startswith("no text layer") and out[9].startswith("no rule-line grid")
    assert _unreadable_pages({}) == {}


@needs_pdf
@needs_pages
def test_full_build_places_every_page_and_references_prerendered_images():
    model = build_review_model("NCT04677179", "usdm_data")
    assert [t["number"] for t in model["tables"]] == [1, 2, 3, 4]
    for t in model["tables"]:
        assert t["pages"], f"table {t['number']} has no pages"
        assert all(p["col_method"] == "header" for p in t["pages"])
        assert t["checks"]["rows_checked"] and t["checks"]["marks_checked"]
        assert t["checks"]["unreadable_pages"] == []
        assert t["checks"]["on_page_not_extracted"] == []
    # The one remaining mark difference is a detector artefact, not an extraction error:
    # on document page 36 a redacted (CCI) row's two marks land in the neighbouring
    # header band. Pinned so that a change in either direction is noticed.
    diffs = [(t["number"], d["row"], d["col"]) for t in model["tables"] for d in t["checks"]["mark_disagreements"]]
    assert diffs == [(3, 38, 4), (3, 38, 8)]
    html = render_review_html(model)
    assert "NCT04677179 — review of the SoA extraction" in html
    # Page images are the pre-rendered, stamped files beside the PDF, referenced
    # relative to the HTML in extracted/. page_frac maps the overlay onto the page
    # region only (the caption strip below it is synthetic).
    assert model["image_dir"] == "../../NCT04677179_soa_pages"
    for t in model["tables"]:
        for p in t["pages"]:
            assert p["img"] == f"../../NCT04677179_soa_pages/p{p['pdf_page']:02d}.png"
            assert (SOA_PAGES / f"p{p['pdf_page']:02d}.png").exists()
            assert 0.9 < p["page_frac"] < 1.0
    physical = {e["pdf_page"]: e["physical_page"] for e in json.loads((SOA_PAGES / "pages.json").read_text())["pages"]}
    assert all(p["physical_page"] == physical[p["pdf_page"]] for t in model["tables"] for p in t["pages"])
    assert "· physical pages " in html and " in NCT04677179.pdf ·" in html
    assert "</script>" in html and "<\\/" not in html.split("<script>")[0]


@needs_pdf
@needs_pages
def test_mark_check_catches_a_removed_and_an_added_mark(monkeypatch):
    """Negative control: the mark check must flag a mark the extraction lost and a mark it
    invented. NCT04677179 T1 'Informed consent' (row 6) is marked in column 2 only."""
    from soa_tables import review_page
    real_load = review_page._load

    def tampered(path):
        doc = real_load(path)
        if "Table_01_extraction" in path.name:
            cells = doc["activity_schedule"]
            cells[:] = [c for c in cells if (c["row_position"], c["column_position"]) != (6, 2)]
            cells.append({"table_number": 1, "row_position": 6, "column_position": 3,
                          "cell_value": "X", "source_range": ""})
            # A span with nothing printed under it is a difference too.
            for col in (5, 6):
                cells.append({"table_number": 1, "row_position": 6, "column_position": col,
                              "cell_value": "X", "source_range": "5:6"})
        return doc

    monkeypatch.setattr(review_page, "_load", tampered)
    model = build_review_model("NCT04677179", "usdm_data")
    t1 = [t for t in model["tables"] if t["number"] == 1][0]
    diffs = {(d["row"], d["col"]): (d["extracted"], d["on_page"]) for d in t1["checks"]["mark_disagreements"]}
    assert diffs == {(6, 2): (False, True), (6, 3): (True, False), (6, 5): (True, False), (6, 6): (True, False)}


needs_nct01847274 = pytest.mark.skipif(
    not (shutil.which("pdftoppm") and "usdm_data" in config.COLLECTIONS
         and config.find_soa_pdf("NCT01847274", "usdm_data")),
    reason="needs poppler and the NCT01847274 SoA PDF")


@needs_nct01847274
def test_mark_check_compares_a_merged_mark_once_over_its_span():
    """'Bone marrow aspirate and biopsy' prints one X across a merged cell; the extraction
    repeats it over the covered columns with source_range. That agrees with the page."""
    model = build_review_model("NCT01847274", "usdm_data")
    assert [d for t in model["tables"] for d in t["checks"]["mark_disagreements"]] == []


@pytest.mark.skipif(
    not (shutil.which("pdftoppm") and "misc_studies" in config.COLLECTIONS
         and config.find_soa_pdf("NCT03739203", "misc_studies")),
    reason="needs poppler and the misc_studies PDFs")
def test_a_pointer_down_whole_columns_is_shown_as_a_column_note():
    # NCT03739203 Table 4 (T2), p.85: grey cells merged over every activity row of the
    # Visit 1 and Visit 2 columns print a pointer; they are source notes pr1 / pr2 on the
    # header cells and the columns hold no mark (B5). The header-cell pointers of other
    # protocols sit on columns with marks and are not column notes (B46).
    model = build_review_model("NCT03739203", "misc_studies")
    notes = {t["number"]: t["column_notes"] for t in model["tables"]}
    assert notes[1] == {}
    assert sorted(notes[2]) == [2, 3]
    assert [n["marker"] for n in notes[2][2]] == ["pr1"]
    assert [n["marker"] for n in notes[2][3]] == ["pr2"]
    assert "td.mark.colnote" in render_review_html(model)
