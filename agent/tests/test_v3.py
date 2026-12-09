import json
import time

import httpx
import pytest

from devpilot_agent.discussion import PreviewRequest
from devpilot_agent.llm import LLMError, LLMResponse, ToolCall, _post_with_retry
from devpilot_agent.multi_agent import MultiAgentReview, verification_payload
from devpilot_agent.models import ReviewComment
from devpilot_agent.repo import InMemoryRepo
from devpilot_agent.snippet import snippet_diff


CODE = "def average(values):\n    return sum(values) / len(values)\n"
COMMENT = {"path": "example.py", "line": 2, "severity": "major", "category": "bug",
           "body": "An empty list causes division by zero.", "confidence": .95}


class DisputingProvider:
    def __init__(self, provider):
        self.provider = provider
        self.model = "fake"

    def complete(self, system, messages, tools):
        names = {t.name for t in tools}
        if names == {"submit_plan"}:
            name, payload = "submit_plan", {"focus": "bugs"}
        elif names == {"verify_findings"}:
            name, payload = "verify_findings", {"keep": [], "disputed": [{"index": 0, "reason": "Need caller context"}]}
        else:
            name, payload = "submit_review", {"summary": "reviewed", "comments": [COMMENT]}
        return LLMResponse(tool_calls=[ToolCall("call", name, payload)])


def test_disputed_findings_survive_history_schema():
    repo = InMemoryRepo(snippet_diff(CODE, "example.py"), {"example.py": CODE})
    result = MultiAgentReview(client_factory=DisputingProvider).review(repo)
    assert result.verification_status == "disputed"
    assert not result.comments and result.warnings
    assert any(d.reason == "disputed: Need caller context" for d in result.dropped)
    assert len(result.specialist_reports) == 3
    saved = PreviewRequest(filename="example.py", code=CODE, review=result.model_dump())
    restored = saved.review_result()
    assert restored.dropped == result.dropped
    assert restored.specialist_reports == result.specialist_reports
    assert restored.verification_status == result.verification_status


class FailingVerifier(DisputingProvider):
    def complete(self, system, messages, tools):
        if {t.name for t in tools} == {"verify_findings"}:
            raise LLMError("timeout")
        return super().complete(system, messages, tools)


def test_verifier_failure_is_not_clean_review():
    repo = InMemoryRepo(snippet_diff(CODE, "example.py"), {"example.py": CODE})
    result = MultiAgentReview(client_factory=FailingVerifier).review(repo)
    assert result.verification_status == "unavailable"
    assert not result.comments
    assert any(d.reason.startswith("unverified:") for d in result.dropped)
    assert "not a clean review" in result.summary


def test_evidence_includes_late_source_lines():
    code = "# filler\n" * 3000 + CODE
    repo = InMemoryRepo("", {"example.py": code})
    comment = ReviewComment.model_validate({**COMMENT, "line": 3002})
    payload = verification_payload(repo, [comment])
    finding = json.loads(payload)["findings"][0]
    assert "3002:     return sum(values)" in finding["evidence"]
    assert len(payload) < 4000


def test_retry_budget_does_not_sleep_past_deadline(monkeypatch):
    sleeps = []
    monkeypatch.setattr(time, "sleep", sleeps.append)
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(429, headers={"Retry-After": "120"}))) as client:
        with pytest.raises(LLMError, match="retry exceeds"):
            _post_with_retry(client, "https://example.test", {}, {}, deadline=time.monotonic()+1)
    assert not sleeps
