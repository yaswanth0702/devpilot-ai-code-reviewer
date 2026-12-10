# DEVPILOT AI | GITHUB MULTI-AGENT CODE REVIEW

[![CI](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/workflows/ci.yml/badge.svg)](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/workflows/ci.yml)

DevPilot is an event-driven GitHub code review system built with Python, LangGraph and three LLM providers. It reviews changed code, retrieves evidence with tool calls, independently verifies findings, and posts actionable inline comments. A separate fix agent produces a patch for human approval. No web server, Java gateway, database, Docker container or cloud deployment is required.

## BENCHMARK RESULTS

**Latest verified main-branch CI: December 10, 2026** | [GitHub Actions run #48491910584](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48491910584)

### Offline evaluation and concurrency

| Metric | Result |
|---|---:|
| Persisted dataset records verified against generator | 10,000 / 10,000 |
| Offline evaluation completed (per Python version) | 10,000 / 10,000 |
| Offline harness errors | 0 |
| Regression tests passed (per Python version) | 83 / 83 |
| Scripted multi-agent graph reviews completed | 100 / 100 |
| Concurrent review workers | 20 |
| Graph simulation assertion failures | 0 |
| Graph simulation wall time (100 reviews) | 1.270 s |
| Graph simulation p95 latency | 0.675 s |

Both Python 3.10 and 3.12 CI jobs passed. The graph simulation ran on Python 3.12. Offline completion measures harness execution, not defect-detection accuracy. Scripted provider substitutes do not measure real LLM throughput.

### Dataset coverage

| Language | Defective | Labeled clean | Total |
|---|---:|---:|---:|
| Python | 1,750 | 750 | 2,500 |
| Java | 1,750 | 750 | 2,500 |
| JavaScript | 1,050 | 450 | 1,500 |
| TypeScript | 1,050 | 450 | 1,500 |
| Go | 700 | 300 | 1,000 |
| SQL | 700 | 300 | 1,000 |
| **Total** | **7,000** | **3,000** | **10,000** |

[Browse the actual JSONL dataset](datasets/) · [Evaluation reports and CI artifacts](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48491910584)

### Live LLM evaluation

| Metric | Recorded result |
|---|---:|
| Live benchmark attempts | 12 |
| Completed | 8 |
| Errors | 4 |
| Correct cases (location match, no extra findings) | 7 / 8 completed |
| **Case-level location accuracy (completed only)** | **87.5%** |
| Correct review rate across all attempts (errors count as unsuccessful) | 58.3% (7 / 12) |
| Completion rate | 66.7% (8 / 12) |
| Defect category accuracy (matched findings) | 80% |
| Location precision (completed cases only) | 83.3% |
| Location recall (completed cases only) | 100% |
| Location F1 (completed cases only) | 90.9% |
| Live smoke latency | 15.39 s |
| Live smoke tokens | 7,229 |

Case accuracy requires all expected defect locations to match within ±2 lines, without extra findings. Five completed defective cases were correctly localized; two of three completed clean cases had no findings. Category correctness is scored separately. The location-based scores exclude four incomplete reviews; the all-attempt correct review rate includes them. Provider HTTP 429/503/400 responses have occurred. The small synthetic sample does not establish production accuracy or availability.

Evidence: [live benchmark run](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48484392503) · [live smoke run](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48483651135).

### GitHub integration and approval coverage

| Stage | Recorded status |
|---|---|
| Live PR integration | [PR #4](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/pull/4): three seeded defect types detected |
| Independent review verification | [Run #48483706602](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48483706602): 3 verified findings; 1 disputed candidate withheld |
| Code fix generation | Fix proposal artifact generated in live integration |
| Human approval and fix PR creation | Approval checks and PR-creation logic tested with simulated GitHub REST |
| Real human-approved fix PR | Not yet demonstrated end to end |
| Full 10,000-case approval lifecycle | 10,000/10,000 scripted cases passed; [CI evidence](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48493103871) |

Review evidence: [latest main CI](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48491910584) · [evaluation methodology](docs/evaluation.md) · [approval design](docs/github-approvals.md).

### Full-corpus approval lifecycle simulation

The new benchmark runs the actual LangGraph review, deterministic verification, scoped fix preparation, approval permission and digest checks, and mock GitHub PR creation. All provider responses, reviewer decisions and GitHub writes are simulated. The verified distribution is 4,000 approved, 1,500 rejected, 500 unauthorized, 500 stale, 500 tampered, and 3,000 clean/no approval cases. A rejected proposal is never dispatched; invalid approvals must cause zero writes. Approved cases also check idempotent retry. All six language jobs and the aggregate check passed in [CI run #62](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48493103871): 10,000/10,000 cases, zero errors, 4,000 simulated fix PRs and zero real fix PRs.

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

## HUMAN APPROVAL INTERFACE

Native GitHub Actions approval is supported after one-time setup of the `devpilot-fix-approval` environment with required reviewers and `DEVPILOT_NATIVE_APPROVAL=true`. A verified fix proposal pauses the PR workflow at **Review deployments**; inspect the patch, then approve or reject. The application independently checks actual human approval history before opening a separate fix PR. Missing approval fails closed. [Setup instructions](docs/github-approvals.md). Native UI approval and automatic fix PR creation were verified on [PR #10](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/pull/10), producing [fix PR #11](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/pull/11). The fix PR remains unmerged.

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

## LIVE PR BENCHMARK

The [labeled live PR benchmark](docs/live-pr-benchmark/README.md) exercises three real pull requests with eight synthetic files (four clean, four defective). Each PR produces a `live-pr-metrics` artifact with precision, recall, F1, file accuracy, false positives, missed findings, tokens and provider diagnostics. Results are separate from the 10,000 scripted simulations; incomplete runs are explicitly marked. All three live reviews completed: 7/8 files correct (87.5% location-based file accuracy), 4 true positives, 1 false positive, 0 missed defects, 80% precision, 100% recall, 88.89% F1, 100% matched-category accuracy, 25% clean-file false-positive rate, and 34,365 review tokens. These results are from eight synthetic Python files, not the 10,000-case offline corpus. [Per-PR results](docs/live-pr-benchmark/README.md).
