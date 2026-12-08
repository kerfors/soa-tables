"""tools/release.py (B57): a versioned release of the soa-tables RDF.

Built twice into temporary folders from the collections checkout (skipped when no TriG is built): same bytes both
times; the N-Quads file holds every transcription graph and nothing else; the DCAT + VoID description counts, sizes
and checksums match the files; IRIs and download URLs follow the pattern; a second release points back to the first
and the series index lists both. The repository checks (clean trees, the committed TriG tests) run only in main().
Activity names: a changed st:name for a known Activity IRI is found, and every earlier release's names hold at HEAD.
"""

import gzip
import hashlib
import shutil
import sys
from pathlib import Path

import pytest

from soa_tables import config, identity

rdflib = pytest.importorskip("rdflib")
sys.path.insert(0, str(config.REPO_ROOT / "tools"))
import release as RL  # noqa: E402

TOP = config.COLLECTIONS_ROOT.parent
TRIGS = sorted(config.COLLECTIONS_ROOT.glob("*/protocols/*/soa-tables/rdf/*_facts.trig"))
V1, V2 = "2026-12-04", "2026-12-04.2"


@pytest.mark.parametrize("v", ["2026-12-04", "2026-12-04.2", "2026-12-04.10"])
def test_version_accepted(v):
    assert RL.VERSION_RE.match(v)


@pytest.mark.parametrize("v", ["2026-12-4", "v1.0.0", "2026-12-04.1", "2026-12-04.0", "2026-12-04.02", "2026-12-04-2"])
def test_version_refused(v):
    assert not RL.VERSION_RE.match(v)


def test_version_order():
    assert sorted(["2026-12-04.10", "2026-12-05", "2026-12-04", "2026-12-04.2"], key=RL.version_key) == \
        ["2026-12-04", "2026-12-04.2", "2026-12-04.10", "2026-12-05"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not TRIGS:
        pytest.skip("no TriG built in the collections checkout")
    runs = []
    for n in (1, 2):
        root = tmp_path_factory.mktemp(f"release{n}")
        info1 = RL.build(V1, TOP, root / "releases", root / "out1", Path(config.REPO_ROOT))
        info2 = RL.build(V2, TOP, root / "releases", root / "out2", Path(config.REPO_ROOT))
        runs.append((root, info1, info2))
    return runs


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_same_graphs_same_bytes(built):
    assert files(built[0][0]) == files(built[1][0])


def test_nquads_hold_every_transcription_graph(built):
    root, info, _ = built[0]
    lines = gzip.decompress((root / "out1" / RL.nq_name(V1)).read_bytes()).decode("utf-8").splitlines()
    assert lines == sorted(lines) and len(lines) == info["quads"]
    graphs = {line.rsplit(" ", 2)[-2] for line in lines}
    expected = {f"<{rdflib.URIRef(r)}>" for r in description(root, V1).objects(RL.release_iri(V1), RL.R.DCT.hasPart)}
    assert graphs == expected and len(expected) == info["graphs"] == len(RL.transcription_trigs(TOP))


def description(root, v):
    return rdflib.Graph().parse(root / "releases" / v / "dataset.ttl", format="turtle")


def test_description_matches_the_files(built):
    root, info, _ = built[0]
    g, d = description(root, V1), RL.release_iri(V1)
    assert str(d) == identity.BASE + "dataset/" + V1
    assert int(g.value(d, RL.VOID.triples)) == info["quads"]
    parts = list(g.objects(d, RL.R.DCT.hasPart))
    assert sum(int(g.value(p, RL.VOID.triples)) for p in parts) == info["quads"]
    for name, node in ((RL.nq_name(V1), "nquads"), (RL.VOCAB_NAME, "vocabulary")):
        data = (root / "out1" / name).read_bytes()
        dist = rdflib.URIRef(f"{d}/{node}")
        assert (d, RL.DCAT.distribution, dist) in g
        assert str(g.value(dist, RL.DCAT.downloadURL)) == f"https://github.com/{RL.GITHUB}/releases/download/{V1}/{name}"
        assert int(g.value(dist, RL.DCAT.byteSize)) == len(data)
        assert str(g.value(g.value(dist, RL.SPDX.checksum), RL.SPDX.checksumValue)) == hashlib.sha256(data).hexdigest()
    assert str(g.value(d, RL.R.DCT.conformsTo)).startswith(
        f"https://raw.githubusercontent.com/kerfors/soa-tables/{info['code_commit']}/")
    assert str(g.value(d, RL.R.PROV.wasDerivedFrom)) == f"https://github.com/{RL.GITHUB}/tree/{info['collections_commit']}"
    assert g.value(d, RL.DCAT.inSeries) == RL.SERIES and g.value(d, RL.DCAT.prev) is None


def test_aspects_file_holds_every_aspect_graph(built):
    root, info, _ = built[0]
    trigs = RL.aspect_trigs(TOP)
    if not trigs:
        pytest.skip("no aspect graphs in the collections checkout")
    data = (root / "out1" / RL.aspects_name(V1)).read_bytes()
    lines = gzip.decompress(data).decode("utf-8").splitlines()
    g, dist = description(root, V1), rdflib.URIRef(f"{RL.release_iri(V1)}/aspects")
    assert (RL.release_iri(V1), RL.DCAT.distribution, dist) in g
    assert lines == sorted(lines) and len(lines) == int(g.value(dist, RL.VOID.triples))
    expected = {f"<{p}>" for p in g.objects(dist, RL.R.DCT.hasPart)}
    assert {line.rsplit(" ", 2)[-2] for line in lines} == expected and len(expected) == len(trigs) == info["aspect_graphs"]
    assert str(g.value(g.value(dist, RL.SPDX.checksum), RL.SPDX.checksumValue)) == hashlib.sha256(data).hexdigest()
    producers = RL.dump_aspects(trigs)[2]
    assert {str(o) for o in g.objects(dist, RL.R.PROV.wasDerivedFrom)} == \
        {f"https://github.com/kerfors/doc-transcript/tree/{p}" for p in producers}


def test_vocabulary_is_the_shapes_at_the_code_commit(built):
    root, info, _ = built[0]
    shapes = RL._git(Path(config.REPO_ROOT), "show", f"{info['code_commit']}:{RL.SHAPES_PATH}").encode("utf-8")
    assert (root / "out1" / RL.VOCAB_NAME).read_bytes() == shapes


def test_second_release_points_back_and_the_index_lists_both(built):
    root, _, info2 = built[0]
    assert info2["prev"] == V1
    assert description(root, V2).value(RL.release_iri(V2), RL.DCAT.prev) == RL.release_iri(V1)
    idx = rdflib.Graph().parse(root / "releases" / "index.ttl", format="turtle")
    assert set(idx.subjects(RL.DCAT.inSeries, RL.SERIES)) == {RL.release_iri(V1), RL.release_iri(V2)}
    assert idx.value(RL.SERIES, RL.DCAT.first) == RL.release_iri(V1)
    assert idx.value(RL.SERIES, RL.DCAT.last) == RL.release_iri(V2)


def test_check_refuses_an_existing_or_earlier_version(tmp_path):
    (tmp_path / "releases" / V2).mkdir(parents=True)
    for v in (V2, V1, "2026-12-03"):
        with pytest.raises(SystemExit):
            RL.check(v, tmp_path, tmp_path / "releases")
    with pytest.raises(SystemExit):
        RL.check("2026-12-4", tmp_path, tmp_path / "releases")


def test_name_changes_finds_a_changed_name():
    earlier = {"a": "Vital signs", "b": "ECG", "c": "Urine drug screen"}
    current = {"a": "Vital signs", "b": "12-lead ECG", "d": "Height"}
    assert RL.name_changes(earlier, current) == [("b", "ECG", "12-lead ECG")]


def test_earlier_release_activity_names_hold_at_head():
    releases = TOP / "releases"
    commits = RL.release_commits(releases)
    if not TRIGS or not commits:
        pytest.skip("no built TriG or no earlier release")
    earlier = {}
    for _, commit in commits:
        for iri, name in RL.activity_names(TOP, commit).items():
            earlier.setdefault(iri, name)
    assert RL.name_changes(earlier, RL.activity_names(TOP, "HEAD")) == []
