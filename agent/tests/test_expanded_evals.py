from collections import Counter
from devpilot_agent.diff_parser import parse_unified_diff
from evals.expanded_cases import CASES, COUNTS
from evals.run_eval import build_diff
from evals.run_expanded import run


def test_corpus_labels_and_uniqueness():
    assert len(CASES) == len({c["id"] for c in CASES}) == 1000
    assert len({(c["language"], c["after"]) for c in CASES}) == 1000
    assert Counter(c["language"] for c in CASES) == COUNTS
    assert sum(bool(c["expected"]) for c in CASES) == 700
    for c in CASES:
        diff = build_diff(c["path"], c["before"], c["after"])
        assert all(e["line"] in parse_unified_diff(diff)[c["path"]].added_lines for e in c["expected"])


def test_offline_checkpoint_resume(tmp_path):
    a = run(tmp_path, limit=8, workers=2)
    assert a["completed"] == 8 and a["errors"] == 0
    b = run(tmp_path, limit=8, workers=2)
    assert a == b
    assert len((tmp_path/"checkpoint.jsonl").read_text().splitlines()) == 8


def test_scale_dataset_labels_and_uniqueness():
    from evals.expanded_cases import SCALE_CASES
    assert len(SCALE_CASES) == len({c["id"] for c in SCALE_CASES}) == 10_000
    assert len({(c["language"], c["after"]) for c in SCALE_CASES}) == 10_000
    assert sum(bool(c["expected"]) for c in SCALE_CASES) == 7_000
    assert Counter(c["language"] for c in SCALE_CASES) == {k: v * 10 for k,v in COUNTS.items()}
