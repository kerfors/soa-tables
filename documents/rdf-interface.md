# RDF interface: the consolidated facts as TriG

Status: built 2026-11-20 (step 4 of the soa-tables plan). The model is
[`schemas/rdf/soa-tables-facts.shacl.ttl`](../schemas/rdf/soa-tables-facts.shacl.ttl): the `st:` terms and one closed
node shape per class, written by hand. IRIs follow [`identity.md`](identity.md). Code: `soa_tables/rdf.py`.

The JSON files stay the documents of record of the pipeline. The RDF is the interface for programs: the same facts as
the consolidated JSON, with minted IRIs instead of positional ids, page provenance and review status as data.
Transcript, not interpretation: no USDM, no CDISC terms.

## What one TriG file holds

One file per protocol, one named graph per transcription. The graph name is the transcription IRI
`{M}/soa-tables-v1`, where `{M}` = `{B}sha256/{hex}` of the protocol file of record (see identity.md).
The Transcription node carries the file it transcribes (`prov:hadPrimarySource`) and the study it is about
(`st:aboutStudy`), `prov:generatedAtTime` (the consolidation time), `consolidator`, `schemaVersion`, and two pins:
`collectionsCommit` (the data repository commit of the inputs) and `codeCommit` (the soa-tables commit).

Built from one protocol folder:

| Input | Gives |
|---|---|
| resolved tables | rows, columns, annotations and cells as printed; table page range; printed activity names |
| consolidated JSON | the cross-table items |
| extraction (`.verified.json` where present) | the page of each activity row |
| consolidation corrections sidecar (when present) | the decisions |
| `{protocol}.pdf` | the file of record: its sha256 names the file, its pages and every element |

Match items come from `visualize.build_matches_model`, the function behind the consolidated page, so the RDF and the
page agree on the pairs as well as on "n open of N".

## Classes

| Class | Local id | What it is | Also typed |
|---|---|---|---|
| File | `{B}sha256/{hex}` | the protocol file of record | `prov:Entity`, `fabio:DigitalManifestation` |
| Page | `{M}/page/{n}` | a physical page of the file | `fabio:Page` |
| Study | `{B}study/{key}` | NCT id, or the collection key where there is none | |
| Transcription | `{M}/soa-tables-v1` | one transcription of one file; names the graph | `prov:Entity` |
| SourceTable | `t01` | a printed SoA table, with first and last page | `doco:Table` |
| SourceActivityRow | `t01-r026` | an activity row as printed, with its page | |
| SourcePropertyRow | `t01-r003` | a header band row (level, type, name) | |
| SourceColumn | `t01-c005` | a printed column | |
| SourceAnnotation | `t01-n-a` | a printed note marker in a table | |
| SourceCell | `t01-r026-c005` | a cell value as printed | |
| UnifiedActivity | `u-…` | an activity across tables; `prov:wasDerivedFrom` its source rows | |
| UnifiedProperty | `u-t01-r003` | a header band across tables | |
| UnifiedColumn | `u-…` | a column across tables, with segment and property values | |
| ColumnPropertyValue | `u-…-v01` | one header value of a unified column, by position | |
| ConsolidatedCell | `m-…` | a cell of the consolidated matrix; `prov:wasDerivedFrom` its source cell | |
| UnifiedAnnotation | `u-…` | a note across tables, with its occurrences and what it refers to | |
| DocumentReference | `u-…-d01` | what a note's text points at, as printed | |
| Match | `match-{row}--{row}` | a pair of rows consolidation merged, split or kept separate; review status | |
| Decision | `decision-{entry}` | a sidecar entry (keep, split, merge, refines) with reason, person and time | `prov:Activity` |
| MarkCheckRun | `mark-check` | the review step's mark check run whose outcome the SourceCells state (B63) | `prov:Activity` |

Element IRIs are `{M}/soa-tables-v1/{localId}`. The SoA-specific terms live under `{B}terms/` (prefix `st:`); provenance
and document structure use standard terms (next section). `{B}` is `https://kerfors.github.io/soa-tables/id/`, the
permanent base for instances and `st:` terms.

Literals: strings are plain literals; non-integer numbers `xsd:decimal` (exact); dateTimes as written, not normalised.
Values from a closed list are concepts (next section but one).

## Vocabularies

Split by role (B33):
- Standard terms are emitted directly for provenance and document structure, so plain SPARQL sees them (no alignment
  file): PROV-O `prov:` <http://www.w3.org/ns/prov#>, Dublin Core terms `dct:` <http://purl.org/dc/terms/>,
  FaBiO `fabio:` <http://purl.org/spar/fabio/> and DoCO `doco:` <http://purl.org/spar/doco/>.
- `st:` stays for the SoA-specific classes and properties.
- Every node keeps exactly one `st:` class; the standard types (column "Also typed" above) come in addition. The
  closed shapes ignore `rdf:type`, so `sh:class st:X` keeps working.

| Standard property | On | Object |
|---|---|---|
| `dct:isPartOf` | Page | its File |
| `dct:isPartOf` | SourceActivityRow, SourcePropertyRow, SourceColumn, SourceAnnotation | its SourceTable |
| `dct:identifier` | Study | the study key (NCT id or collection key) |
| `dct:title` | SourceTable | the printed title |
| `prov:hadPrimarySource` | Transcription | the File |
| `prov:generatedAtTime` | Transcription | consolidation time |
| `prov:wasDerivedFrom` | UnifiedActivity, UnifiedProperty, UnifiedColumn | its source rows or columns |
| `prov:wasDerivedFrom` | UnifiedAnnotation | its printed occurrences (SourceAnnotation) |
| `prov:wasDerivedFrom` | ConsolidatedCell | its source cell |
| `prov:endedAtTime` | Decision | when it was decided |
| `prov:endedAtTime` | MarkCheckRun | when the review step wrote the outcome file |
| `prov:used` | MarkCheckRun | the File |

`dct:isPartOf` and `prov:wasDerivedFrom` are used on several classes; the subject's `st:` class tells the uses apart.

Kept as `st:` on purpose: `name` (no `rdfs:label`), `aboutStudy` (`dct:subject` is too loose), `purpose`,
`firstPage` / `lastPage` / `onPage`, the build pins and `decidedByPerson` (literals for now), and all SoA structure,
matching, review status and references.

## Closed lists: SKOS concept schemes

A value from a closed list is a concept, not a string (B54). Each list is a `skos:ConceptScheme` in the shapes file;
a concept's IRI is `st:{Scheme}-{value}`, its `skos:notation` is the value in the JSON, with `skos:prefLabel`,
`skos:definition` and `skos:inScheme`. The shapes check the value with `sh:in` of the concept IRIs. Property and
scheme point at each other with `rdfs:seeAlso`. The lists equal the JSON Schema enums (a test checks it).
The TriG files hold the concept IRIs only; the labels are in the vocabulary (the shapes file).

| Property | Scheme | Values |
|---|---|---|
| `st:tableType` | `st:TableType` | main_soa, continuation, domain, subsidiary, track, reference |
| `st:matchStatus` | `st:MatchStatus` | new, exact, fuzzy_auto, fuzzy_cross_parent, fuzzy_review, decision |
| `st:propertyType` | `st:PropertyType` | epoch, period, cycle, visit, study_day, week, timepoint, window, modality, condition, visit_attribute, other |
| `st:segment` | `st:Segment` | main, domain, track, subsidiary |
| `st:annotationType` | `st:AnnotationType` | footnote, legend, abbreviation, source_note, continuation_note, placeholder |
| `st:placeholderReason` | `st:PlaceholderReason` | redacted, not_printed, reviewer_note |
| `st:annotationScope` | `st:AnnotationScope` | table |
| `st:referenceKind` | `st:ReferenceKind` | section, appendix, attachment, table, figure |
| `st:matchKind` | `st:MatchKind` | merged, split, separate |
| `st:reviewStatus` | `st:ReviewStatus` | decided, open |
| `st:op` | `st:DecisionOp` | keep, split, merge, refines, within |
| `st:readMethod` | `st:ReadMethod` | text_layer, raster_pixel_detection, visual_read |
| `st:presenceCheck` | `st:PresenceCheck` | agreed, differs, not_compared |
| `st:notComparedReason` | `st:NotComparedReason` | not_in_text_layer, page_unreadable, no_column_map, ambiguous_column_map, column_not_mapped, span_column_unread, row_not_found |
| `st:valueCheck` | `st:ValueCheck` | same, differs, not_compared |

The four mark check lists (B63) have no JSON Schema enum: `review_page.py` writes them into
`extracted/{protocol}_mark_check.json` and the shapes check them. A SourceCell carries a value result only where
presence agreed, and a reason exactly where nothing was compared (`sh:xone` on SourceCellShape).

No mapping to outside vocabularies (transcript, not interpretation); `skos:closeMatch` can be added later.

## Mark check outcome (B63)

Every SourceCell states how the extraction read it (`st:readMethod`) and what the review step's mark check found:
`st:presenceCheck`, `st:notComparedReason` where not compared, `st:valueCheck`. The outcome is computed once, by
the review step (`soa_tables/review_page.py`, from the page text layer), and written to
`extracted/{protocol}_mark_check.json` beside the review page, with the check run: `code_commit`, the SoA PDF's
sha256 and each extraction file's sha256. `rdf.py` reads that file and never recomputes from the PDF. The graph build
stops when the file is missing, was written from uncommitted code (`+dirty`), names other extraction files or hashes
than the build reads, or names other cells than the resolved tables. Marks the page prints and the extraction lacks
(`page_only` in the file) have no SourceCell and are not in the graph.

## Changes

Change policy for `st:` terms: no term is removed or renamed silently. A change is either additive, or the old term
stays for one release marked `owl:deprecated true` with `dct:isReplacedBy` its successor. The `codeCommit` pin on a
graph tells which shapes file it was built against. A changed term carries a `skos:changeNote` saying when, in which
item, and what changed, so the current vocabulary shows its own history (B56).

- 2026-12-15, B63: added the class `st:MarkCheckRun`, the properties `st:markCheckRun`, `st:readMethod`,
  `st:presenceCheck`, `st:notComparedReason`, `st:valueCheck` and their four concept schemes; `st:codeCommit` is also
  on a MarkCheckRun; `prov:used` (MarkCheckRun → File). SourceCellShape requires read method, presence and value
  result. Additive for consumers; every TriG gains the triples.

- 2026-12-04, B49: added `st:coversColumn` (UnifiedColumn → UnifiedColumn: a combined column stands for main
  columns; ConsolidatedCell → UnifiedColumn: the main columns a cell of such a column applies to, stated or, for 'X',
  by rule) and two concepts of st:DecisionOp, `covers` and `cell_covers`; `st:decisionSource` may be a SourceCell
  and `st:decisionTarget` a ConsolidatedCell. Additive.
- 2026-12-04, B54: SKOS concept schemes. The objects of the 11 closed-list properties (table above) change from plain
  strings to concept IRIs; the properties stay. Done in place, before any release and before anything read the values.
- 2026-12-04, B33: standard vocabularies. Retired, before anything read them: `st:inFile`, `st:inTable` (now
  `dct:isPartOf`), `st:studyKey` (`dct:identifier`), `st:ofFile` (`prov:hadPrimarySource`), `st:consolidatedAt`
  (`prov:generatedAtTime`), `st:title` (`dct:title`), `st:member`, `st:occurrence` (`prov:wasDerivedFrom`),
  `st:decidedAt` (`prov:endedAtTime`). Added types: see "Also typed".

## STORED, DERIVED, OUT

Every field of the consolidated JSON is on exactly one list; a field on none stops the round trip.

- **STORED** (in the RDF): the printed and decided facts — tables, rows, columns, cells, notes, the cross-table
  items and their members, parent name, qualified key, composite label, match status and confidence, near matches,
  refines, decisions. Full list in the `rdf.py` docstring and `canonical()`.
- **DERIVED** (rebuilt by `rdf.graph_to_json` on the way back, then compared): counts, `refined_by`, name variations,
  the segment key, segment and column order, source_refs order, near-match direction, display markers.
- **OUT** (not in the RDF, not compared): the stats blocks and per-table counts, `compression_percent`,
  `corrections_applied`, the empty `review_queue`, `schema_name`, and the two items in the next section.

Derived rules:
- Reading order of tables is consolidation's: the main SoA first, then the others except reference tables, each by
  number. source_refs and name variations follow it.
- Segments are ordered by their lowest anchor (table, column position); columns within a segment by anchor.
- A near match runs from the row in the later-read table to the first member of the other unified activity.

## Not in it

- `property_comment`: the extractor's reasoning for a property, model prose about the transcript, not the transcript.
  (`table_purpose` is in.)
- The Layer-1 `review_items` (calls made during extraction, with alternatives). They stay in the extraction JSON
  and the review page.
- A page for property rows. The extraction gives a header band no page; `onPage` is optional on SourcePropertyRow
  and the table's `firstPage` and `lastPage` bound it. Activity rows always have one.

## Build and check

```
python -m soa_tables.rdf <collection> <protocol_id> -o <protocol_id>_facts.trig
```

Needs the file of record (`{protocol}.pdf`, not in the public data repository) in the protocol folder. The build
reads both pins from git and refuses when an input (resolved, consolidated, extraction, sidecar) is untracked or
changed, or when `soa_tables/` or `schemas/` has uncommitted changes. Same inputs and commits give a byte-identical
file.

Tests (need `rdflib`, a runtime dependency, and `pyshacl` from the `test` extra; otherwise they skip):
- `tests/test_shacl_shapes.py`: the shapes file is consistent; valid and broken graphs pass and fail as expected.
- `tests/test_rdf.py`, per consolidated protocol in the collections checkout: round trip back to the consolidated
  JSON (P1); conforms to the closed shapes (P2); two builds byte-identical, every element IRI minted by
  `identity.mint_all` (P3); open / total matches equal the page (P4); every activity row on one page inside its
  table's range (P5); decisions equal the sidecar; no retired `st:` term, and the standard types on their classes
  only (P10). Per collection: a folder without a consolidated file has an
  `excluded_reason` (P8). Plus failure tests for a missing file of record, a field on no list and bad commits.

Per-protocol TriG files are published in the collections repository beside the other outputs:
`collections/{collection}/protocols/{protocol}/soa-tables/rdf/{protocol}_facts.trig`.

## Query in the browser

`sparql.html` at the collections site root (written by `soa_tables.sparql_page`, also run by
`tools/review_cycle.py rebuild`) loads every TriG listed in `register.csv` into Oxigraph (WebAssembly, version pinned
from jsdelivr) and runs SPARQL in the browser. Its example queries are `schemas/rdf/queries/*.rq`, one per question a
consumer asks; they match inside `GRAPH ?g { … }`, so they give the same rows in any store whatever its default graph.
The page also embeds the vocabulary (the shapes file) and loads it as graph `<urn:vocabulary>`; queries 04 and 05 take
a concept's `skos:notation` from there. `tests/test_sparql_page.py` parses the queries, checks the page embeds them and
the vocabulary, and runs them with rdflib on the collections checkout.

## Releases

A release freezes one state of the RDF under a version, to cite, download as one file and compare (B57). It does not
replace the TriG files, `sparql.html` or the resolver, which always show the current state.

- Version: the release date `YYYY-MM-DD`, or `YYYY-MM-DD.N` (N ≥ 2) for a later release the same day. The git tag in
  soa-tables-collections is the same string.
- Assets of the GitHub release: `soa-tables-{version}.nq.gz` (every transcription graph, N-Quads, lines sorted, gzip
  without a timestamp: same graphs, same bytes), `soa-tables-vocabulary.ttl` (the shapes file at the graphs' code
  commit) and `dataset.ttl`.
- Description: `releases/{version}/dataset.ttl` in soa-tables-collections, DCAT and VoID on one node `{B}dataset/{version}`:
  title, issued, version, licence CC-BY-4.0, creator, `dcat:inSeries {B}dataset`, `dcat:prev` the release before,
  `dct:conformsTo` the shapes at the code commit, `prov:wasDerivedFrom` the collections commit, `void:triples`,
  `void:vocabulary`, `dct:hasPart` each transcription graph with its own `void:triples`, and two distributions
  (`{B}dataset/{version}/nquads`, `/vocabulary`) with download URL, media type, byte size and sha256.
  `releases/index.ttl` describes the series `{B}dataset` (`dcat:DatasetSeries`, first, last) and every release in it.
- Made with `tools/release.py VERSION OUT`, which refuses unless the version is new and later, both repositories are
  clean, all graphs carry one code commit, and the committed TriG checks pass. Kerstin creates the GitHub release with
  the printed command after the `releases/` commit is pushed. `tests/test_release.py` builds two releases into a
  temporary folder and checks bytes, counts, checksums, IRIs and the series.
- The resolver renders `{B}dataset` and `{B}dataset/{version}` (and its distributions) from those files.

## Resolving IRIs

The soa-tables Pages site has no file under `id/`, so GitHub Pages answers every IRI with `docs/404.html`. That page
renders the resource in the browser: a study IRI is found by `study_iri` in `register.csv`, every other instance IRI
by the `file_iri` it starts with; the page loads that one TriG into Oxigraph and shows the types, the properties
(IRIs link onwards), what refers to the resource, and for a Page the rendered image from the published SoA excerpt.
`{B}terms/…` IRIs are rendered from the shapes file on main (label, comment, the shapes that use the term; for a
concept, the shapes that allow it; for a concept scheme, its concepts). With `?commit=<40-hex>` a term page reads the
shapes at that soa-tables commit instead, and says so (B56); links to terms from an instance page carry its graph's
`codeCommit`, so a term is shown as the graph that uses it was built against. The term IRI itself carries no version. An
excluded protocol shows its reason. The HTTP status stays 404: the page is for people; programs read the TriG or use
`sparql.html`. `tests/test_resolver_page.py` checks the routing rule against every TriG.
