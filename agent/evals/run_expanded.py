"""Parallel, resumable synthetic benchmark. No paid provider fallback is configured."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import statistics
import time

from devpilot_agent.agent import ReviewAgent
from devpilot_agent.llm import make_client
from devpilot_agent.multi_agent import MultiAgentReview, _guard
from devpilot_agent.repo import InMemoryRepo

from .expanded_cases import CASES, SCALE_CASES
from .run_eval import build_diff, score_case


def evaluate(case, mode, provider, model):
    started = time.monotonic()
    try:
        if mode == "multi":
            agent = MultiAgentReview()
        else:
            llm = make_client(provider, model)
            if provider != "mock":
                llm.request_guard = lambda: _guard(provider)
            agent = ReviewAgent(llm)
        diff = build_diff(case["path"], case["before"], case["after"])
        result = agent.review(InMemoryRepo(diff, {case["path"]: case["after"]}))
        if result.verification_status == "unavailable":
            return {"id": case["id"], "language": case["language"], "clean": not case["expected"],
                    "status": "error", "error_type": "VerificationUnavailable",
                    "seconds": time.monotonic()-started, "expected": case["expected"],
                    "review": result.model_dump(mode="json")}
        return {"id": case["id"], "language": case["language"], "clean": not case["expected"],
                "status": "ok", **score_case(case, result.comments), "seconds": time.monotonic()-started,
                "tokens": result.input_tokens+result.output_tokens,
                "expected": case["expected"], "review": result.model_dump(mode="json"),
                "agent_runs": [r.model_dump(mode="json") for r in result.agent_runs]}
    except Exception as exc:
        from devpilot_agent.multi_agent import failure_reason
        return {"id": case["id"], "language": case["language"], "clean": not case["expected"],
                "status": "error", "error_type": type(exc).__name__, "reason": failure_reason(exc),
                "expected": case["expected"], "seconds": time.monotonic()-started}


def summarize(rows):
    ok = [r for r in rows if r["status"] == "ok"]
    tp, fp, fn = (sum(r[k] for r in ok) for k in ("tp", "fp", "fn"))
    p = tp/(tp+fp) if tp+fp else 0
    r = tp/(tp+fn) if tp+fn else 0
    clean = [r for r in ok if r["clean"]]
    # A case is correct only if every labeled location is matched and no extra finding is posted.
    correct = sum(row["fp"] == 0 and row["fn"] == 0 for row in ok)
    latency = sorted(r["seconds"] for r in ok)
    return {"attempted": len(rows), "completed": len(ok), "errors": len(rows)-len(ok),
            "correct_cases": correct,
            "case_accuracy": correct/len(ok) if ok else None,
            "correct_review_rate": correct/len(rows) if rows else None,
            "completion_rate": len(ok)/len(rows) if rows else None,
            "precision": p, "recall": r, "f1": 2*p*r/(p+r) if p+r else 0,
            "category_accuracy": sum(r["category_correct"] for r in ok)/tp if tp else 0,
            "clean_false_positive_rate": sum(r["fp"] > 0 for r in clean)/len(clean) if clean else None,
            "p50_seconds": statistics.median(latency) if latency else None,
            "p95_seconds": latency[max(0, (95*len(latency)+99)//100-1)] if latency else None,
            "tokens": sum(r["tokens"] for r in ok)}


def run(out: Path, mode="single", provider="mock", model=None, limit=1000, workers=2, retry_errors=False, scale=False):
    corpus = SCALE_CASES if scale else CASES
    if not 1 <= limit <= len(corpus) or not 1 <= workers <= 8:
        raise ValueError(f"limit must be 1..{len(corpus)} and workers 1..8")
    if mode == "multi" and provider == "mock":
        raise ValueError("Multi-agent live evaluation requires real provider keys; mock is not a real LLM.")
    # Interleave languages and clean/defective examples in small smoke runs.
    import random
    cases = list(corpus)
    random.Random(42).shuffle(cases)
    cases = cases[:limit]
    fingerprint = hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()
    manifest = {"mode": mode, "provider": provider, "model": model, "dataset_sha256": fingerprint, "requested": limit}
    out.mkdir(parents=True, exist_ok=True)
    manifest_path, checkpoint = out/"manifest.json", out/"checkpoint.jsonl"
    if manifest_path.exists() and json.loads(manifest_path.read_text()) != manifest:
        raise ValueError("Checkpoint configuration differs; choose a new output directory.")
    manifest_path.write_text(json.dumps(manifest, indent=2))
    rows = {}
    if checkpoint.exists():
        for line in checkpoint.read_text().splitlines():
            row = json.loads(line)
            rows[row["id"]] = row
    pending = [c for c in cases if c["id"] not in rows or (retry_errors and rows[c["id"]]["status"] == "error")]
    with checkpoint.open("a") as journal, ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(evaluate, c, mode, provider, model) for c in pending]
        for future in as_completed(futures):
            row = future.result()
            rows[row["id"]] = row
            journal.write(json.dumps(row)+"\n")
            journal.flush()
    ordered = [rows[c["id"]] for c in cases if c["id"] in rows]
    report = {**manifest, **summarize(ordered),
              "by_language": {lang: summarize([r for r in ordered if r["language"] == lang])
                              for lang in sorted({r["language"] for r in ordered})},
              "rows": ordered}
    (out/"report.json").write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["single", "multi"], default="single")
    parser.add_argument("--provider", choices=["mock", "gemini", "groq", "openrouter"], default="mock")
    parser.add_argument("--model")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--retry-errors", action="store_true")
    parser.add_argument("--scale", action="store_true", help="Use the 10,000-case synthetic corpus")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.out, args.mode, args.provider, args.model, args.limit, args.workers, args.retry_errors, args.scale)
    print(json.dumps({k:v for k,v in report.items() if k != "rows"}, indent=2))
