"""B35: soa_pages are physical positions in the file of record; soa_pages_physical gives the physical ranges where
a manifest's soa_pages are printed page numbers (usdm_data). tools/page_map.py physical_spans, and every pages.json
entry inside the declared ranges sits at the physical page the manifest gives for its document page.
"""

import json
import sys
from pathlib import Path

import pytest

from soa_tables import config

sys.path.insert(0, str(config.REPO_ROOT / "tools"))
import page_map  # noqa: E402


@pytest.mark.parametrize("soa_pages, soa_pages_physical, spans", [
    ("13-18", None, [(13, 18)]),
    ("13-18", "", [(13, 18)]),
    ("13-18", "  ", [(13, 18)]),
    ("10-11", "11-12", [(11, 12)]),
    ("16-18,85-87", "17-19,87-89", [(17, 19), (87, 89)]),
    ("5", "6", [(6, 6)]),
])
def test_physical_spans(soa_pages, soa_pages_physical, spans):
    assert page_map.physical_spans(soa_pages, soa_pages_physical) == spans


@pytest.mark.parametrize("soa_pages, soa_pages_physical", [
    ("10-11", "11-13"),                # length differs
    ("16-18,85-87", "17-19"),          # fewer ranges
    ("16-18", "17-18,20"),             # more ranges
    ("10-11", "12-11"),                # reversed
])
def test_physical_spans_refuses(soa_pages, soa_pages_physical):
    with pytest.raises(ValueError):
        page_map.physical_spans(soa_pages, soa_pages_physical)


def collections():
    return sorted(c for c, p in config.COLLECTIONS.items()
                  if c != "fixtures" and (Path(p).parent / "studies_protocols.xlsx").is_file())


def test_collections_found():
    if not collections():
        pytest.skip("collections not checked out")


def cases():
    out = []
    for collection in collections():
        for pages_json in sorted(Path(config.COLLECTIONS[collection]).glob("*/*_soa_pages/pages.json")):
            out.append(pytest.param(collection, pages_json, id=f"{collection}/{pages_json.parents[1].name}"))
    return out


@pytest.mark.parametrize("collection, pages_json", cases())
def test_manifest_physical_matches_pages_json(collection, pages_json):
    pytest.importorskip("openpyxl")
    study = pages_json.parents[1].name
    doc_spans = page_map.read_manifest(collection)[0][study]
    phys_spans = page_map.read_physical_manifest(collection)[study]
    physical_of = {d: p + (d - a)
                   for (a, b), (p, _) in zip(doc_spans, phys_spans) for d in range(a, b + 1)}
    checked = 0
    for e in json.loads(pages_json.read_text())["pages"]:
        if e["doc_page"] in physical_of:
            assert e["physical_page"] == physical_of[e["doc_page"]], e
            checked += 1
    assert checked, "no pages.json entry inside the declared ranges"
