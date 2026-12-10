"""Run DevPilot inside GitHub Actions: review a pull request (inline review) or a direct push
(commit comment), and post the result.

Reads the standard Actions environment (GITHUB_EVENT_PATH, GITHUB_REPOSITORY, GITHUB_TOKEN),
reviews the PR with the configured provider, and posts ONE review with inline comments.

    python -m devpilot_agent.github_action
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

import httpx

from .agent import IncompleteReviewError, ReviewAgent
from .github_baseline import baseline
from .github_fixes import Approver, ApprovalError, approval_note
from .diff_parser import filter_code_diff
from .llm import LLMError, make_client
from .models import ReviewComment, ReviewResult
from .repo import GitHubCommitRepo, GitHubRepo
from .verifier import VerifierConfig

log = logging.getLogger("devpilot.action")
MARKER = "<!-- devpilot-review -->"


def format_comment(c: ReviewComment) -> str:
    text = f"**{c.severity.value.upper()}** · {c.category.value}\n\n{c.body}"
    if c.suggestion:
        text += f"\n\n**Suggested fix:** {c.suggestion}"
    return text + f"\n\n<sub>DevPilot · confidence {c.confidence:.2f}</sub>"


def format_summary(r: ReviewResult, model: str) -> str:
    lines = [MARKER, "### 🤖 DevPilot review", "", r.summary, ""]
    if not r.comments:
        if r.warnings or r.dropped or r.verification_status in {"unavailable", "disputed"}:
            lines.append("No verified findings. This does not establish that the changed code is clean.")
        else:
            lines.append("No issues found in the changed lines.")
    if r.agent_runs:
        lines += ["", f"**Verification:** {r.verification_status}",
                  f"**Tokens:** {r.input_tokens} input / {r.output_tokens} output",
                  "", "| Role | Provider | Seconds | Tool calls |",
                  "| --- | --- | ---: | ---: |"]
        for run in r.agent_runs:
            lines.append(f"| {run.role} | {run.provider} | {run.seconds:.2f} | {run.tool_calls} |")
        lines += ["", "**Provider attempts**"]
        for run in r.agent_runs:
            if run.attempts:
                lines.append(f"- {run.role}: " + ", ".join(run.attempts))
    if r.warnings:
        lines += ["", "**Review warnings**", *("- " + warning for warning in r.warnings)]
    if r.dropped and r.agent_runs:
        lines += ["", "**Unverified or filtered candidates (not inline comments)**"]
        for item in r.dropped[:20]:
            lines.append(f"- `{item.comment.path}:{item.comment.line}`: {item.reason}")
    lines.append(
        f"<sub>{len(r.comments)} comment(s) · {len(r.dropped)} filtered by verifier · "
        f"{r.tool_calls} tool calls · model `{model}`</sub>"
    )
    return "\n".join(lines)


def post_review(client: httpx.Client, api: str, owner: str, repo: str, pr: int, head_sha: str,
                result: ReviewResult, model: str, note: str = "") -> str:
    """Post inline comments; if GitHub rejects a line (422), fall back to listing them in the body."""
    url = f"{api}/repos/{owner}/{repo}/pulls/{pr}/reviews"
    body = {
        "commit_id": head_sha,
        "event": "COMMENT",  # never approve or block: a human stays in charge
        "body": format_summary(result, model) + note,
        "comments": [{"path": c.path, "line": c.line, "side": "RIGHT", "body": format_comment(c)} for c in result.comments],
    }
    r = client.post(url, json=body)
    if r.status_code == 422 and result.comments:
        log.warning("GitHub rejected inline comments (%s); posting them in the review body", r.text[:200])
        listed = "\n\n".join(f"**`{c.path}:{c.line}`** {format_comment(c)}" for c in result.comments)
        body["comments"] = []
        body["body"] = body["body"] + "\n\n---\n\n" + listed
        r = client.post(url, json=body)
    r.raise_for_status()
    return "inline" if body["comments"] else "body"


def format_commit_comment(r: ReviewResult, model: str, server: str, owner: str, repo: str, sha: str) -> str:
    """Commit comments can't be anchored to diff lines reliably, so issues are listed with links."""
    lines = [format_summary(r, model)]
    for c in r.comments:
        link = f"{server}/{owner}/{repo}/blob/{sha}/{c.path}#L{c.line}"
        lines += ["", "---", "", f"[`{c.path}:{c.line}`]({link}) " + format_comment(c)]
    return "\n".join(lines)


def _api_client(token: str) -> httpx.Client:
    return httpx.Client(timeout=30, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })


def _make_agent():
    provider = os.getenv("DEVPILOT_PROVIDER", "gemini")
    # The GitHub product always runs the LangGraph pipeline. Mock single-agent
    # execution is retained solely as a deterministic test adapter.
    if provider != "mock" or os.getenv("DEVPILOT_MODE") == "multi":
        from .multi_agent import MultiAgentReview, KEYS
        if os.getenv("DEVPILOT_REQUIRE_ALL_PROVIDERS", "true") == "true":
            missing = [key for key in KEYS.values() if not os.getenv(key)]
            if missing:
                print("Missing repository secrets: " + ", ".join(missing), file=sys.stderr)
                raise LLMError("Required provider keys missing")
        agent = MultiAgentReview(VerifierConfig(min_confidence=float(os.getenv("DEVPILOT_MIN_CONFIDENCE", "0.5"))))
        return agent, "multi", "gemini/groq/openrouter"
    llm = make_client(provider, os.getenv("DEVPILOT_MODEL") or None)
    agent = ReviewAgent(
        llm,
        max_steps=int(os.getenv("DEVPILOT_MAX_STEPS", "8")),
        verifier_cfg=VerifierConfig(min_confidence=float(os.getenv("DEVPILOT_MIN_CONFIDENCE", "0.5"))),
    )
    return agent, provider, getattr(llm, "model", provider)


class _CodeOnly:
    """Wraps a repo so the agent only sees code files in the diff."""

    def __init__(self, inner, diff: str):
        self._inner, self._diff = inner, diff
        self.head_sha = getattr(inner, "head_sha", None)

    def diff(self) -> str:
        return self._diff

    def read_file(self, path):
        return self._inner.read_file(path)

    def list_files(self):
        return self._inner.list_files()


def _code_only(target):
    """Returns (repo_to_review or None if nothing to review, skipped_paths)."""
    if os.getenv("DEVPILOT_REVIEW_FILES", "code") == "all":
        return (target if target.diff().strip() else None), []
    code_diff, skipped = filter_code_diff(target.diff())
    if skipped:
        print(f"Skipping {len(skipped)} non-code file(s): {', '.join(skipped[:10])}{' ...' if len(skipped) > 10 else ''}")
    if not code_diff.strip():
        print("No code files changed; nothing to review.")
        return None, skipped
    return _CodeOnly(target, code_diff), skipped


def _finish(result: ReviewResult, model: str) -> int:
    report_path = os.getenv("DEVPILOT_REPORT_PATH")
    if report_path:
        path = Path(report_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    summary_file = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a") as f:
            f.write(format_summary(result, model) + "\n")
    if result.verification_status == "unavailable":
        print("Review incomplete: verification unavailable.", file=sys.stderr)
        return 2
    if os.getenv("DEVPILOT_FAIL_ON_CRITICAL", "false") == "true" and any(c.severity.value == "critical" for c in result.comments):
        print("Critical issue found; failing the check (fail-on-critical is on).")
        return 1
    return 0


def review_push(event: dict, token: str, force_baseline: bool = False) -> int:
    after, before = event.get("after"), event.get("before")
    if event.get("deleted") or not after or after == GitHubCommitRepo.ZERO:
        print("Branch deleted; nothing to review.")
        return 0
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/", 1)
    client = _api_client(token)

    ref = event.get("ref", "")
    if ref and (not ref.startswith("refs/heads/") or ref.startswith("refs/heads/devpilot/fix-")):
        return 0
    branch = ref.removeprefix("refs/heads/")
    if branch == "devpilot/setup-review":
        return 0
    repository = event.get("repository", {})
    run_baseline = force_baseline
    if not run_baseline and branch and branch == repository.get("default_branch"):
        if not before or before == GitHubCommitRepo.ZERO:
            run_baseline = True
        else:
            # Actions strips per-commit path lists from push payloads. Look at the
            # actual file before and after the push, including bootstrap PR merges.
            path = f"{GitHubRepo.API}/repos/{owner}/{repo}/contents/.github/workflows/devpilot-review.yml"
            old = client.get(path, params={"ref": before})
            if old.status_code == 404:
                new = client.get(path, params={"ref": after})
                if new.status_code != 404:
                    new.raise_for_status()
                    run_baseline = True
            else:
                old.raise_for_status()
    coverage = ""
    if run_baseline:
        target, coverage = baseline(client, f"{GitHubRepo.API}/repos/{owner}/{repo}", after)
        if not target.diff().strip():
            print(coverage)
            return 0
    else:
        # A merged PR has its own review. The installation commit still needs a first baseline.
        pulls = client.get(f"{GitHubRepo.API}/repos/{owner}/{repo}/commits/{after}/pulls")
        if pulls.status_code == 200 and any(p.get("merged_at") for p in pulls.json()):
            print("Push comes from a merged pull request that was already reviewed; skipping.")
            return 0
        target, _ = _code_only(GitHubCommitRepo(owner, repo, before, after, token))
        if target is None:
            return 0
    agent, provider, model = _make_agent()
    print(f"DevPilot reviewing push {before[:7] if before else '(new)'}..{after[:7]} on {owner}/{repo} with {provider} ({model})")
    result = agent.review(target)
    print(f"{len(result.comments)} comment(s), {len(result.dropped)} filtered, {result.tool_calls} tool calls")

    if coverage:
        result.summary = coverage + "\n\n" + result.summary
    note = approval_note(None, after, branch, target, agent, result)
    server = os.getenv("GITHUB_SERVER_URL", "https://github.com")
    r = client.post(f"{GitHubRepo.API}/repos/{owner}/{repo}/commits/{after}/comments",
                    json={"body": format_commit_comment(result, model, server, owner, repo, after) + note})
    r.raise_for_status()
    print("Review posted as a commit comment.")
    return _finish(result, model)


def main() -> int:
    try:
        return _run()
    except IncompleteReviewError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except LLMError as exc:
        # RoutedClient only logs classified provider errors. Never echo raw provider bodies.
        from .multi_agent import failure_reason
        print("Review incomplete: " + failure_reason(exc) + ". See provider diagnostics above.", file=sys.stderr)
        return 2


def _run() -> int:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    event_path = os.environ.get("GITHUB_EVENT_PATH")
    token = os.environ.get("GITHUB_TOKEN")
    if not event_path or not token:
        print("GITHUB_EVENT_PATH and GITHUB_TOKEN are required (run inside GitHub Actions).", file=sys.stderr)
        return 2
    event = json.load(open(event_path))
    if os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch":
        mode = event["inputs"].get("operation", "baseline")
        default = event["repository"]["default_branch"]
        if os.environ["GITHUB_REF"] != "refs/heads/" + default:
            raise ApprovalError("Select the repository's default branch to run DevPilot manually")
        if mode == "approve":
            actors = [os.environ["GITHUB_ACTOR"], os.getenv("GITHUB_TRIGGERING_ACTOR") or os.environ["GITHUB_ACTOR"]]
            service = Approver(_api_client(token), GitHubRepo.API, os.environ["GITHUB_REPOSITORY"])
            run_id = event["inputs"].get("review_run", "")
            current_run = os.environ["GITHUB_RUN_ID"]
            service.verify_run(run_id, current_run)
            url = service.apply(Path(os.environ["RUNNER_TEMP"]) / "devpilot-approved",
                                event["inputs"]["proposal_digest"], actors)
            print("Approved fix PR:", url)
            return 0
        if mode != "baseline":
            raise ApprovalError("Unknown manual operation")
        return review_push({"after": os.environ["GITHUB_SHA"], "ref": os.environ["GITHUB_REF"],
                            "repository": event["repository"]}, token, force_baseline=True)
    if os.getenv("GITHUB_EVENT_NAME") == "push" or ("after" in event and "pull_request" not in event):
        return review_push(event, token)
    pr = event.get("pull_request")
    if not pr:
        print("Not a pull_request or push event; nothing to review.")
        return 0
    source_branch = pr.get("head", {}).get("ref", "")
    if source_branch.startswith("devpilot/fix-") or source_branch == "devpilot/setup-review":
        print("Skipping the generated fix pull request.")
        return 0
    if pr.get("draft") and os.getenv("DEVPILOT_REVIEW_DRAFTS", "false") != "true":
        print("Draft PR; skipping.")
        return 0

    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/", 1)
    number = int(pr["number"])
    gh = GitHubRepo(owner, repo, number, token)
    target, _ = _code_only(gh)
    if target is None:
        return 0
    agent, provider, model = _make_agent()
    print(f"DevPilot reviewing {owner}/{repo}#{number} with {provider} ({model})")
    result = agent.review(target)
    print(f"{len(result.comments)} comment(s), {len(result.dropped)} filtered, {result.tool_calls} tool calls")

    client = _api_client(token)
    head = pr.get("head", {})
    if head and (head["sha"] != gh.head_sha or
                 client.get(f"{GitHubRepo.API}/repos/{owner}/{repo}/pulls/{number}").raise_for_status().json()["head"]["sha"] != gh.head_sha):
        print("The PR changed while this review was running; skipping this superseded revision.")
        return 0
    note = approval_note(pr, gh.head_sha, head.get("ref"), target, agent, result)
    mode = post_review(client, GitHubRepo.API, owner, repo, number, gh.head_sha, result, model, note)
    print(f"Review posted ({mode} comments).")
    return _finish(result, model)


if __name__ == "__main__":
    sys.exit(main())
