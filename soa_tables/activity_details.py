"""Activity details from doc-transcript, joined to the consolidated SoA for the pages.

doc-transcript publishes per protocol, beside its graph aspects/rdf/{pid}_activity_details.trig:
  aspects/{pid}_activity_review.json   the view of that graph (schema activity-details-view 1.1: 1.0 + highlight boxes)
  aspects/{pid}_activity_review.html   its review page
  aspects/pages/{pid}_p{n}.png         the pages its quotes cite

The join key is the Activity IRI in rows[].iri. It must be the protocol's file IRI (register.csv) +
/soa-tables-v1/ + the unified id identity.py mints for the Activity, and the Activity name must be the
consolidated name. A row that fails either is orphaned: soa-tables reconsolidated after doc-transcript built
the view. The page lists orphaned rows apart until doc-transcript rebuilds.
"""
import csv
import json
from pathlib import Path

from . import config
from . import identity as I

SCHEMA = ("activity-details-view", "1.1")
OPEN = ("to review", "partly decided")


def view_path(protocol_id: str, collection: str) -> Path:
    return config.get_collection_path(collection) / protocol_id / "aspects" / f"{protocol_id}_activity_review.json"


def read_view(path: Path) -> dict:
    view = json.loads(path.read_text(encoding="utf-8"))
    if (view["schema_name"], view["schema_version"]) != SCHEMA:
        raise ValueError(f"{path}: schema {view['schema_name']} {view['schema_version']}, expected {SCHEMA}")
    return view


def traits(protocol_id: str) -> list:
    """Known hard spots of the protocol's document (scanned pages, redactions, transcript faults): the rows of
    document_traits.csv at the root of the collections repo, published with the Activity details. None when the
    file is not there (fixtures)."""
    path = config.COLLECTIONS_ROOT.parent / "document_traits.csv"
    if not path.exists():
        return []
    return [r for r in csv.DictReader(path.open(encoding="utf-8")) if r["protocol_key"] == protocol_id]


def register_file_iri(protocol_id: str) -> str:
    register = config.COLLECTIONS_ROOT.parent / "register.csv"
    rows = [r for r in csv.DictReader(register.open(encoding="utf-8")) if r["protocol_key"] == protocol_id]
    if len(rows) != 1:
        raise ValueError(f"{register}: {len(rows)} rows for {protocol_id}, expected 1")
    return rows[0]["file_iri"]


def link_items(link: dict, entry: dict) -> int:
    """Detail items that go with the Activity through this link."""
    return len(link["items"]) if link["scope"] == "items" else len(entry["items"])


def summary(view: dict) -> dict:
    """Counts for the collection index."""
    acts = [r for r in view["rows"] if r["kind"] == "activity"]
    return {
        "activities": len(acts),
        "links": sum(len(r["links"]) for r in acts),
        "items": sum(link_items(lk, view["entries"][lk["entry_id"]]) for r in acts for lk in r["links"]),
        "no_activity": sum(len(r["entry_ids"]) for r in view["rows"] if r["kind"] == "no_activity"),
        "open": sum(1 for r in view["rows"] if r["status"] in OPEN),
    }


CDISC_SCHEMA = "cdisc-links-view 1.0"
CDISC_ASPECTS = ["lab"]  # {pid}_{aspect}_cdisc_links.json, doc-transcript


def cdisc_links(protocol_id: str, collection: str, view: dict) -> dict:
    """The protocol's CDISC links (doc-transcript view JSON, schema cdisc-links-view 1.0) keyed by what they point at in
    the Activity details view: "{entry_id}/{item position from 1}" for a detail item, "{entry_id}" for a detail.
    Each value is the list of links as published. Empty when none is published."""
    detail_base = view["file_iri"] + "/activity-details-v1/"
    out = {}
    for aspect in CDISC_ASPECTS:
        path = view_path(protocol_id, collection).parent / f"{protocol_id}_{aspect}_cdisc_links.json"
        if not path.exists():
            continue
        cv = json.loads(path.read_text(encoding="utf-8"))
        if cv["schema"] != CDISC_SCHEMA:
            raise ValueError(f"{path}: schema {cv['schema']}, expected {CDISC_SCHEMA}")
        for link in cv["links"]:
            if not link["target"].startswith(detail_base):
                raise ValueError(f"{path}: {link['link']} points at {link['target']}, not into {detail_base}")
            key = link["target"][len(detail_base):].replace("/item/", "/")
            eid, _, k = key.partition("/")
            if eid not in view["entries"] or (k and not 1 <= int(k) <= len(view["entries"][eid]["items"])):
                raise ValueError(f"{path}: {link['link']} points at {key}, not in the Activity details view")
            out.setdefault(key, []).append(link)
    return out


def cdisc_summary(links: dict) -> dict:
    """Counts for the collection index."""
    flat = [lk for v in links.values() for lk in v]
    return {"links": len(flat), "open": sum(1 for lk in flat if lk["review_status"] == "toReview")}


def load(protocol_id: str, collection: str, consolidated: dict, resolved: list) -> dict | None:
    """The protocol's Activity details joined to its unified activities, or None when it has none.

    Returns {'view', 'attached': {xact_id: row}, 'orphaned': [row], 'no_activity': [row]}."""
    path = view_path(protocol_id, collection)
    if not path.exists():
        return None
    view = read_view(path)
    m = register_file_iri(protocol_id)
    if view["file_iri"] != m:
        raise ValueError(f"{path}: built from file {view['file_iri']}, register.csv has {m}")
    tables = {r["table_metadata"]["table_number"]: I.mint_table(r) for r in resolved}
    by_iri = {I.element_iri(m, local): xact
              for xact, local in I.mint_consolidated(consolidated, tables)["activities"].items()}
    names = {ua["xact_id"]: ua["activity_name"] for ua in consolidated["unified_activities"]}
    attached, orphaned = {}, []
    for row in view["rows"]:
        if row["kind"] != "activity":
            continue
        xact = by_iri.get(row["iri"])
        if xact is None or names[xact] != row["activity"]:
            orphaned.append(row)
        else:
            attached[xact] = row
    return {"view": view, "attached": attached, "orphaned": orphaned,
            "no_activity": [r for r in view["rows"] if r["kind"] == "no_activity"],
            "cdisc": cdisc_links(protocol_id, collection, view)}
