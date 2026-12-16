# Identity: how soa-tables names what it transcribes

Status: decided 2026-11-20 (step 2 of the soa-tables plan). Supersedes `global-identifiers.md` for Layers 1–3.

## Why a rule

The ids in the JSON today (`act-015`, `col-003`, `xact-042`, …) are positions in lists and counters. They are
deterministic: the same input gives the same ids. But they are not identity:

- a consolidation correction (merge, split) renumbers the cross-table ids of activities it does not touch;
- a re-extraction renumbers rows, annotations and cross-table ids when rows are added, dropped or read in another order.

Measured on the published collections (2026-11-20): two runs on the same input gave identical output; with and without
consolidation corrections, 55 of 607 cross-table activities kept their members but changed id; between two extraction
sweeps of the same 45 tables, 34 activity rows, 57 annotations and 186 cross-table items were renumbered.

IRIs are therefore minted from what is printed and where, by code, never by the model.

## What an IRI is built from

| Node | IRI |
|---|---|
| File (Manifestation) | `{B}sha256/{hex}` |
| Page | `{M}/page/{n}` |
| Transcript element | `{M}/soa-tables-v{k}/{localId}` |
| Transcription | `{M}/soa-tables-v{k}` |
| Study | `{B}study/{studyKey}` |

- `{B}` is the base: `https://kerfors.github.io/soa-tables/id/`, permanent (decided 2026-12-04, B33; w3id is not
  pursued). The SoA-specific terms (`st:`) live under `{B}terms/`; provenance and document structure use standard
  terms (`rdf-interface.md`, Vocabularies).
  The IRIs resolve for people through the site's not-found page (`rdf-interface.md`, Resolving IRIs).
- `{hex}` is the SHA-256 of the protocol's file of record, all 64 characters, lowercase: the file as published,
  not a personal or annotated copy. `{M}` is that file's IRI.
- Nothing under `{M}` changes, because the bytes cannot. A new protocol version is a new file and a new `{M}`.
  "Same document, another version" is said in the register, not in an IRI.
- `{n}` is the physical page in the file, from 1.
- `{studyKey}` is the NCT id; for a study without one, the collection key (for example `CDISC_Pilot`). In the RDF
  it is the Study's `dct:identifier`.
- `soa-tables-v{k}` is the producer segment. `k` starts at 1 and changes only on a deliberate re-transcription
  (see below).
- The transcription itself is `{M}/soa-tables-v{k}`: one transcription of one file. In RDF it names the graph that
  holds the transcript's facts.

## Local ids

Every local id is built from printed position within one transcription of one file. Segments use only
`A-Za-z0-9._-`; numbers are zero-padded to fixed width (table 2 digits, row and column 3 digits). Minting fails if a
number does not fit, or if two elements get the same local id.

| Element | localId | From |
|---|---|---|
| Table | `t01` | table number |
| Activity or property row | `t01-r026` | printed `row_position` (rows and property rows share one numbering; header rows reprinted on a continued page are not counted, prompt §4) |
| Column | `t01-c005` | printed `column_position` |
| Cell | `t01-r026-c005` | row + column |
| Annotation | `t01-n-{marker}` | printed marker |

Annotations:
- A marker character outside `A-Za-z0-9._-` is written as `x` + its Unicode code point in lowercase hex: `*` → `x2a`,
  `#` → `x23`, `£` → `xa3`. A marker of several characters is written character by character.
- Where a marker is printed for more than one note in the same table, the local id adds the first row the note is
  marked on: `t01-n-x2a-r016`. Minting fails if that is still not unique.

Why these survive corrections: printed positions are unique within a table; a Layer-1 correction that adds a row
gives it its own `row_position`, and one that removes a row leaves a gap. Nothing is renumbered.

## Cross-table items

A unified activity, column or annotation is named after its member in the lowest-numbered table, prefixed `u-`:
`u-t01-r026`, `u-t01-c005`, `u-t01-n-a`. A consolidated schedule cell joins its activity and column:
`m-t01-r026-t02-c004`.

- Annotations are unified by identical text, so the lowest table can hold more than one member (the same note under
  two markers). Then the member whose local id sorts first is the anchor. Activities and columns have one member per
  table; more than one stops minting.
- A row split off by a correction becomes the anchor of its own item.
- A merge keeps the anchor of the lower table.
- An item whose members do not change keeps its IRI, whatever happens to other items.

A unified property (a header band of the consolidated table) is named the same way, after its member property row in
the lowest table: `u-t01-r003`. Property rows share the row numbering with activity rows, so this cannot collide with
a unified activity. The consolidated JSON does not list a unified property's members; they are found in the resolved
tables with consolidation's own key (the hierarchical level, or type and name for a row without level), and the
anchor is the member with the earliest table and row. Check, minting stops on a mismatch: a unified `property_id`
without suffix is the anchor table's own property id; one with suffix `-t{n}` names the anchor table.

## Parts of an item

Values that only exist inside one item are named by the printed row they sit in (`rNNN`, three digits, as for rows),
or numbered by their position in the item, from 1, two digits (`dNN`):

| Element | localId | From |
|---|---|---|
| Column property value | `u-t01-c005-r002` | printed `row_position` of the property row the value sits in, in the column's anchor table (`source_property_id`, consolidated 1.9); minting stops if the column's own table is not its anchor |
| Document reference | `u-t01-n-a-d01` | position in the unified annotation's document references |

Changed 2026-11-27 (B9): a column property value was `u-t01-c005-v01`, its position in consolidation's order (by
level, then rows without level). That order is a display choice and changed when header rows went to print order, so
the id now names the printed row instead and no display order can move it. Every property-value IRI changed once; the
producer segment stays `soa-tables-v1` (a minting rule changed before the repositories were announced, not a
re-extraction).

## Review items

| Element | localId | From |
|---|---|---|
| Match | `match-t01-r012--t02-r004` | the two source rows of a cross-table match, local ids sorted |
| Decision | `decision-ccorr-003` | the entry `id` in the consolidation corrections sidecar |
| Mark check run | `mark-check` | one per transcription: the review step's run that wrote `extracted/{protocol}_mark_check.json` (B63) |

- A match is a pair of rows the consolidation merged on similarity, kept apart as a near match, or split by a
  decision. It is named after its two rows, not after the unified activity, so it keeps its IRI when other items are
  renumbered. Two matches on the same pair stop minting.
- A decision is named after its sidecar entry. Entry ids are unique within the file and are not renumbered; the entry
  carries the rows' names, which are checked against the current labels before use (see Re-extraction).

## Redacted rows

A row whose printed name is a redaction placeholder ("CCI", flagged `is_redacted`) has no printed identity. It is
named by its row like any other row and keeps the flag. Such a row is never matched across tables automatically
(only an explicit `merge` correction joins it), and its IRI is not stable across re-extraction: a redacted row in one
transcription and a redacted row in another are not claimed to be the same.

## Re-extraction

A re-extraction is a new transcription of the same file. Its printed positions are mostly, not always, the same
(between two sweeps, 94.5 % of matched activity rows kept their position).

- Anything that points at an element (a correction, a review decision, a mapping) carries the element's label as
  well as its IRI, and is checked against the current label before use; a mismatch stops the run.
- When a re-extraction is adopted on purpose, the producer segment goes up (`soa-tables-v2`) and an explicit
  old → new map is written, made by matching on labels and printed values, with unmatched elements listed for review.

## Promise to consumers

Decided 2026-12-08 with doc-transcript, whose Activity details link protocol text to unified activities (2,486 links
to 1,057 IRIs at that date).

- An Activity IRI (a source row `t01-r016` or a unified activity `u-t01-r016`) under a producer segment always names
  the same activity. A retired IRI is never reused.
- A redacted row has no printed name to check against (see Redacted rows); for it the promise rests on the producer
  segment alone.
- A release fails if an Activity IRI of any earlier release now has another `st:name` (`tools/release.py`).
- When the producer segment goes up, the old → new map above is published as RDF: a crosswalk at a fixed path in
  soa-tables-collections, `dct:isReplacedBy` for a single successor, `st:` terms for merged, split and no successor,
  and a `prov:Activity` for the step (from and to commits). The terms are minted in `st:`, so soa-tables does not depend
  on a consumer's vocabulary. Path and terms are fixed when the first bump is planned (backlog B60).
- A bump changes every Activity IRI, also of rows that did not move, and every consumer link must be re-pointed.
  Row ids from the printed name would avoid that. They are considered only when a bump is planned, after measuring
  name stability between the two extraction sweeps (B60).

## Checks

- Mint twice from the same input: the same set of IRIs.
- Mint for all collections: no two elements share a local id under the same `{M}`.
- Unified properties: every anchor passes the `property_id` check.
- Release: no Activity IRI of an earlier release has another `st:name` at HEAD.
