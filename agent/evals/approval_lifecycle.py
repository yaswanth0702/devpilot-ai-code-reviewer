"""Full synthetic approval lifecycle using real orchestration and approval code.

Providers return known labels and template repairs. GitHub and human decisions
are simulated; no API calls, source execution, real approvals or PR writes.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import tempfile
import time

import httpx
from devpilot_agent import github_fixes as fixes
from devpilot_agent.llm import LLMResponse, ToolCall
from devpilot_agent.multi_agent import MultiAgentReview
from devpilot_agent.repo import InMemoryRepo
from devpilot_agent.snippet import snippet_diff
from .expanded_cases import SCALE_CASES, TEMPLATES, COUNTS

REPO = "simulation/repo"
HEAD = "a" * 40
TREE = "b" * 40
NEW_TREE = "c" * 40
NEW_HEAD = "d" * 40
EXPECTED = {"approved": 4000, "rejected": 1500, "unauthorized": 500,
            "stale": 500, "tampered": 500, "clean": 3000}


def assignments():
    decisions = [name for name, count in EXPECTED.items() if name != "clean" for _ in range(count)]
    random.Random(42).shuffle(decisions)
    it = iter(decisions)
    return [(case, next(it) if case["expected"] else "clean") for case in SCALE_CASES]


class SimulatedGitHub:
    def __init__(self, case, repaired, decision):
        self.case, self.repaired, self.decision = case, repaired, decision
        self.path, self.source = case["path"], case["after"]
        self.writes, self.ref, self.pr = [], None, None
        self.current = "e" * 40 if decision == "stale" else HEAD

    def handle(self, request):
        path = request.url.path.removeprefix("/repos/" + REPO)
        method = request.method
        payload = json.loads(request.content) if request.content else {}
        def respond(data, status=200):
            return httpx.Response(status, json=data)
        if method == "POST":
            self.writes.append((path, payload))
        if path in ("/actions/runs/12", "/actions/runs/13"):
            return respond({"repository": {"full_name": REPO}, "workflow_id": 3,
                            "event": "workflow_dispatch", "status": "completed", "conclusion": "success"})
        if path == "/collaborators/reviewer/permission":
            return respond({"permission": "read" if self.decision == "unauthorized" else "write"})
        if path == "/pulls/7":
            return respond({"state": "open", "head": {"repo": {"full_name": REPO}, "ref": "work", "sha": self.current}})
        if path == "/git/ref/heads/work":
            return respond({"object": {"sha": self.current}})
        if path == "/git/commits/" + HEAD:
            return respond({"tree": {"sha": TREE}})
        if path == "/git/trees/" + TREE:
            return respond({"tree": [{"path": self.path, "sha": fixes.blob_id(self.source),
                                      "type": "blob", "mode": "100644"}]})
        if path == "/git/blobs/" + fixes.blob_id(self.source):
            return respond({"content": base64.b64encode(self.source.encode()).decode()})
        if path == "/git/trees":
            assert payload["base_tree"] == TREE
            assert payload["tree"] == [{"path": self.path, "mode": "100644", "type": "blob", "content": self.repaired}]
            return respond({"sha": NEW_TREE})
        if path.startswith("/git/ref/heads/devpilot/fix-"):
            return respond({"object": {"sha": self.ref}}) if self.ref else respond({}, 404)
        if path == "/git/commits":
            assert payload["parents"] == [HEAD] and payload["tree"] == NEW_TREE
            return respond({"sha": NEW_HEAD})
        if path == "/git/refs":
            assert payload["ref"].startswith("refs/heads/devpilot/fix-")
            self.ref = payload["sha"]
            return respond({})
        if path == "/git/commits/" + NEW_HEAD:
            return respond({"tree": {"sha": NEW_TREE}, "parents": [{"sha": HEAD}]})
        if path == "/pulls" and method == "POST":
            assert payload["base"] == "work" and payload["head"].startswith("devpilot/fix-")
            self.pr = {"head": {"repo": {"full_name": REPO}}, "html_url": "https://example.test/pulls/8"}
            return respond(self.pr)
        if path == "/pulls":
            return respond([self.pr] if self.pr else [])
        raise AssertionError((method, path))


def scenario(pair):
    case, decision = pair
    started = time.monotonic()
    path, source = case["path"], case["after"]
    expected = case["expected"]
    template = next(t for t in TEMPLATES[case["language"]] if t[1] == case["template"])
    repaired = template[3].replace("NAME", Path(path).stem)
    gh = SimulatedGitHub(case, repaired, decision)
    calls = Counter()

    class Provider:
        def __init__(self, provider):
            self.provider, self.model = provider, "scripted-fixture"

        def complete(self, system, messages, tools):
            names = {t.name for t in tools}
            if names == {"submit_plan"}:
                name, data = "submit_plan", {"focus": "Review the labeled fixture"}
            elif names == {"verify_findings"}:
                name, data = "verify_findings", {"keep": [0], "disputed": []}
            elif names == {"submit_fixed_code"}:
                name, data = "submit_fixed_code", {"code": repaired, "notes": "Template correction"}
            else:
                comments = [{"path": path, "line": e["line"], "severity": "major",
                             "category": e["category"], "confidence": 0.95,
                             "body": "Labeled defect: " + case["template"]} for e in expected]
                name, data = "submit_review", {"summary": "Scripted fixture", "comments": comments}
            calls[name] += 1
            return LLMResponse(tool_calls=[ToolCall("fixture", name, data)])

    repo = InMemoryRepo(snippet_diff(source, path), {path: source})
    result = MultiAgentReview(client_factory=Provider).review(repo)
    assert len(result.specialist_reports) == 3
    assert [(c.line, c.category.value) for c in result.comments] == [(e["line"], e["category"]) for e in expected]
    assert result.verification_status == ("verified" if expected else "no_candidates")
    with tempfile.TemporaryDirectory() as tmp, httpx.Client(transport=httpx.MockTransport(gh.handle)) as client:
        folder = Path(tmp)
        digest = fixes.prepare(folder, REPO, "work", HEAD, 7, repo, None, result, fix_client_factory=Provider)
        assert gh.writes == []
        service = fixes.Approver(client, "https://api.example.test", REPO)
        if decision == "clean":
            assert not digest and not (folder / "proposal.json").exists()
            assert calls["submit_fixed_code"] == 0
        else:
            assert digest and len(digest) == 64 and calls["submit_fixed_code"] == 1
            manifest = json.loads((folder / "proposal.json").read_bytes())
            assert manifest["files"][path]["code"] == repaired
            if decision == "approved":
                service.verify_run("12", "13")
                assert service.apply(folder, digest, ["reviewer"]).endswith("/8")
                # Duplicate approval must reuse the existing PR.
                assert service.apply(folder, digest, ["reviewer"]).endswith("/8")
                assert sum(p == "/pulls" for p, _ in gh.writes) == 1
                assert sum(p == "/git/refs" for p, _ in gh.writes) == 1
            elif decision == "rejected":
                # No approval dispatch is sent when the human rejects.
                assert gh.writes == []
            else:
                if decision == "tampered":
                    (folder / "preview.diff").write_text("tampered preview")
                service.verify_run("12", "13")
                try:
                    service.apply(folder, digest, ["reviewer"])
                except fixes.ApprovalError as exc:
                    messages = {"unauthorized": "repository writer", "stale": "changed or closed",
                                "tampered": "preview does not match"}
                    assert messages[decision] in str(exc)
                else:
                    raise AssertionError("Invalid approval was accepted")
        assert bool(gh.pr) == (decision == "approved")
        if decision != "approved":
            assert gh.writes == []
    return {"id": case["id"], "language": case["language"], "scenario": decision,
            "status": "passed", "proposal_created": bool(digest), "simulated_fix_pr": bool(gh.pr),
            "seconds": time.monotonic() - started}


def run(out, language=None, workers=8, limit=None):
    items = [pair for pair in assignments() if language is None or pair[0]["language"] == language]
    if limit is not None:
        items = items[:limit]
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(scenario, items))
    counts = Counter(row["scenario"] for row in rows)
    assert len(rows) == len(items)
    if language is None and limit is None:
        assert counts == EXPECTED
    report = {"mode": "scripted providers and simulated GitHub/human decisions",
              "language": language or "all", "attempted": len(items), "passed": len(rows),
              "errors": 0, "scenarios": dict(counts), "simulated_fix_prs": sum(row["simulated_fix_pr"] for row in rows),
              "real_fix_prs": 0, "workers": workers, "wall_seconds": time.monotonic() - started, "rows": rows}
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--language", choices=list(COUNTS))
    parser.add_argument("--workers", type=int, choices=range(1, 21), default=8)
    args = parser.parse_args()
    run(args.out, args.language, args.workers)
