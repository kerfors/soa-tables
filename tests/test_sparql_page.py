"""
The SPARQL page (soa_tables.sparql_page) and its example queries (schemas/rdf/queries/*.rq).

The page runs the queries in the browser with Oxigraph; here the same files run with rdflib:
- every query parses;
- the generated page embeds every query and the vocabulary unchanged, pins the Oxigraph version and leaves no
  placeholder;
- against the collections checkout (skipped when no TriG is built): every query returns rows over all TriG files,
  the doc-transcript graphs (structure, context, crosswalk, overrides, notes) and aspect graphs included (as the page loads them).
Counts are not fixed here: they change with the data. The browser check is the same counts on the page as rdflib's.
"""

import json

import pytest

from soa_tables import config
from soa_tables import sparql_page as S

rdflib = pytest.importorskip("rdflib")

QUERIES = S.load_queries()
QUERY_IDS = [q["name"] for q in QUERIES]
TRIGS = sorted(config.COLLECTIONS_ROOT.glob("*/protocols/*/soa-tables/rdf/*_facts.trig"))
STRUCTURE_TRIGS = sorted(p for g in S.DOC_TRANSCRIPT_GRAPHS
                         for p in config.COLLECTIONS_ROOT.glob(f"*/protocols/*/doc-transcript/rdf/*_{g}.trig"))
ASPECT_TRIGS = sorted(p for a in S.ASPECTS for p in config.COLLECTIONS_ROOT.glob(f"*/protocols/*/aspects/rdf/*_{a}.trig"))


@pytest.mark.parametrize("query", QUERIES, ids=QUERY_IDS)
def test_query_parses(query):
    from rdflib.plugins.sparql import prepareQuery
    prepareQuery(query["text"])


def test_page_embeds_every_query_and_pins_oxigraph():
    html = S.generate_sparql_page_html()
    assert f"https://cdn.jsdelivr.net/npm/oxigraph@{S.OXIGRAPH_VERSION}/web.js" in html
    assert "__OXIGRAPH_VERSION__" not in html and "__QUERIES_JSON__" not in html
    assert "__VOCABULARY_JSON__" not in html and "__VOCABULARY_GRAPH__" not in html and "__ASPECTS_JSON__" not in html
    assert "__DOC_TRANSCRIPT_GRAPHS_JSON__" not in html
    assert json.dumps(S.VOCABULARY.read_text(encoding="utf-8"), ensure_ascii=False).replace("</", "<\\/") in html  # B54
    for q in QUERIES:
        assert json.dumps(q["text"], ensure_ascii=False).replace("</", "<\\/") in html, q["name"]


@pytest.fixture(scope="module")
def dataset():
    if not TRIGS:
        pytest.skip("no TriG built in the collections checkout")
    ds = rdflib.Dataset()
    for path in TRIGS + STRUCTURE_TRIGS + ASPECT_TRIGS:
        ds.parse(path, format="trig")
    ds.graph(rdflib.URIRef(S.VOCABULARY_GRAPH)).parse(S.VOCABULARY, format="turtle")  # as the page loads it
    return ds


@pytest.mark.parametrize("query", QUERIES, ids=QUERY_IDS)
def test_query_returns_rows_on_the_collections(query, dataset):
    assert len(list(dataset.query(query["text"]))) > 0
