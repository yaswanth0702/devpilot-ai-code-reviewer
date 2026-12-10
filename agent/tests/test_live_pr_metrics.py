from evals.live_pr_metrics import score


def test_live_metrics_misses_and_false_positives():
    cases = [{"path": "a.py", "expected": [{"line": 5, "category": "bug"}]},
             {"path": "b.py", "expected": []},
             {"path": "c.py", "expected": [{"line": 4, "category": "security"}]}]
    result = {"verification_status": "verified", "comments": [
        {"path": "a.py", "line": 5, "category": "bug"},
        {"path": "b.py", "line": 1, "category": "bug"}]}
    metrics = score(cases, result)
    assert (metrics["tp"], metrics["fp"], metrics["fn"]) == (1, 1, 1)
    assert metrics["precision"] == metrics["recall"] == metrics["f1"] == .5
    assert metrics["file_accuracy"] == 1/3
    assert metrics["clean_false_positive_rate"] == 1
    assert score(cases, result, False)["status"] == "incomplete"


def test_clean_case_is_correct_with_undefined_defect_metrics():
    result = score([{"path": "a.py", "expected": []}],
                   {"verification_status": "no_candidates", "comments": []})
    assert result["file_accuracy"] == 1
    assert result["precision"] is None and result["recall"] is None
