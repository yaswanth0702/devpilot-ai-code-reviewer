# DEVPILOT AI | GITHUB MULTI-AGENT CODE REVIEW

[![CI](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/workflows/ci.yml/badge.svg)](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/workflows/ci.yml)

DevPilot is an event-driven GitHub code review system built with Python, LangGraph and three LLM providers. It reviews changed code, retrieves evidence with tool calls, independently verifies findings, and posts actionable inline comments. A separate fix agent produces a patch for human approval. No web server, Java gateway, database, Docker container or cloud deployment is required.

## ARCHITECTURE

```mermaid
flowchart TD
    A[GitHub PR or push] --> B[GitHub Actions]
    B --> C[Gemini orchestrator]
    C --> D[Gemini security specialist]
    C --> E[Groq bug specialist]
    C --> F[Groq performance specialist]
    D --> G[Deterministic validation and deduplication]
    E --> G
    F --> G
    G --> H[OpenRouter verification when candidates exist]
    H --> I[Inline comments and JSON report]
    I --> J[Gemini fix proposal]
    J --> K[Human approves exact patch digest]
    K --> L[Separate fix PR]
```

| Component | Responsibility |
|---|---|
| Orchestrator | Risk-focused review plan |
| Security specialist | Injection, authorization, secrets and unsafe code |
| Bug specialist | Logical defects, concurrency and error handling |
| Performance specialist | Evidence-backed performance findings |
| Verification agent | Evidence checking and duplicate consolidation |
| Fix agent | Scoped patch for eligible verified findings |

Each specialist has bounded tool calls, BM25 search over available changed files and numbered source reads. Parallel execution uses LangGraph; provider requests have deadlines, classified failures and configured fallback. Candidate locations, confidence and known duplicate signatures are checked before independent verification. Unverified findings are retained as diagnostics rather than posted as verified issues. An empty review does not require a verifier model call.

## PRODUCTION-ORIENTED EVALUATION

The scalable synthetic corpus contains 10,000 labeled samples (7,000 defective, 3,000 clean) across six languages. It expands the same 22 underlying defect templates, not 10,000 independent real-world bugs. CI runs the full corpus offline and exercises 100 scripted LangGraph reviews in waves of 20, covering clean reviews, duplicate and invalid candidates, disputed findings, verification failures and isolation between concurrent reviews. These are harness and reliability tests, not live AI throughput or accuracy claims.

The actual labeled records are committed as six JSONL files in [datasets/](datasets/), with a dataset card and reproducible export script. CI verifies the saved snapshot against the generator.

## VERIFIED RESULTS

| Evaluation | Recorded result |
|---|---|
| Regression CI | [Run 48486909807](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48486909807), 83 tests passed on Python 3.10 and 3.12 |
| Scale benchmark | 10,000/10,000 mock evaluation cases completed without harness errors on both Python versions |
| Concurrent graph simulation | 100/100 scripted LangGraph reviews completed; 20 concurrent workers; zero assertion failures; simulated p95 0.569 s (not live-model latency) |
| Live GitHub PR integration | [PR #4](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/pull/4), all three seeded defect types detected |
| Improved live review | [Run 48483706602](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48483706602), 3 verified findings, 1 disputed candidate withheld, fix artifact generated |
| Live synthetic smoke | [Run 48483651135](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48483651135), all three providers exercised; 15.39 seconds, 7,229 tokens |
| Live stratified benchmark | [Run 48484392503](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48484392503), 12 attempted, 8 completed, 4 errors |
| Completed-case location metrics | Precision 83.3%, recall 100%, F1 90.9%; excludes four incomplete reviews |
| Offline corpus | 1,000 generated samples across six languages, 700 defective / 300 clean, 22 templates; executed with rule-based mock, not 1,000 live LLM calls |
| Human-approved fixes | Exact patch validation and PR-creation logic exercised with simulated GitHub REST; real human approval not yet demonstrated |

The latest live integration also generated a fix proposal while falling back between providers. A subsequent smoke run encountered HTTP 429/503/400 responses and did not meet its strict all-provider coverage check. These are small synthetic evaluations, not general production accuracy or availability guarantees. See [evaluation notes](docs/evaluation.md).

## QUICK START

1. In your GitHub repository, open **Settings → Secrets and variables → Actions**.
2. Create `GEMINI_API_KEY`, `GROQ_API_KEY` and `OPENROUTER_API_KEY`.
3. Copy [the example workflow](examples/devpilot-review.yml) to `.github/workflows/devpilot-review.yml` and pin the action to a reviewed commit SHA.
4. Open a same-repository pull request. Review comments and the Actions summary appear when the run completes.

For this repository, [DevPilot review](.github/workflows/devpilot-review.yml) reviews same-repository PRs to main, direct main pushes and manually requested baseline reviews. Fork PRs and generated fix branches are excluded. See [installation and limits](docs/github-agent.md) and [patch approval](docs/github-approvals.md).

## TESTING

```bash
cd agent
python -m pip install -e '.[dev]'
pytest -q
python -m evals.run_expanded --provider mock --scale --limit 10000 --out /tmp/devpilot-offline
python -m evals.scale_simulation --count 100 --workers 20 --out /tmp/devpilot-load/report.json
```

The offline provider is a deterministic test adapter, not an LLM. Live smoke and benchmark workflows are manually triggered to avoid exhausting free quotas. Live benchmark reports retain per-case expected findings, complete model review, disputed candidates, provider telemetry and errors. Production review reports are available as short-lived Actions artifacts.

## REPOSITORY

```text
action.yml               Reusable GitHub Action
.github/workflows/       Review, CI, live evaluation, integration
agent/devpilot_agent/    LangGraph graph, tools, provider adapters, verifier
datasets/                 Versioned 10,000-record JSONL corpus
agent/evals/              Corpus generator, scoring, benchmark runners
agent/tests/              Agent, provider, API and approval regression tests
docs/                    Setup, evaluation, approval
examples/                Consumer workflow
```

## SECURITY AND LIMITS

DevPilot reads changed files via GitHub API without executing reviewed source. Use trusted same-repository workflows only; the reviewed code is sent to the configured model providers. Treat model findings and patches as suggestions, not proof. No autonomous merge. Review artifacts may contain source-derived information and are retained for seven days. Configure provider quotas and disable paid billing yourself; process-local request caps do not enforce account-wide quotas. Large diffs and source snapshots are bounded and review coverage is not exhaustive.

The previous browser and Java gateway implementation is preserved on [legacy-web-app](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/tree/legacy-web-app). It is not needed for this project.

[MIT License](LICENSE)
