"""
SPARQL Page Generator

Writes sparql.html at the collections repository root: a static page that
reads register.csv, fetches every protocol's TriG and loads it into an
in-browser Oxigraph store (WebAssembly, pinned from jsdelivr), with the
example queries in an editor. Where a protocol has published aspect graphs
(aspects/rdf/{protocol}_{aspect}.trig, doc-transcript; ASPECTS names them), they are loaded too, and so are
doc-transcript's graphs beside its structure graph (doc-transcript/rdf/{protocol}_{graph}.trig; DOC_TRANSCRIPT_GRAPHS). The example queries are the .rq files in
schemas/rdf/queries/, then those in doc-transcript's queries/ (sibling
checkout, config.DOC_TRANSCRIPT_ROOT; named doc-transcript/{stem}), embedded
in the page; tests/test_sparql_page.py runs the same files with rdflib. The vocabulary (the shapes file: terms, shapes and
the concept schemes of B54) is embedded too and loaded as graph
<urn:vocabulary>, so queries can show a concept's skos:notation. The page holds
no data and no timestamp: it changes only when the queries, the vocabulary, the
template or the Oxigraph version change.
"""

import json

from .base import PipelineStepBase
from . import config

OXIGRAPH_VERSION = "0.5.13"
QUERIES_DIR = config.REPO_ROOT / "schemas" / "rdf" / "queries"
DOC_TRANSCRIPT_QUERIES_DIR = config.DOC_TRANSCRIPT_ROOT / "queries"
TEMPLATE = config.PKG_DIR / "sparql_page.template.html"
VOCABULARY = config.REPO_ROOT / "schemas" / "rdf" / "soa-tables-facts.shacl.ttl"
VOCABULARY_GRAPH = "urn:vocabulary"
ASPECTS = ["activity_details", "activity_tests", "objectives_endpoints"]
# doc-transcript graphs beside the structure graph: printed context links, IRI crosswalk, reviewed overrides,
# printed notes (abbreviation entries, footnote references)
DOC_TRANSCRIPT_GRAPHS = ["structure", "context", "crosswalk", "overrides", "notes"]


def read_queries(folder, prefix="") -> list:
    """The .rq files of one folder, in file-name order: name, title (first comment line), text."""
    queries = []
    for path in sorted(folder.glob("*.rq")):
        text = path.read_text(encoding="utf-8")
        first = text.splitlines()[0]
        if not first.startswith("# "):
            raise ValueError(f"{path.name}: the first line must be a '# ' comment saying what the query answers")
        queries.append({"name": prefix + path.stem, "title": first[2:].strip(), "text": text})
    if not queries:
        raise ValueError(f"no .rq files in {folder}")
    return queries


def load_queries() -> list:
    """The example queries: soa-tables' own, then doc-transcript's (the sibling checkout must be present)."""
    return read_queries(QUERIES_DIR) + read_queries(DOC_TRANSCRIPT_QUERIES_DIR, "doc-transcript/")


def generate_sparql_page_html() -> str:
    """Build the page HTML from the template, the queries and the pinned Oxigraph version."""
    queries_json = json.dumps(load_queries(), ensure_ascii=False, indent=1).replace("</", "<\\/")
    vocabulary_json = json.dumps(VOCABULARY.read_text(encoding="utf-8"), ensure_ascii=False).replace("</", "<\\/")
    return (TEMPLATE.read_text(encoding="utf-8")
            .replace("__OXIGRAPH_VERSION__", OXIGRAPH_VERSION)
            .replace("__QUERIES_JSON__", queries_json)
            .replace("__VOCABULARY_GRAPH__", VOCABULARY_GRAPH)
            .replace("__ASPECTS_JSON__", json.dumps(ASPECTS))
            .replace("__DOC_TRANSCRIPT_GRAPHS_JSON__", json.dumps(DOC_TRANSCRIPT_GRAPHS))
            .replace("__VOCABULARY_JSON__", vocabulary_json))


class SparqlPageStep(PipelineStepBase):
    """Generate the collections-repo root sparql.html."""

    step_name = "sparql_page"

    def execute(self, data: dict) -> dict:
        try:
            html = generate_sparql_page_html()
            output_file = config.COLLECTIONS_ROOT.parent / "sparql.html"
            output_file.write_text(html, encoding="utf-8")
            self._analytics.increment("sparql_page_generated")
            return {"output_file": str(output_file), "status": "success"}
        except Exception as e:
            self._log_error(f"SPARQL page generation failed: {e}")
            return {"output_file": None, "status": "failed", "error": str(e)}


def main():
    html = generate_sparql_page_html()
    output_file = config.COLLECTIONS_ROOT.parent / "sparql.html"
    output_file.write_text(html, encoding="utf-8")
    print(f"Wrote {output_file}")


if __name__ == "__main__":
    main()
