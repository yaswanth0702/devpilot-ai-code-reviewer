from evals.scale_simulation import run


def test_simulated_graph_outcomes_and_isolation(tmp_path):
    report = run(tmp_path / "report.json", count=10, workers=5)
    assert report["completed"] == 10 and report["errors"] == 0
    assert {row["scenario"] for row in report["rows"]} == {"verified", "no_candidates", "disputed", "unavailable"}
