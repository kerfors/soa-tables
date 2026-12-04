"""tools/promote_dryrun.py: the retire/keep lists come from a plan JSON and must classify exactly the
sidecars of the staged studies (B28)."""

import importlib
import json
import sys

import pytest

from soa_tables import config

sys.path.insert(0, str(config.REPO_ROOT / "tools"))
with pytest.MonkeyPatch.context() as mp:
    mp.setenv("SOA_TABLES_COLLECTIONS", str(config.REPO_ROOT))  # read at import; unused here
    promote_dryrun = importlib.import_module("promote_dryrun")


def write_plan(tmp_path, plan):
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(plan))
    return p


def test_load_plan(tmp_path):
    p = write_plan(tmp_path, {"note": "n", "retire": ["a.json", "b.json"], "keep": ["c.json"]})
    assert promote_dryrun.load_plan(p) == ({"a.json", "b.json"}, {"c.json"})


@pytest.mark.parametrize("plan, msg", [
    ({"retire": [], "keep": [], "extra": 1}, "unknown key"),
    ({"keep": []}, "'retire' must be a list"),
    ({"retire": [], "keep": "c.json"}, "'keep' must be a list"),
    ({"retire": ["a.json"], "keep": ["a.json"]}, "in both retire and keep"),
])
def test_load_plan_rejects(tmp_path, plan, msg):
    with pytest.raises(SystemExit, match=msg):
        promote_dryrun.load_plan(write_plan(tmp_path, plan))


def test_check_plan_exact_match_passes():
    promote_dryrun.check_plan({"a.json"}, {"b.json"}, {"a.json", "b.json"})


def test_check_plan_unclassified_stops():
    with pytest.raises(SystemExit, match=r"neither retire nor keep: \['c.json'\]"):
        promote_dryrun.check_plan({"a.json"}, {"b.json"}, {"a.json", "b.json", "c.json"})


def test_check_plan_unknown_name_stops():
    with pytest.raises(SystemExit, match=r"not a sidecar of a staged study: \['typo.json'\]"):
        promote_dryrun.check_plan({"a.json", "typo.json"}, set(), {"a.json"})


def test_sweep1_record_is_a_valid_plan():
    retire, keep = promote_dryrun.load_plan(config.REPO_ROOT / "documents" / "promotion-plan-sweep1.json")
    assert len(retire) == 3 and keep == {"NCT01847274_Table_03_corrections.json"}
