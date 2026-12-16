"""B54: the closed value lists as SKOS concept schemes in the shapes file.

- Each scheme's notations equal its JSON Schema enum, in order (DecisionOp: the consolidation-corrections schema's op;
  MatchKind and ReviewStatus have no enum — visualize.build_matches_model computes them — and sh:in checks them).
- Every sh:in member is a concept of its property's scheme, with notation, prefLabel and definition, and its IRI is
  st:{Scheme}-{notation}; the scheme's top concepts are exactly the sh:in members.
- rdf.SCHEMES, the code's property -> scheme map, equals the shapes file's (rdfs:seeAlso both ways).
"""

import json

import pytest

from soa_tables import config

rdflib = pytest.importorskip("rdflib")
from rdflib import RDF, RDFS, Namespace  # noqa: E402
from rdflib.collection import Collection  # noqa: E402

from soa_tables import rdf as R  # noqa: E402

SH = Namespace("http://www.w3.org/ns/shacl#")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
ST = R.ST
SCHEMAS = config.REPO_ROOT / "schemas"


def enum(schema_file, *path):
    node = json.loads((SCHEMAS / schema_file).read_text(encoding="utf-8"))
    for key in path:
        node = node[key]
    return node["enum"]


CONSOLIDATED = "soa-tables-consolidated.schema.json"
ENUMS = {
    "TableType": enum(CONSOLIDATED, "definitions", "source_table_info", "properties", "table_type"),
    "MatchStatus": enum(CONSOLIDATED, "definitions", "unified_activity", "properties", "match_status"),
    "PropertyType": enum(CONSOLIDATED, "definitions", "property_info", "properties", "property_type"),
    "Segment": enum(CONSOLIDATED, "definitions", "unified_column", "properties", "segment"),
    "AnnotationType": enum(CONSOLIDATED, "definitions", "unified_annotation", "properties", "annotation_type"),
    "PlaceholderReason": enum(CONSOLIDATED, "definitions", "unified_annotation", "properties", "placeholder_reason"),
    "AnnotationScope": enum(CONSOLIDATED, "definitions", "unified_annotation", "properties", "annotation_scope"),
    "ReferenceKind": enum(CONSOLIDATED, "definitions", "unified_annotation", "properties", "document_references",
                          "items", "properties", "kind"),
    "DecisionOp": enum("soa-consolidation-corrections.schema.json", "properties", "corrections", "items",
                       "properties", "op"),
}


@pytest.fixture(scope="module")
def shapes():
    return rdflib.Graph().parse(R.SHAPES, format="turtle")


def in_lists(g, prop):
    """Every sh:in list of a property shape on prop, as a list of IRIs."""
    return [list(Collection(g, lst)) for ps in g.subjects(SH.path, prop) for lst in g.objects(ps, SH["in"])]


def test_code_map_equals_the_shapes_file(shapes):
    from_shapes = {}
    for scheme in shapes.subjects(RDF.type, SKOS.ConceptScheme):
        props = list(shapes.objects(scheme, RDFS.seeAlso))
        assert len(props) == 1, scheme
        assert (props[0], RDFS.seeAlso, scheme) in shapes, (props[0], scheme)
        from_shapes[props[0]] = str(scheme)[len(str(ST)):]
    assert from_shapes == R.SCHEMES


@pytest.mark.parametrize("prop", sorted(R.SCHEMES, key=str), ids=lambda p: str(p).rsplit("/", 1)[1])
def test_scheme_is_the_sh_in_list(shapes, prop):
    scheme = ST[R.SCHEMES[prop]]
    lists = in_lists(shapes, prop)
    assert lists and all(lst == lists[0] for lst in lists), f"{prop}: sh:in lists differ or are missing"
    assert set(shapes.objects(scheme, SKOS.hasTopConcept)) == set(lists[0])
    for c in lists[0]:
        notation = shapes.value(c, SKOS.notation)
        assert (c, RDF.type, SKOS.Concept) in shapes and (c, SKOS.inScheme, scheme) in shapes, c
        assert notation is not None and c == ST[f"{R.SCHEMES[prop]}-{notation}"], c
        assert shapes.value(c, SKOS.prefLabel) is not None and shapes.value(c, SKOS.definition) is not None, c


@pytest.mark.parametrize("scheme", sorted(ENUMS))
def test_notations_equal_the_json_schema_enum(shapes, scheme):
    prop = next(p for p, s in R.SCHEMES.items() if s == scheme)
    assert [str(shapes.value(c, SKOS.notation)) for c in in_lists(shapes, prop)[0]] == ENUMS[scheme]


# B63: the mark check's lists have no JSON Schema; review_page writes them and sh:in checks them.
MARK_CHECK_SCHEMES = {"ReadMethod", "PresenceCheck", "NotComparedReason", "ValueCheck"}


def test_every_scheme_is_checked():
    assert set(ENUMS) | {"MatchKind", "ReviewStatus"} | MARK_CHECK_SCHEMES == set(R.SCHEMES.values())


def test_read_method_notations_are_the_extraction_methods_and_text_layer():
    schema = json.loads((SCHEMAS / "soa-table-extraction.schema.json").read_text(encoding="utf-8"))
    methods = schema["definitions"]["activity_schedule_value"]["properties"]["method"]["enum"]
    shapes = rdflib.Graph().parse(R.SHAPES, format="turtle")
    assert [str(shapes.value(c, SKOS.notation)) for c in in_lists(shapes, R.ST.readMethod)[0]] == ["text_layer"] + methods


@pytest.mark.parametrize("prop", sorted((p for p, s in R.SCHEMES.items() if s not in MARK_CHECK_SCHEMES), key=str),
                         ids=lambda p: str(p).rsplit("/", 1)[1])
def test_changed_property_carries_its_change_note(shapes, prop):
    """B56 (b): the 11 properties changed in B54 say so in the vocabulary itself."""
    notes = [str(n) for n in shapes.objects(prop, SKOS.changeNote)]
    assert any(n.startswith("2026-12-04 (B54)") and f"st:{R.SCHEMES[prop]}" in n for n in notes), notes
