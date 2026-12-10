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


def test_case_accuracy_accounts_for_extra_findings_and_incomplete_reviews():
    from evals.run_expanded import summarize
    def row(clean, tp, fp, fn):
        return dict(status="ok", clean=clean, tp=tp, fp=fp, fn=fn,
                    category_correct=tp, seconds=1, tokens=0)
    rows = [row(False, 1, 0, 0) for _ in range(5)] + [row(True, 0, 0, 0) for _ in range(2)]
    rows += [row(True, 0, 1, 0)] + [{"status": "error"} for _ in range(4)]
    report = summarize(rows)
    assert report["correct_cases"] == 7
    assert report["case_accuracy"] == 7 / 8
    assert report["correct_review_rate"] == 7 / 12
    assert report["completion_rate"] == 8 / 12
    assert summarize([row(False, 1, 1, 0), row(False, 0, 0, 1)])["case_accuracy"] == 0
    assert summarize([{"status": "error"}])["case_accuracy"] is None
    assert summarize([])["correct_review_rate"] is None
