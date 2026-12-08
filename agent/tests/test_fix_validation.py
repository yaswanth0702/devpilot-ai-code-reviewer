import pytest
from devpilot_agent.llm import LLMResponse, ScriptedLLM, ToolCall
from devpilot_agent.models import ReviewComment, ReviewResult
from devpilot_agent.snippet import fix_code


def test_invalid_python_patch_is_rejected():
    llm = ScriptedLLM(lambda *_: LLMResponse(tool_calls=[
        ToolCall("fix","submit_fixed_code",{"code":"def broken(:\n", "notes":""})]))
    review = ReviewResult(summary="review",comments=[ReviewComment(path="a.py",line=1,severity="major",
        category="bug",body="Fix this defective function",confidence=0.9)])
    with pytest.raises(RuntimeError, match="syntax validation"):
        fix_code(llm, "def original():\n    pass\n", "a.py", review)
