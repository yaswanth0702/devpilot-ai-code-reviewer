"""Live smoke test using synthetic code only; no GitHub write or local server."""
import os
import sys
import time

from devpilot_agent.multi_agent import KEYS, MultiAgentReview, failure_reason
from devpilot_agent.repo import InMemoryRepo
from devpilot_agent.snippet import snippet_diff
from devpilot_agent.llm import LLMError

CODE = """def average(numbers):
    return sum(numbers) / len(numbers)

average([])
"""


def main():
    missing = [key for key in KEYS.values() if not os.getenv(key)]
    if missing:
        print("LIVE SMOKE SKIPPED: missing repository secrets: " + ", ".join(missing))
        return 2
    start = time.monotonic()
    try:
        result = MultiAgentReview().review(InMemoryRepo(
            snippet_diff(CODE, "smoke.py"), {"smoke.py": CODE}))
    except LLMError as exc:
        print("LIVE SMOKE FAILED: " + failure_reason(exc))
        return 1
    print(f"Elapsed seconds: {time.monotonic() - start:.2f}")
    print(f"Verification: {result.verification_status}; verified findings: {len(result.comments)}")
    for run in result.agent_runs:
        print(run.role, run.provider, run.seconds, run.attempts)
    print(f"Tokens: {result.input_tokens} input / {result.output_tokens} output")
    roles = {run.role for run in result.agent_runs}
    providers = {run.provider for run in result.agent_runs}
    detected = any(c.path == "smoke.py" and c.line in (2, 4) and c.category.value in {"bug", "error_handling"}
                   for c in result.comments)
    if (roles != {"orchestrator", "security", "bug", "performance", "verification"}
            or not {"gemini", "groq", "openrouter"}.issubset(providers)
            or not detected or result.verification_status not in {"verified", "disputed"}):
        print("LIVE SMOKE FAILED: required provider coverage or verified seeded bug missing")
        return 1
    print("LIVE SMOKE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
