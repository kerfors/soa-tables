"""
The IRI resolver page docs/404.html on the soa-tables Pages site.

GitHub Pages serves docs/404.html for any missing path; the page renders IRIs under identity.BASE from the published
TriG in the browser. What can be checked here, without a browser:
- the page uses the same Oxigraph version as the SPARQL page, and the same base as identity.py;
- every register IRI is under the base;
- the routing rule against the collections TriG (skipped when none is built): every IRI under the base that a TriG
  states something about, or links to, is the protocol's study IRI or starts with its file IRI -- the two ways the
  page finds a protocol in register.csv. A new IRI kind outside the rule fails here.
"""

import csv
import re

import pytest

from soa_tables import config, identity
from soa_tables.sparql_page import OXIGRAPH_VERSION

rdflib = pytest.importorskip("rdflib")

PAGE = config.REPO_ROOT / "docs" / "404.html"
REGISTER = config.COLLECTIONS_ROOT.parent / "register.csv"
TRIGS = sorted(config.COLLECTIONS_ROOT.glob("*/protocols/*/soa-tables/rdf/*_facts.trig"))
TERMS = identity.BASE + "terms/"


def page_text():
    return PAGE.read_text(encoding="utf-8")


def test_page_pins_the_same_oxigraph_as_the_sparql_page():
    pins = re.findall(r"cdn\.jsdelivr\.net/npm/oxigraph@([^/]+)/web\.js", page_text())
    assert pins == [OXIGRAPH_VERSION]


def test_page_base_is_the_identity_base():
    assert re.findall(r'const BASE = "([^"]+)";', page_text()) == [identity.BASE]


def test_page_versions_term_pages_by_commit():
    """B56 (a): ?commit= is taken only as 40 lowercase hex, the shapes are read at that commit, and term links carry
    the commit in view (the page's own, or the graph's st:codeCommit on an instance page)."""
    text = page_text()
    assert "/^[0-9a-f]{40}$/.test(commitParam)" in text
    assert 'SHAPES.replace("/main/", `/${c}/`)' in text
    assert "get(shapesAt(termCommit))" in text
    assert '`?commit=${termCommit}`' in text and 'iri.startsWith(BASE + "terms/")' in text
    assert "terms/codeCommit> ?c" in text


def test_page_renders_releases():
    """B57: {B}dataset and {B}dataset/{version} come from the committed descriptions on the collections site."""
    text = page_text()
    assert 'iri === BASE + "dataset" || iri.startsWith(BASE + "dataset/")' in text
    assert "`${COLL}releases/${version}/dataset.ttl`" in text and "`${COLL}releases/index.ttl`" in text


def page_queries():
    """Every SPARQL query the page sends: the template literals passed to store.query, with ${INCOMING_CAP + 1} as a
    number and every other ${...} as a term IRI."""
    out = []
    for q in re.findall(r"store\.query\(`(.*?)`\)", page_text(), re.S):
        q = q.replace("${INCOMING_CAP + 1}", "301")
        out.append(re.sub(r"\$\{[^}]*\}", TERMS + "TableType", q))
    return out


def test_page_queries_found():
    assert len(page_queries()) >= 4


@pytest.mark.parametrize("n", range(len(page_queries())))
def test_page_query_parses_and_declares_its_prefixes(n):
    """Oxigraph stops on an undeclared prefix, rdflib does not (it binds rdf:, rdfs:, xsd: … by default), so the
    prefixes are checked here: every prefix a query uses is declared in it."""
    from rdflib.plugins.sparql import prepareQuery
    q = page_queries()[n]
    prepareQuery(q)
    body = re.sub(r'<[^>]*>|"[^"]*"', " ", q)
    declared = set(re.findall(r"PREFIX\s+([A-Za-z]*):", q))
    used = set(re.findall(r"(?<![\w:])([A-Za-z][\w-]*):[A-Za-z_]", body)) - {"PREFIX"}
    assert used <= declared, f"undeclared prefixes {sorted(used - declared)} in: {q[:120]}"


def register_rows():
    if not REGISTER.is_file():
        pytest.skip(f"no register.csv at {REGISTER.parent}")
    with REGISTER.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_register_iris_are_under_the_base():
    for r in register_rows():
        assert r["study_iri"].startswith(identity.BASE + "study/"), r
        assert r["file_iri"].startswith(identity.BASE + "sha256/"), r


@pytest.mark.parametrize("trig", TRIGS, ids=[f"{t.parents[4].name}/{t.parents[2].name}" for t in TRIGS])
def test_every_iri_under_the_base_routes_to_its_protocol(trig):
    row = {(r["collection"], r["protocol_key"]): r for r in register_rows()}[(trig.parents[4].name, trig.parents[2].name)]
    ds = rdflib.Dataset()
    ds.parse(trig, format="trig")
    iris = {str(t) for s, _, o, _ in ds.quads() for t in (s, o)
            if isinstance(t, rdflib.URIRef) and str(t).startswith(identity.BASE) and not str(t).startswith(TERMS)}
    unrouted = sorted(i for i in iris
                      if i != row["study_iri"] and i != row["file_iri"] and not i.startswith(row["file_iri"] + "/"))
    assert unrouted == []
