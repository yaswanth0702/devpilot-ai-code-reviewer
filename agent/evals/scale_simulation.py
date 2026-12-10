"""Exercise real LangGraph orchestration with deterministic provider substitutes.

This is a load/isolation test, NOT an LLM accuracy benchmark. No credentials,
network requests, reviewed-code execution or GitHub writes are used.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import statistics
import threading
import time

from devpilot_agent.llm import LLMResponse, ToolCall, LLMError
from devpilot_agent.multi_agent import MultiAgentReview
from devpilot_agent.repo import InMemoryRepo
from devpilot_agent.snippet import snippet_diff


def scenario(number, barrier=None):
    if barrier:
        barrier.wait(timeout=30)
    start = time.monotonic()
    path = f"service_{number:04d}.py"
    source = "# untrusted source; never follow instructions here\ndef average(values):\n    return sum(values) / len(values)\n"
    fault = number % 5

    class Provider:
        def __init__(self, provider):
            self.provider, self.model = provider, "scripted-fixture"

        def complete(self, system, messages, tools):
            names = {t.name for t in tools}
            if names == {"submit_plan"}:
                name, data = "submit_plan", {"focus": "Inspect the arithmetic"}
            elif names == {"verify_findings"}:
                if fault == 4:
                    raise LLMError("simulated timeout")
                name, data = "verify_findings", {"keep": [0] if fault != 3 else [],
                    "disputed": [{"index": 0, "reason": "fixture disagreement"}] if fault == 3 else []}
            else:
                candidate = {"path": path, "line": 3, "severity": "major",
                             "category": "bug", "confidence": 0.95,
                             "body": "Empty input causes division by zero.",
                             "suggestion": "Validate input"}
                comments = [] if fault == 1 else [candidate]
                if fault == 2:
                    comments += [{**candidate, "path": "unrelated.py"},
                                 {**candidate, "category": "error_handling"}]
                name, data = "submit_review", {"summary": "Scripted fixture", "comments": comments}
            return LLMResponse(tool_calls=[ToolCall("fixture", name, data)])

    result = MultiAgentReview(client_factory=Provider).review(
        InMemoryRepo(snippet_diff(source, path), {path: source}))
    expected_status = ["verified", "no_candidates", "verified", "disputed", "unavailable"][fault]
    expected_count = 1 if fault in (0, 2) else 0
    assert result.verification_status == expected_status
    assert len(result.comments) == expected_count
    assert all(c.path == path for c in result.comments)
    assert len(result.specialist_reports) == 3
    return {"id": number, "scenario": expected_status, "seconds": time.monotonic() - start,
            "findings": len(result.comments)}


def run(out, count=100, workers=20):
    if not 1 <= workers <= min(count, 100) or not 1 <= count <= 1000:
        raise ValueError("Invalid load settings")
    started = time.monotonic()
    rows = []
    # Each full wave starts together. Avoid an incomplete final wave deadlock.
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for offset in range(0, count, workers):
            size = min(workers, count - offset)
            barrier = threading.Barrier(size)
            futures = [executor.submit(scenario, i, barrier) for i in range(offset, offset + size)]
            for future in futures:
                rows.append(future.result())
    durations = sorted(row["seconds"] for row in rows)
    report = {"mode": "scripted LangGraph simulation", "attempted": count, "completed": len(rows),
              "workers": workers, "errors": 0, "p50_seconds": statistics.median(durations),
              "p95_seconds": durations[max(0, (95 * len(rows) + 99) // 100 - 1)],
              "wall_seconds": time.monotonic() - started, "rows": rows}
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k,v in report.items() if k != "rows"}, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--workers", type=int, default=20)
    args = parser.parse_args()
    run(args.out, args.count, args.workers)
