"""Small stratified live benchmark, sequential to conserve free-tier capacity."""
import json
import sys
from pathlib import Path

from .expanded_cases import CASES, COUNTS
from .run_expanded import evaluate, summarize


def main():
    destination = Path(sys.argv[1])
    destination.mkdir(parents=True, exist_ok=True)
    rows = []
    for language in COUNTS:
        for defective in (True, False):
            case = next(c for c in CASES if c["language"] == language and bool(c["expected"]) == defective)
            row = evaluate(case, "multi", "gemini", None)
            rows.append(row)
            report = {"requested": 12, **summarize(rows), "rows": rows,
                      "note": "One defective and one labeled clean synthetic sample per language. Location-based scoring, not real-world accuracy."}
            (destination / "report.json").write_text(json.dumps(report, indent=2))
            print(case["id"], row["status"], flush=True)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    return 0 if report["errors"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
