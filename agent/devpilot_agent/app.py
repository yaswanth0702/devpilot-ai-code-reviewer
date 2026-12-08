"""HTTP API used by the Spring Boot gateway (GitHub mode)."""
from __future__ import annotations

import logging
import os
import threading
import time

import pathlib

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .agent import ReviewAgent
from .discussion import ChatRequest, PreviewRequest, Source, discuss
from .llm import LLMError, make_client
from .models import ReviewRequest, ReviewResult
from .onboarding import router as onboarding_router
from .repo import GitHubRepo, InMemoryRepo
from .snippet import fix_code, review_snippet
from .verifier import VerifierConfig

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="DevPilot Agent", version="1.0.0")
app.include_router(onboarding_router)
app.mount("/static", StaticFiles(directory=pathlib.Path(__file__).parent / "static"), name="static")

_metrics = {"reviews_total": 0, "reviews_failed": 0, "comments_posted": 0, "comments_filtered": 0, "review_seconds_sum": 0.0}
_lock = threading.Lock()


def _agent() -> ReviewAgent:
    provider = os.getenv("DEVPILOT_PROVIDER", "anthropic")
    if os.getenv("DEVPILOT_MODE", "single") == "multi":
        from .multi_agent import MultiAgentReview
        return MultiAgentReview(VerifierConfig(min_confidence=float(os.getenv("DEVPILOT_MIN_CONFIDENCE", "0.5"))))
    return ReviewAgent(
        make_client(provider, os.getenv("DEVPILOT_MODEL")),
        max_steps=int(os.getenv("DEVPILOT_MAX_STEPS", "8")),
        verifier_cfg=VerifierConfig(min_confidence=float(os.getenv("DEVPILOT_MIN_CONFIDENCE", "0.5"))),
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "provider": os.getenv("DEVPILOT_PROVIDER", "anthropic"), "mode": os.getenv("DEVPILOT_MODE", "single")}


@app.get("/metrics")
def metrics() -> dict:
    with _lock:
        return dict(_metrics)


@app.post("/review", response_model=ReviewResult)
def review(req: ReviewRequest) -> ReviewResult:
    if req.diff is not None:
        repo = InMemoryRepo(req.diff, req.files or {})
    elif req.owner and req.repo and req.pr_number:
        token = os.getenv("GITHUB_TOKEN")
        if not token:
            raise HTTPException(500, "GITHUB_TOKEN not configured on the agent service")
        repo = GitHubRepo(req.owner, req.repo, req.pr_number, token)
    else:
        raise HTTPException(422, "provide either diff (+files) or owner/repo/pr_number")

    started = time.monotonic()
    try:
        result = _agent().review(repo)
    except LLMError as e:
        with _lock:
            _metrics["reviews_failed"] += 1
        raise HTTPException(502, _friendly(e)) from e
    with _lock:
        _metrics["reviews_total"] += 1
        _metrics["comments_posted"] += len(result.comments)
        _metrics["comments_filtered"] += len(result.dropped)
        _metrics["review_seconds_sum"] += time.monotonic() - started
    return result


class CheckRequest(Source):
    fix: bool = False


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    """Paste-your-code page."""
    return (pathlib.Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


@app.post("/check")
def check(req: CheckRequest) -> dict:
    """Review a standalone piece of code; optionally return a fixed version and the diff."""
    try:
        agent = _agent()
        result = review_snippet(agent, req.code, req.filename or "pasted_code")
        out: dict = {"review": result.model_dump(mode="json"), "fixed_code": None, "diff": "", "fix_notes": ""}
        if req.fix:
            fixed, diff, notes = fix_code(agent.llm, req.code, req.filename or "pasted_code", result)
            out.update(fixed_code=fixed, diff=diff, fix_notes=notes)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except (LLMError, RuntimeError) as e:
        raise HTTPException(502, _friendly(e)) from e
    return out


@app.post("/preview")
def preview(req: PreviewRequest) -> dict:
    """Prepare a proposed edit for the supplied review. This does not write any file."""
    try:
        fixed, diff, notes = fix_code(_agent().llm, req.code, req.filename, req.review_result())
    except (LLMError, RuntimeError) as e:
        raise HTTPException(502, _friendly(e)) from e
    return {"fixed_code": fixed, "diff": diff, "fix_notes": notes}


@app.post("/chat")
def chat(req: ChatRequest) -> dict:
    """Discuss a review without any file or GitHub write tools."""
    try:
        return {"answer": discuss(_agent().llm, req)}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except (LLMError, RuntimeError) as e:
        raise HTTPException(502, _friendly(e)) from e


def _friendly(e: Exception) -> str:
    msg = str(e)
    if "API key" in msg or "401" in msg[:10] or "permission" in msg.lower():
        provider = os.getenv("DEVPILOT_PROVIDER", "anthropic")
        var = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}.get(provider, "ANTHROPIC_API_KEY")
        return (f"The {provider} API key was rejected. Set a valid key with: export {var}=... "
                f"and restart `devpilot web`. (Provider said: {msg[:200]})")
    return f"LLM provider error: {msg}"
