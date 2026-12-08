"""
release.py — a versioned release of the soa-tables RDF (B57).

For VERSION (the release date YYYY-MM-DD, or YYYY-MM-DD.N for a later release the same day) it writes:
  soa-tables-collections/releases/{VERSION}/dataset.ttl  the DCAT + VoID description of the release (committed)
  soa-tables-collections/releases/index.ttl              the series and every release in it (committed)
  OUT/soa-tables-{VERSION}.nq.gz                         every transcription graph, N-Quads, lines sorted, gzip mtime 0
  OUT/soa-tables-vocabulary.ttl                          the shapes file at the graphs' code commit
  OUT/soa-tables-{VERSION}-aspects.nq.gz                 every published aspect graph (doc-transcript, aspects/rdf/), same
                                                         form; only when the collections hold aspect graphs
and prints the gh command that creates the GitHub release with those assets; Kerstin runs it after the push.

IRIs: the series {B}dataset, a release {B}dataset/{VERSION}, its distributions {B}dataset/{VERSION}/nquads and
/vocabulary (rendered by docs/404.html from the committed description). The git tag is VERSION.

Refuses unless VERSION is new and later than every release, both repositories are clean, every graph carries the same
code commit, and the committed TriG checks of tests/test_rdf.py pass (parse, conform, round trip, equal a fresh build,
pins hold, one TriG per transcription), and no Activity IRI of an earlier release now has another st:name
(identity.md, Promise to consumers). Same graphs and version: byte-identical outputs.

Usage: python tools/release.py VERSION OUT
"""

import argparse
import csv
import gzip
import hashlib
import io
import os
import re
import subprocess
import sys
from pathlib import Path

import rdflib
from rdflib import RDF, RDFS, XSD, Literal, Namespace, URIRef

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from soa_tables import config  # noqa: E402
from soa_tables import identity as I  # noqa: E402
from soa_tables import rdf as R  # noqa: E402
from soa_tables.sparql_page import ASPECTS  # noqa: E402

VERSION_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(\.([2-9]|[1-9]\d+))?$")
GITHUB = "kerfors/soa-tables-collections"
SHAPES_PATH = "schemas/rdf/soa-tables-facts.shacl.ttl"
TITLE = "soa-tables transcription facts"
CREATOR = "Kerstin Forsberg"
LICENSE = URIRef("https://creativecommons.org/licenses/by/4.0/")
MEDIA = "https://www.iana.org/assignments/media-types/"
SERIES = URIRef(I.BASE + "dataset")
VOCABULARIES = [str(R.ST), str(R.PROV), str(R.DCT), str(R.FABIO), str(R.DOCO), "http://www.w3.org/2004/02/skos/core#"]
VOCAB_NAME = "soa-tables-vocabulary.ttl"
CT = Namespace("https://kerfors.github.io/doc-transcript/id/terms/")
ACTIVITY_TYPES = (R.ST.UnifiedActivity, R.ST.SourceActivityRow)
FACTS_PATH_RE = re.compile(r"/soa-tables/rdf/[^/]+_facts\.trig$")

DCAT = Namespace("http://www.w3.org/ns/dcat#")
VOID = Namespace("http://rdfs.org/ns/void#")
SPDX = Namespace("http://spdx.org/rdf/terms#")


def version_key(version: str) -> tuple:
    date, _, n = version.partition(".")
    return date, int(n or 1)


def release_iri(version: str) -> URIRef:
    return URIRef(f"{SERIES}/{version}")


def nq_name(version: str) -> str:
    return f"soa-tables-{version}.nq.gz"


def download_url(version: str, name: str) -> URIRef:
    return URIRef(f"https://github.com/{GITHUB}/releases/download/{version}/{name}")


def _git(repo: Path, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def transcription_trigs(top: Path) -> list:
    """The TriG file of every transcription in register.csv (excluded rows have none), in register order."""
    with open(top / "register.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if not r["excluded_reason"]]
    return [top / "collections" / r["collection"] / "protocols" / r["protocol_key"] / "soa-tables" / "rdf"
            / f"{r['protocol_key']}_facts.trig" for r in rows]


def aspect_trigs(top: Path) -> list:
    """The published aspect graphs (aspects/rdf/{protocol}_{aspect}.trig, doc-transcript), in register order."""
    with open(top / "register.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if not r["excluded_reason"]]
    paths = [top / "collections" / r["collection"] / "protocols" / r["protocol_key"] / "aspects" / "rdf"
             / f"{r['protocol_key']}_{a}.trig" for r in rows for a in ASPECTS]
    return [p for p in paths if p.is_file()]


def dump_aspects(trigs: list) -> tuple:
    """(gzipped N-Quads, quads per graph IRI, set of producer commits) of the aspect graphs; same form as dump()."""
    ds = rdflib.Dataset()
    for path in trigs:
        ds.parse(path, format="trig")
    lines = sorted(line for line in ds.serialize(format="nquads").splitlines() if line.strip())
    counts = {str(g.identifier): len(g) for g in ds.graphs() if len(g)}
    producers = {str(o) for g in ds.graphs() for o in g.objects(None, CT.producerCommit)}
    if sum(counts.values()) != len(lines):
        raise ValueError(f"aspects N-Quads has {len(lines)} lines, the graphs {sum(counts.values())} quads")
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, filename="") as gz:
        gz.write(("\n".join(lines) + "\n").encode("utf-8"))
    return buf.getvalue(), counts, producers


def aspects_name(version: str) -> str:
    return f"soa-tables-{version}-aspects.nq.gz"


def dump(trigs: list) -> tuple:
    """(gzipped N-Quads, quads per graph IRI, set of code commits). Lines sorted, gzip mtime 0: same graphs, same bytes."""
    ds = rdflib.Dataset()
    for path in trigs:
        ds.parse(path, format="trig")
    lines = sorted(line for line in ds.serialize(format="nquads").splitlines() if line.strip())
    counts, codes = {}, set()
    for path in trigs:
        g = R.transcription_graph(R.parse_trig(path.read_text(encoding="utf-8")))
        counts[str(g.identifier)] = len(g)
        codes.add(str(g.value(g.identifier, R.ST.codeCommit)))
    if sum(counts.values()) != len(lines):
        raise ValueError(f"N-Quads has {len(lines)} lines, the graphs {sum(counts.values())} quads")
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, filename="") as gz:
        gz.write(("\n".join(lines) + "\n").encode("utf-8"))
    return buf.getvalue(), counts, codes


def _distribution(g, node, title, url, media, data: bytes, compress=None):
    g.add((node, RDF.type, DCAT.Distribution))
    g.add((node, R.DCT.title, Literal(title)))
    g.add((node, DCAT.downloadURL, url))
    g.add((node, DCAT.mediaType, URIRef(MEDIA + media)))
    if compress:
        g.add((node, DCAT.compressFormat, URIRef(MEDIA + compress)))
    g.add((node, DCAT.byteSize, Literal(len(data), datatype=XSD.nonNegativeInteger)))
    checksum = URIRef(f"{node}/sha256")
    g.add((node, SPDX.checksum, checksum))
    g.add((checksum, RDF.type, SPDX.Checksum))
    g.add((checksum, SPDX.algorithm, SPDX.checksumAlgorithm_sha256))
    g.add((checksum, SPDX.checksumValue, Literal(hashlib.sha256(data).hexdigest(), datatype=XSD.hexBinary)))


def _bind(g):
    for p, ns in (("dcat", DCAT), ("void", VOID), ("spdx", SPDX), ("dct", R.DCT), ("prov", R.PROV), ("xsd", XSD)):
        g.bind(p, ns)
    return g


def describe(version, prev, collections_commit, code_commit, counts, nq: bytes, vocab: bytes,
             aspects=None) -> rdflib.Graph:
    """The DCAT + VoID description of one release."""
    g = _bind(rdflib.Graph())
    d = release_iri(version)
    for t in (DCAT.Dataset, VOID.Dataset):
        g.add((d, RDF.type, t))
    g.add((d, R.DCT.title, Literal(f"{TITLE} {version}")))
    g.add((d, R.DCT.description, Literal(
        "The facts of every published soa-tables transcription, one named graph per transcription: printed SoA "
        "tables, rows, columns, cells and notes, the cross-table items consolidation made of them, page provenance "
        "and review decisions. Transcript, not interpretation.")))
    g.add((d, R.DCT.issued, Literal(version[:10], datatype=XSD.date)))
    g.add((d, DCAT.version, Literal(version)))
    g.add((d, R.DCT.license, LICENSE))
    g.add((d, R.DCT.creator, Literal(CREATOR)))
    g.add((d, DCAT.inSeries, SERIES))
    if prev:
        g.add((d, DCAT.prev, release_iri(prev)))
    g.add((d, R.DCT.conformsTo, URIRef(f"https://raw.githubusercontent.com/kerfors/soa-tables/{code_commit}/{SHAPES_PATH}")))
    g.add((d, R.PROV.wasDerivedFrom, URIRef(f"https://github.com/{GITHUB}/tree/{collections_commit}")))
    g.add((d, VOID.triples, Literal(sum(counts.values()))))
    for ns in VOCABULARIES:
        g.add((d, VOID.vocabulary, URIRef(ns)))
    if aspects:
        # aspects = (gzipped N-Quads, quads per graph IRI, producer commits): a second distribution, not transcript;
        # a graph is rebuilt only when its content changes, so the graphs can come from several producer commits
        a_nq, a_counts, producers = aspects
        a_node = URIRef(f"{d}/aspects")
        g.add((d, DCAT.distribution, a_node))
        _distribution(g, a_node, "Aspect graphs from doc-transcript (readings of the protocol text linked to the "
                      "transcription facts, reviewed by a person; not transcript), N-Quads, gzipped",
                      download_url(version, aspects_name(version)), "application/n-quads", a_nq,
                      compress="application/gzip")
        for producer in producers:
            g.add((a_node, R.PROV.wasDerivedFrom, URIRef(f"https://github.com/kerfors/doc-transcript/tree/{producer}")))
        g.add((a_node, VOID.triples, Literal(sum(a_counts.values()))))
        g.add((a_node, VOID.vocabulary, URIRef(str(CT))))
        for graph_iri, n in sorted(a_counts.items()):
            g.add((a_node, R.DCT.hasPart, URIRef(graph_iri)))
            g.add((URIRef(graph_iri), VOID.triples, Literal(n)))
    for graph_iri, n in sorted(counts.items()):
        g.add((d, R.DCT.hasPart, URIRef(graph_iri)))
        g.add((URIRef(graph_iri), VOID.triples, Literal(n)))
    nq_node, vocab_node = URIRef(f"{d}/nquads"), URIRef(f"{d}/vocabulary")
    g.add((d, DCAT.distribution, nq_node))
    g.add((d, DCAT.distribution, vocab_node))
    _distribution(g, nq_node, "All transcription graphs, N-Quads, gzipped", download_url(version, nq_name(version)),
                  "application/n-quads", nq, compress="application/gzip")
    _distribution(g, vocab_node, "The vocabulary: terms, shapes and concept schemes (Turtle)",
                  download_url(version, VOCAB_NAME), "text/turtle", vocab)
    return g


def activity_names(top: Path, commit: str) -> dict:
    """Every Activity IRI (unified activity and source row) and its st:name, in the transcription TriGs at a commit."""
    names = {}
    for path in _git(top, "ls-tree", "-r", "--name-only", commit).splitlines():
        if not FACTS_PATH_RE.search(path):
            continue
        ds = rdflib.Dataset()
        ds.parse(data=_git(top, "show", f"{commit}:{path}"), format="trig")
        for t in ACTIVITY_TYPES:
            for s, _, _, _ in ds.quads((None, RDF.type, t, None)):
                names[str(s)] = str(next(o for _, _, o, _ in ds.quads((s, R.ST.name, None, None))))
    return names


def release_commits(releases: Path) -> list:
    """(version, collections commit) of every earlier release, oldest first, from their descriptions."""
    versions = sorted((p.name for p in releases.iterdir() if (p / "dataset.ttl").is_file()), key=version_key) \
        if releases.is_dir() else []
    out = []
    for v in versions:
        d = rdflib.Graph().parse(releases / v / "dataset.ttl", format="turtle")
        source = str(d.value(release_iri(v), R.PROV.wasDerivedFrom))
        out.append((v, source.rsplit("/", 1)[1]))
    return out


def name_changes(earlier: dict, current: dict) -> list:
    """(IRI, earlier name, current name) for every Activity IRI whose st:name differs from the name it had before."""
    return sorted((i, earlier[i], current[i]) for i in current if i in earlier and earlier[i] != current[i])


def index(releases: Path) -> rdflib.Graph:
    """The series and every release under releases/, from their descriptions."""
    g = _bind(rdflib.Graph())
    versions = sorted((p.name for p in releases.iterdir() if (p / "dataset.ttl").is_file()), key=version_key)
    g.add((SERIES, RDF.type, DCAT.DatasetSeries))
    g.add((SERIES, R.DCT.title, Literal(TITLE)))
    g.add((SERIES, R.DCT.license, LICENSE))
    g.add((SERIES, R.DCT.creator, Literal(CREATOR)))
    if versions:
        g.add((SERIES, DCAT.first, release_iri(versions[0])))
        g.add((SERIES, DCAT.last, release_iri(versions[-1])))
    for v in versions:
        d = rdflib.Graph().parse(releases / v / "dataset.ttl", format="turtle")
        node = release_iri(v)
        g.add((node, DCAT.inSeries, SERIES))
        for p in (DCAT.version, R.DCT.issued, R.DCT.title, VOID.triples):
            g.add((node, p, d.value(node, p)))
    return g


def build(version: str, top: Path, releases: Path, out: Path, code_repo: Path) -> dict:
    """Write the release (no repository checks): description and index under releases/, assets under out/."""
    trigs = transcription_trigs(top)
    nq, counts, codes = dump(trigs)
    if len(codes) != 1:
        raise ValueError(f"graphs built against {len(codes)} code commits {sorted(codes)}: rebuild every TriG first")
    code_commit = codes.pop()
    a_trigs = aspect_trigs(top)
    aspects = None
    if a_trigs:
        a_nq, a_counts, producers = dump_aspects(a_trigs)
        aspects = (a_nq, a_counts, sorted(producers))
    vocab = _git(code_repo, "show", f"{code_commit}:{SHAPES_PATH}").encode("utf-8")
    earlier = sorted((p.name for p in releases.iterdir() if (p / "dataset.ttl").is_file()), key=version_key) \
        if releases.is_dir() else []
    prev = earlier[-1] if earlier else None
    collections_commit = _git(top, "rev-parse", "HEAD").strip()
    (releases / version).mkdir(parents=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / nq_name(version)).write_bytes(nq)
    (out / VOCAB_NAME).write_bytes(vocab)
    if aspects:
        (out / aspects_name(version)).write_bytes(aspects[0])
    desc = describe(version, prev, collections_commit, code_commit, counts, nq, vocab, aspects)
    (releases / version / "dataset.ttl").write_text(desc.serialize(format="turtle"), encoding="utf-8")
    (releases / "index.ttl").write_text(index(releases).serialize(format="turtle"), encoding="utf-8")
    return {"quads": sum(counts.values()), "graphs": len(counts), "code_commit": code_commit,
            "collections_commit": collections_commit, "prev": prev, "nq_bytes": len(nq),
            "aspect_graphs": len(aspects[1]) if aspects else 0}


def check(version: str, top: Path, releases: Path):
    if not VERSION_RE.match(version):
        raise SystemExit(f"{version!r}: a version is YYYY-MM-DD, or YYYY-MM-DD.N (N >= 2) for a later one that day")
    if (releases / version).exists():
        raise SystemExit(f"release {version} exists: {releases / version}")
    earlier = [p.name for p in releases.iterdir()] if releases.is_dir() else []
    later = [v for v in earlier if VERSION_RE.match(v) and version_key(v) >= version_key(version)]
    if later:
        raise SystemExit(f"{version} is not later than release(s) {sorted(later, key=version_key)}")
    for repo in (Path(config.REPO_ROOT), top):
        if _git(repo, "status", "--porcelain"):
            raise SystemExit(f"{repo} has uncommitted changes")
    env = {**os.environ, "SOA_TABLES_COLLECTIONS": str(top / "collections")}
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_rdf.py",
                            "-k", "committed_trig or trig_built_for_every"], cwd=config.REPO_ROOT, env=env)
    if tests.returncode:
        raise SystemExit("the committed TriG checks failed: no release")
    earlier = {}
    for _, commit in release_commits(releases):
        for iri, name in activity_names(top, commit).items():
            earlier.setdefault(iri, name)
    changed = name_changes(earlier, activity_names(top, "HEAD"))
    if changed:
        shown = "\n".join(f"  {i}: {a!r} -> {b!r}" for i, a, b in changed[:20])
        raise SystemExit(f"{len(changed)} Activity IRI(s) now name another activity than in an earlier release "
                         f"(identity.md, Promise to consumers): no release\n{shown}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("version")
    ap.add_argument("out", type=Path, help="folder for the release assets (not in either repository)")
    args = ap.parse_args(argv)
    top = config.COLLECTIONS_ROOT.parent
    releases = top / "releases"
    check(args.version, top, releases)
    info = build(args.version, top, releases, args.out, Path(config.REPO_ROOT))
    v = args.version
    print(f"Release {v}: {info['graphs']} graphs, {info['quads']:,} quads, {info['nq_bytes']:,} bytes gzipped; "
          f"code {info['code_commit'][:7]}, collections {info['collections_commit'][:7]}, previous {info['prev']}; "
          f"{info['aspect_graphs']} aspect graphs.")
    aspects_asset = f" {args.out / aspects_name(v)}" if info["aspect_graphs"] else ""
    print(f"Written: {releases / v / 'dataset.ttl'}, {releases / 'index.ttl'}, {args.out / nq_name(v)}, "
          f"{args.out / VOCAB_NAME}")
    print("\nAfter the releases/ commit is pushed, create the release:")
    print(f'gh release create {v} --repo {GITHUB} --target main --title "{TITLE} {v}" \\\n'
          f'  --notes "Description: https://kerfors.github.io/soa-tables/id/dataset/{v}" \\\n'
          f"  {args.out / nq_name(v)}{aspects_asset} {args.out / VOCAB_NAME} {releases / v / 'dataset.ttl'}")


if __name__ == "__main__":
    main()
