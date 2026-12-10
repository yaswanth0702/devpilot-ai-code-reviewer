import httpx
import pytest
from devpilot_agent.github_fixes import Approver, ApprovalError


@pytest.mark.parametrize("state,user_type,permission,environment,count,allowed", [
    ("approved", "User", "write", "devpilot-fix-approval", 1, True),
    ("rejected", "User", "write", "devpilot-fix-approval", 1, False),
    ("approved", "Bot", "write", "devpilot-fix-approval", 1, False),
    ("approved", "User", "read", "devpilot-fix-approval", 1, False),
    ("approved", "User", "write", "other", 1, False),
    ("approved", "User", "write", "devpilot-fix-approval", 0, False),
    ("approved", "User", "write", "devpilot-fix-approval", 2, False),
])
def test_native_approval_requires_one_explicit_human_review(state, user_type, permission, environment, count, allowed):
    writes = []
    def handler(request):
        if request.method != "GET":
            writes.append(request.method)
            raise AssertionError("Unexpected write")
        if request.url.path.endswith("/approvals"):
            return httpx.Response(200, json=[{"state": state, "user": {"login": "alice", "type": user_type},
                    "environments": [{"name": environment}]}] * count)
        if request.url.path.endswith("/collaborators/alice/permission"):
            return httpx.Response(200, json={"permission": permission})
        raise AssertionError(request.url.path)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        service = Approver(client, "https://api.example.test", "owner/repo")
        if allowed:
            assert service.native_reviewer("123", "devpilot-fix-approval") == "alice"
        else:
            with pytest.raises(ApprovalError):
                service.native_reviewer("123", "devpilot-fix-approval")
    assert not writes
