"""Build the calibration tree for gate.py from the published corpus (B51).

A calibration run checks the gate against the ACCEPTED corpus (README step 4). A table's accepted
state is its verified extraction where a corrections sidecar produced one, its raw extraction
otherwise: sidecars never change the raw files. Per study this writes

  OUT/<STUDY>/<STUDY>_Table_NN_extraction.json   the verified content where present, else the raw,
                                                  under the raw name gate.py globs for
  OUT/<STUDY>/*_extraction_log.md, *_notes.md    the reports check 13 and quote fidelity read

Which file a table takes is soa_tables.config.find_extraction_files, the pipeline's own rule.
Point both SOA_TABLES_STAGING and SOA_TABLES_CALIB at OUT. The tree is a copy: rebuild it before
every calibration run. Calibrate one collection at a time, with that collection's
SOA_TABLES_BASELINE.

Usage:  python tools/calib_tree.py OUT COLLECTION [COLLECTION ...]
        OUT must not exist, or be empty.
"""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from soa_tables import config

REPORT_GLOBS = ("*_extraction_log.md", "*_notes.md")


def build(out, collections):
    """Write the calibration tree under `out`; return (studies, tables, verified) counts."""
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} exists and is not empty — give a new directory")
    n_studies = n_tables = n_verified = 0
    for collection in collections:
        for study in config.list_protocols(collection):
            files = config.find_extraction_files(study, collection)
            if not files:
                continue
            dest = out / study
            if dest.exists():
                sys.exit(f"{study} is in more than one of {collections}")
            dest.mkdir(parents=True)
            for src in files:
                shutil.copy2(src, dest / src.name.replace("_extraction.verified.json", "_extraction.json"))
                n_tables += 1
                n_verified += src.name.endswith("_extraction.verified.json")
            extracted = config.get_extracted_dir(study, collection)
            for pattern in REPORT_GLOBS:
                for src in sorted(extracted.glob(pattern)):
                    shutil.copy2(src, dest / src.name)
            n_studies += 1
    return n_studies, n_tables, n_verified


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    out = Path(sys.argv[1])
    n_studies, n_tables, n_verified = build(out, sys.argv[2:])
    print(f"{out}: {n_studies} studies, {n_tables} tables ({n_verified} verified, {n_tables - n_verified} raw)")
    print(f"next:  SOA_TABLES_STAGING={out} SOA_TABLES_CALIB={out} python tools/gate.py")


if __name__ == "__main__":
    main()
