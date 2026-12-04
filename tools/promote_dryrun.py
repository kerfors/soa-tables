"""Rehearse a promotion in a throwaway scratch collection.

    promote_dryrun.py PLAN.json

Does exactly what the real promotion will do, so the result can be checked before anything on the
device is touched:

  * install every staged extraction JSON and extraction log
  * delete the derived artefacts of the OLD corpus for those studies — extracted/, resolved/ and
    consolidated/. Consolidate reads resolved/, so a stale resolved JSON for a table the
    re-extraction no longer produces (CDISC_Pilot T2, NCT04004988 T2) walks back into the
    consolidated output and inflates the table count.
  * RETIRE the sidecars the plan lists under "retire" (emptied) — content the re-extraction
    reproduces natively; `op: add` is a bare append with no dedup, so leaving them would duplicate
    silently
  * KEEP the sidecars the plan lists under "keep" — human judgement no extraction can regenerate
  * INSTALL the sidecars authored at promotion review (SOA_TABLES_SIDECARS)
  * run the full published chain, including the two index steps that build the GitHub Pages tables

The plan is a small JSON file per sweep (B28): {"note": "...", "retire": [...], "keep": [...]},
sidecar file names. Every sidecar of a staged study must be in exactly one list, and every name in
the plan must be such a sidecar — otherwise the rehearsal stops before it changes anything in the
scratch tree. documents/promotion-plan-sweep1.json records the first sweep's plan.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Paths come from the environment so the harness is not tied to one machine. Defaults are derived
# from this file's location inside the repo.
#   SOA_TABLES_COLLECTIONS  the collections tree being read/rebuilt   (config.py reads this too)
#   SOA_TABLES_STAGING      where extraction agents write             (never the corpus)
#   SOA_TABLES_BLIND        blind/<STUDY>/ — the PDF and PAGEMAP.md the agents see
#   SOA_TABLES_CALIB        a copy of the ACCEPTED corpus, for calibrating checks
#   SOA_TABLES_SCRATCH      throwaway collection for rehearsals
#   SOA_TABLES_SIDECARS     corrections sidecars authored at promotion review
REPO = Path(os.environ.get("SOA_TABLES_REPO", Path(__file__).resolve().parents[1]))
REAL = Path(os.environ["SOA_TABLES_COLLECTIONS"])
SCRATCH = Path(os.environ.get("SOA_TABLES_SCRATCH", "scratch")) / "collections"
STAGING = Path(os.environ.get("SOA_TABLES_STAGING", "staging"))
SIDECARS = Path(os.environ.get("SOA_TABLES_SIDECARS", "sidecars"))
COLLECTION = os.environ.get("SOA_TABLES_COLLECTION", "usdm_data")

PLAN_KEYS = {"note", "retire", "keep"}


def load_plan(path):
    """Read a promotion plan; return (retire, keep) as sets of sidecar file names. Re-derive the
    plan per sweep — do NOT inherit it."""
    plan = json.loads(Path(path).read_text())
    unknown = set(plan) - PLAN_KEYS
    if unknown:
        sys.exit(f"plan {path}: unknown key(s) {sorted(unknown)}")
    for key in ("retire", "keep"):
        if not isinstance(plan.get(key), list) or not all(isinstance(n, str) for n in plan[key]):
            sys.exit(f"plan {path}: '{key}' must be a list of sidecar file names")
    retire, keep = set(plan["retire"]), set(plan["keep"])
    both = retire & keep
    if both:
        sys.exit(f"plan {path}: in both retire and keep: {sorted(both)}")
    return retire, keep


def check_plan(retire, keep, present):
    """Stop unless the plan classifies exactly the sidecars present in the staged studies."""
    problems = []
    missing = (retire | keep) - present
    if missing:
        problems.append(f"named in the plan but not a sidecar of a staged study: {sorted(missing)}")
    unclassified = present - retire - keep
    if unclassified:
        problems.append(f"sidecar(s) of staged studies in neither retire nor keep: {sorted(unclassified)}")
    if problems:
        sys.exit("promotion plan does not match the sidecars:\n  " + "\n  ".join(problems))


def build(retire, keep):
    if SCRATCH.parent.exists():
        shutil.rmtree(SCRATCH.parent)
    SCRATCH.parent.mkdir(parents=True)
    shutil.copytree(REAL, SCRATCH)

    # STAGING can hold studies of more than one collection; rehearse only this collection's.
    staged_all = sorted(p.name for p in STAGING.iterdir() if p.is_dir())
    studies = [s for s in staged_all if (SCRATCH / COLLECTION / "protocols" / s).is_dir()]
    for s in staged_all:
        if s not in studies:
            print(f"  {s}: not in collection {COLLECTION} — skipped")
    present = {cf.name for s in studies if any((STAGING / s).glob(f"{s}_Table_*_extraction.json"))
               for cf in (SCRATCH / COLLECTION / "protocols" / s / "soa-tables" / "extracted")
               .glob("*_corrections.json")}
    check_plan(retire, keep, present)
    installed = retired = kept = added = removed = 0
    for study in studies:
        ext = SCRATCH / COLLECTION / "protocols" / study / "soa-tables" / "extracted"
        staged = sorted((STAGING / study).glob(f"{study}_Table_*_extraction.json"))
        if not staged:
            print(f"  {study}: nothing staged — left at baseline")
            continue

        for p in list(ext.glob("*_extraction.json")) + list(ext.glob("*_extraction.verified.json")) \
                + list(ext.glob("*_extraction_viewer.html")) + list(ext.glob("*_extraction_log.md")):
            p.unlink()
            removed += 1
        for sub in ("resolved", "consolidated"):
            d = ext.parent / sub
            if d.is_dir():
                for p in d.iterdir():
                    p.unlink()
                    removed += 1

        for src in staged:
            shutil.copy2(src, ext / src.name)
            installed += 1
        for rp in sorted((STAGING / study).glob("*_extraction_log.md")):
            shutil.copy2(rp, ext / rp.name)

        for cf in sorted(ext.glob("*_corrections.json")):
            if cf.name in retire:
                d = json.loads(cf.read_text())
                n = len(d.get("corrections", []))
                d["corrections"] = []
                cf.write_text(json.dumps(d, indent=1) + "\n")
                retired += n
            elif cf.name in keep:
                kept += len(json.loads(cf.read_text()).get("corrections", []))

        for sc in sorted(SIDECARS.glob(f"{study}_*_corrections.json")):
            shutil.copy2(sc, ext / sc.name)
            added += len(json.loads(sc.read_text())["corrections"])

    print(f"  installed {installed} table(s); removed {removed} stale derived file(s)")
    print(f"  corrections: {retired} retired, {kept} kept, {added} newly authored")
    return studies


def run(studies):
    env = dict(os.environ, SOA_TABLES_COLLECTIONS=str(SCRATCH), PYTHONPATH=str(REPO))
    driver = f"""
import sys
from soa_tables.corrections import ApplyCorrectionsStep
from soa_tables.resolve import ResolveStep
from soa_tables.consolidate import ConsolidateStep
from soa_tables.visualize import VisualizeStep
from soa_tables.review_page import ReviewPageStep
from soa_tables.index_generator import IndexGeneratorStep
from soa_tables.collections_index import CollectionsIndexStep
from soa_tables.errors import Errors
from soa_tables.analytics import Analytics

STEPS = [ApplyCorrectionsStep, ResolveStep, ConsolidateStep, ReviewPageStep,
         VisualizeStep]
# The nav strip is discovered from disk when a page is rendered. build() cleared consolidated/, so
# on the first pass the consolidated page finds no review sibling. Render it
# again once every artefact exists, so its nav matches a rebuild over a populated tree.
RERENDER = [VisualizeStep]
fail = 0
for pid in {studies!r}:
    errors, analytics = Errors(), Analytics()
    data = {{'source': {{'protocol_id': pid, 'collection': '{COLLECTION}'}}}}
    for sc in STEPS + RERENDER:
        try:
            data[sc.step_name] = sc(errors, analytics).execute(data)
        except Exception as e:
            print(f'  {{pid}} {{sc.step_name}}: RAISED {{type(e).__name__}}: {{e}}')
            fail += 1
            break
    if errors.has_errors():
        for e in errors.all:
            print(f'  ERR {{pid}} [{{e.step}}] {{e.message}}')
            fail += 1
print('  per-protocol chain done')
for name, step, arg in (('index', IndexGeneratorStep, {{'source': {{'collection': '{COLLECTION}'}}}}),
                        ('root index', CollectionsIndexStep, {{}})):
    errs = Errors()
    try:
        r = step(errs, Analytics()).execute(arg)
        print(f'  {{name}}: ok  {{ {{k: v for k, v in (r or {{}}).items() if isinstance(v, (int, str))}} }}')
    except Exception as e:
        print(f'  {{name}}: RAISED {{type(e).__name__}}: {{e}}')
        fail += 1
    for e in errs.all:
        print(f'  ERR {{name}}: {{e.message}}')
        fail += 1
sys.exit(1 if fail else 0)
"""
    r = subprocess.run([sys.executable, "-c", driver], env=env, capture_output=True, text=True)
    print(r.stdout.rstrip())
    if r.stderr.strip():
        print(r.stderr.rstrip()[-2500:])
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser(description="Rehearse a promotion in a scratch collection.")
    ap.add_argument("plan", help="promotion plan JSON: {note, retire, keep} (sidecar file names)")
    args = ap.parse_args()
    retire, keep = load_plan(args.plan)
    print(f"-- plan {args.plan}: {len(retire)} retire, {len(keep)} keep --")
    print("-- build scratch --")
    studies = build(retire, keep)
    print("\n-- full published chain --")
    ok = run(studies)
    print("\n-- row audit --")
    env = dict(os.environ, SOA_TABLES_COLLECTIONS=str(SCRATCH), PYTHONPATH=str(REPO))
    r = subprocess.run([sys.executable, "-m", "soa_tables.row_audit", "--collection", COLLECTION], env=env,
                       capture_output=True, text=True)
    tail = [l for l in r.stdout.splitlines() if "protocols," in l]
    print("  " + (tail[-1] if tail else "no output"))
    print(f"\npromotion rehearsal: {'clean' if ok else 'ERRORS — see above'}")


if __name__ == "__main__":
    main()
