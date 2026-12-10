"""Score real GitHub review artifacts against fixed labels. No model calls."""
import argparse
import json
import os
from pathlib import Path


def divide(a, b):
    return a / b if b else None


def score(cases, report, review_ok=True):
    expected = [dict(e, path=c["path"]) for c in cases for e in c["expected"]]
    if not review_ok or not report or report.get("verification_status") in ("unavailable", "not_applicable"):
        return {"attempted_files": len(cases), "completed_files": 0, "status": "incomplete",
                "expected_defects": len(expected), "reason": "Live review failed or report unavailable"}
    comments = report["comments"]
    unused = set(range(len(expected)))
    matches, extras = [], []
    for c in comments:
        possible = [i for i in unused if expected[i]["path"] == c["path"]
                    and abs(expected[i]["line"] - c["line"]) <= 2]
        if not possible:
            extras.append(c)
            continue
        i = min(possible, key=lambda i: (abs(expected[i]["line"] - c["line"]), i))
        unused.remove(i)
        matches.append({"expected": expected[i], "actual": c,
                        "category_correct": expected[i]["category"] == c["category"]})
    missed = [expected[i] for i in sorted(unused)]
    tp, fp, fn = len(matches), len(extras), len(missed)
    clean = [c for c in cases if not c["expected"]]
    clean_fp = sum(any(f["path"] == c["path"] for f in extras) for c in clean)
    correct = sum(not any(f["path"] == c["path"] for f in extras + missed) for c in cases)
    return {"status": "completed", "attempted_files": len(cases), "completed_files": len(cases),
            "expected_defects": len(expected), "tp": tp, "fp": fp, "fn": fn,
            "precision": divide(tp, tp + fp), "recall": divide(tp, tp + fn),
            "f1": divide(2 * tp, 2 * tp + fp + fn),
            "correct_files": correct, "file_accuracy": divide(correct, len(cases)),
            "exact_pr_match": fp == 0 and fn == 0,
            "category_correct": sum(m["category_correct"] for m in matches),
            "category_accuracy": divide(sum(m["category_correct"] for m in matches), tp),
            "clean_files": len(clean), "clean_files_with_findings": clean_fp,
            "clean_false_positive_rate": divide(clean_fp, len(clean)),
            "input_tokens": report.get("input_tokens"), "output_tokens": report.get("output_tokens"),
            "tool_calls": report.get("tool_calls"), "verification": report.get("verification_status"),
            "agent_runs": report.get("agent_runs", []),
            "matches": matches, "false_positives": extras, "missed": missed}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--review-result", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    batch = next(b for b in manifest["batches"] if b["branch"] == args.branch)
    report = json.loads(args.report.read_text()) if args.report.is_file() else None
    metrics = score(batch["cases"], report, args.review_result == "success")
    metrics.update({"mode": "actual live review; synthetic labels", "branch": args.branch,
                    "run_id": os.getenv("GITHUB_RUN_ID"), "head_sha": os.getenv("BENCHMARK_HEAD_SHA")})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(metrics, indent=2))
    summary = {k:v for k,v in metrics.items() if k not in ("matches", "false_positives", "missed", "agent_runs")}
    print(json.dumps(summary, indent=2))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("## Live PR benchmark metrics\n\n| Metric | Value |\n|---|---|\n")
            for key, val in summary.items():
                f.write(f"| {key} | {val if val is not None else 'N/A'} |\n")


if __name__ == "__main__":
    main()
