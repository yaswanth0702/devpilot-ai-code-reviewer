from evals.approval_lifecycle import assignments, scenario, EXPECTED
from collections import Counter


def test_approval_assignments_cover_dataset():
    items = assignments()
    assert len(items) == 10000
    assert Counter(decision for _, decision in items) == EXPECTED


def test_all_approval_outcomes_with_real_graph_and_gate():
    items = assignments()
    for decision in EXPECTED:
        pair = next(item for item in items if item[1] == decision)
        result = scenario(pair)
        assert result["status"] == "passed"
        assert result["simulated_fix_pr"] == (decision == "approved")
