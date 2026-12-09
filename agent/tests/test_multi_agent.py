from devpilot_agent.llm import LLMResponse, ToolCall
from devpilot_agent.multi_agent import MultiAgentReview
from devpilot_agent.repo import InMemoryRepo
from devpilot_agent.snippet import snippet_diff


class Fake:
    def __init__(self, provider):
        self.provider = provider
        self.model = "fake-" + provider

    def complete(self, system, messages, tools):
        names = {t.name for t in tools}
        if names == {"submit_plan"}:
            name, payload = "submit_plan", {"focus": "check string comparison"}
        elif names == {"verify_findings"}:
            name, payload = "verify_findings", {"keep": [0]}
        else:
            name, payload = "submit_review", {"summary": "reviewed", "comments": [
                {"path": "Role.java", "line": 1, "severity": "major", "category": "bug",
                 "body": "Reference comparison can fail for equal strings.", "confidence": 0.9}]}
        return LLMResponse(tool_calls=[ToolCall("call", name, payload)], input_tokens=10, output_tokens=5)


def test_parallel_specialists_and_verification():
    code = 'return role == "admin";\n'
    repo = InMemoryRepo(snippet_diff(code, "Role.java"), {"Role.java": code})
    result = MultiAgentReview(client_factory=Fake).review(repo)
    assert len(result.comments) == 1
    assert {run.role for run in result.agent_runs} == {"orchestrator", "security", "bug", "performance", "verification"}
    assert result.input_tokens == 50
    assert result.output_tokens == 25
    assert {run.provider for run in result.agent_runs} == {"gemini", "groq", "openrouter"}
