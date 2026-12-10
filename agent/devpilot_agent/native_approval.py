"""Apply the exact same-run proposal only after a GitHub environment review."""
import os
from pathlib import Path

from .github_fixes import Approver, ApprovalError
from .github_action import _api_client
from .repo import GitHubRepo


def main():
    # A rerun can carry review history from a prior attempt. Require a fresh PR
    # review run instead of accepting an ambiguous historical approval.
    if os.environ.get("GITHUB_RUN_ATTEMPT") != "1":
        raise ApprovalError("Start a fresh PR review instead of rerunning approval")
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        raise ApprovalError("Native approval is limited to PR review runs")
    service = Approver(_api_client(os.environ["GITHUB_TOKEN"]), GitHubRepo.API,
                       os.environ["GITHUB_REPOSITORY"])
    run_id = os.environ["GITHUB_RUN_ID"]
    actor = service.native_reviewer(run_id, "devpilot-fix-approval")
    folder = Path(os.environ["RUNNER_TEMP"]) / "devpilot-approved"
    url = service.apply(folder, os.environ["DEVPILOT_PROPOSAL_DIGEST"], [actor])
    print("Approved fix PR:", url)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(f"Approved by @{actor}. [Separate fix pull request]({url}). No merge performed.\n")


if __name__ == "__main__":
    main()
