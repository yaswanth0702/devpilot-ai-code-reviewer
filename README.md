# DEVPILOT: GITHUB MULTI-AGENT CODE REVIEW

**V3 is GitHub-first.** DevPilot is a reusable Python/LangGraph agent that automatically reviews GitHub pull requests and main-branch pushes without a persistent server. Gemini coordinates and checks security, Groq reviews bugs and performance in parallel, and OpenRouter verifies findings. The agent posts inline comments and can prepare exact fix proposals for human approval.

Start with the [GitHub agent installation and architecture](docs/github-agent.md). The standalone agent needs only GitHub Actions and the three configured API secrets. The existing browser/CLI and Java gateway remain optional. V3 production configuration is staged on the V3 branch; live validation and release are tracked separately.

The first real V3 integration run on PR #4 detected all three seeded defect types, returned five findings (including one repeated root cause and one contract-dependent finding), and completed its live job in 44 seconds with 10,367 reported tokens. This is one synthetic PR, not a general accuracy claim. Subsequent changes target the duplicate and contract issues.

## HISTORICAL V2 NOTES

## DEVPILOT V2 (EXPERIMENTAL BRANCH)

V2 adds a configurable LangGraph workflow: Gemini orchestrator and security reviewer, two Groq specialists (bug and performance), an OpenRouter independent verification reviewer, and a separate Gemini code-fix agent when a fix is requested. Deterministic verification and explicit human approval remain mandatory. The original single-agent mode remains the default.

- Three API integrations: Gemini, Groq and OpenRouter (free-model routing only). Fallback is restricted to explicitly configured providers. Process-local HTTP request caps include retries. They are not account-wide billing limits; use free-tier accounts and disable paid billing yourself. OpenRouter may choose different free models between requests.
- Optional PostgreSQL history saves source, findings, conversations and browser-reported approval decisions. Saved history is scoped to a private browser workspace token; keep this deployment behind authenticated access. History is disabled by default. Old unsaved conversations cannot be recovered.
- Optional local sentence-transformer embeddings combine with BM25 using reciprocal rank fusion; Redis caches embedding vectors. No fourth hosted API is needed. Without a configured local model the system uses BM25.
- Agent timing and token counters, internal Prometheus endpoint, example Docker monitoring stack and Kubernetes deployment manifests.
- Expanded synthetic benchmark: 1,000 generated source samples (700 defective, 300 clean) across Python, Java, JavaScript, TypeScript, Go and SQL. Parallel runner supports checkpoints and reports failures separately. The samples are parameterized variations of labeled templates, not independent real-world PRs.
- Python patch syntax validation and an optional network-disabled local Docker test runner. These checks do not guarantee that a patch is correct or safe.

**Verification status:** New code and test cases are committed on the V2 branch. Live three-provider testing, full benchmark results, PostgreSQL integration checks, real embeddings, Kubernetes deployment and Grafana operation must still be verified. The original 14-case Gemini benchmark remains the only recorded live benchmark. Do not report 1,000 live evaluations as completed until the expanded runner produces an actual report.

See [V2 setup and evaluation](docs/v2.md) for configuration and reproduction steps.


DevPilot reviews changed code, explains suspected bugs, and prepares a diff you can approve. Use the browser for a single source file, the CLI for a local working copy, or GitHub Actions for pull requests and pushes.

| Where you work | How to review | What approval does |
|---|---|---|
| Browser | Paste code or open a UTF-8 source file. Review the findings and ask follow-up questions. | Applies the displayed change in the editor, then lets you download the corrected file. |
| Terminal | Run `devpilot review` for a Git diff or `devpilot check FILE --apply` for one file. | Typing `yes` at the file prompt replaces the reviewed source file after a fresh content check. |
| GitHub Actions | A configured workflow reviews changed lines and posts findings. When an edit is available, the review links to its patch. | A repository writer approves the identified proposal and DevPilot opens a fix pull request for the reviewed branch. |
| Self-hosted Java gateway | A signed GitHub pull request webhook queues a review in the database. | This integration posts review comments. Use the Actions workflow for approved fix PRs. |

Gemini, Claude, GPT and OpenAI-compatible services can power reviews. The offline demo recognizes a small set of patterns and lets you try the approval flow without an API key.

---

## PROJECT HIGHLIGHTS

- Developed a single AI-powered code review agent using Gemini, autonomous tool calling and BM25-based retrieval to identify security vulnerabilities, logical errors and performance bottlenecks.
- Automated GitHub pull request reviews and code fix generation using REST APIs, asynchronous job processing, concurrency control and human-approved fix workflows.
- Achieved 90.9% defect detection recall and 83.3% F1 on the original 14-case Gemini benchmark; recorded 89 Python and 8 Java passing tests.

**Original runtime architecture:** one LLM review agent with deterministic verification. V2 also supports the opt-in multi-agent graph described above.

### EXPANDED SYNTHETIC BENCHMARK

V2 includes 1,000 generated code samples across Python, Java, JavaScript, TypeScript, Go and SQL, with 700 seeded-defect cases and 300 clean cases. The runner supports bounded parallel execution and checkpointing and reports precision, recall, F1, category accuracy, false-positive rate, latency and token usage.

**V2 status:** a reproducible synthetic dataset generator and parallel checkpointed runner are implemented on this branch; the 1,000-case live Gemini/multi-agent evaluation has not been run. The recorded 14-case benchmark remains the existing baseline.

## ARCHITECTURE

The Python agent turns source changes into a diff, reads relevant files, searches for context, and returns line-level findings. Its verifier checks the location, confidence and duplication of those findings. The browser, CLI and GitHub workflow share this review logic. The optional Java gateway handles signed webhooks, queueing and retries.

Read the [architecture and approval flow](docs/architecture.md) for the boundaries between reviewing code, proposing an edit and publishing a fix.

### DESIGN DECISIONS

- **Async webhook handling.** A review takes 30–90 seconds with a real LLM, but GitHub times out
  webhooks after 10 seconds. The endpoint therefore only verifies and enqueues the job, then
  returns `202 Accepted`. A worker does the review.
- **The database is the queue.** Queued jobs survive restarts. Several gateway instances can poll safely
  because a JPA `@Version` optimistic lock decides which instance claims a job. Failed jobs retry
  with exponential backoff up to `max-attempts`, then are marked `FAILED` with the error.
- **Idempotent and supersedes stale work.** Duplicate deliveries (same `X-GitHub-Delivery`) are
  ignored. A new push to a PR marks older queued reviews of that PR `SUPERSEDED`, so no model
  calls are spent on outdated commits.
- **Bounded agent.** The loop is capped at `max_steps`. On the last step the model can submit its review. If it exhausts the budget without a valid submission, DevPilot reports an incomplete review.
- **Verifier guardrail.** The verifier applies hard rules after the model, and each dropped
  comment is recorded with its reason:
  - the file must be in the diff
  - the line must be added or modified (near misses within 2 lines are snapped onto the changed line)
  - confidence must meet the threshold
  - nits are filtered, along with duplicates and vague comments
  - at most 12 comments per review, ordered by severity
- **Human stays in charge.** Reviews are posted with `event: COMMENT`. DevPilot never approves
  or blocks a PR.
- **Provider-agnostic.** One internal message format, with adapters for Anthropic and for the
  OpenAI format. Gemini uses Google's OpenAI-compatible endpoint, and Gemini 3 *thought signatures*
  are carried through tool-call turns so multi-step reviews keep working. `OPENAI_BASE_URL` also
  works with Ollama or vLLM for self-hosted models.

---

## QUICK START

Requirements: Python 3.10+ and git. For a model-backed review, supply an API key: a Gemini key from
[Google AI Studio](https://aistudio.google.com/apikey) (it starts with `AIza`), an Anthropic key or
an OpenAI key.

**One step:**

```bash
git clone https://github.com/yaswanth0702/devpilot-ai-code-reviewer.git
cd devpilot-ai-code-reviewer
bash scripts/setup_and_run.sh gemini     # or anthropic / openai
```

This creates `agent/.venv`, installs DevPilot, runs the tests, asks for your API key (hidden,
never saved) and runs the benchmark.

**Every new Terminal window** needs the environment activated and the key set:

```bash
cd devpilot-ai-code-reviewer && source agent/.venv/bin/activate
export GEMINI_API_KEY=AIza...            # or ANTHROPIC_API_KEY / OPENAI_API_KEY
```

Tip: `export DEVPILOT_PROVIDER=gemini` makes Gemini the default, so you can leave out `--provider`
(the pre-push hook relies on this too). With `--provider gemini`, DevPilot uses `gemini-3.1-flash-lite` with minimal reasoning by
default. That's fast, and it's the setup the published benchmark used. Override it with
`DEVPILOT_MODEL` and `DEVPILOT_REASONING_EFFORT`.

### REVIEW YOUR CHANGES IN A GIT REPO

```bash

cd ~/code/my-project
devpilot review --provider gemini                    # uncommitted changes
devpilot review --provider gemini --staged           # staged changes only
devpilot review --provider gemini --base main        # your branch vs main
devpilot review --provider gemini --base HEAD~3      # the last 3 commits
devpilot review --provider gemini --format json      # machine-readable
devpilot review --provider gemini --fail-on critical # exit 1 on critical issues (for hooks/CI)
```

No API key yet? Add `--provider mock` to run the full pipeline with an offline, rule-based stand-in
(see [Results](#results)).

**Pre-push hook.** This blocks a push when DevPilot finds a critical issue:

```bash
scripts/install-pre-push-hook.sh ~/code/my-project
```

Example output: see [docs/local-mode-output.txt](docs/local-mode-output.txt).

---

## PASTE CODE OR CHECK A SINGLE FILE

To try the browser workspace locally, install the Python service and start the offline provider:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ./agent
devpilot web --provider mock
```

Open the page printed in the terminal. Paste the snippet below or upload it as `Role.java`, then review it. Ask the chatbot why the comparison can fail. Preview the fix, approve it in the editor and download the result. Editing the source requires a fresh review.

```java
class Role {
    boolean isAdmin(String role) {
        return role == "admin";
    }
}
```

The offline demo can propose `"admin".equals(role)` for this example. For general review and open-ended discussion, select a configured model with `devpilot web --provider gemini`. Code sent for review or chat goes to that provider. See the [deployment guide](docs/deployment.md) to host the browser workspace.

**In the terminal:**
```bash
devpilot check src/app.py --provider gemini                 # review one file
devpilot check src/app.py --provider gemini --apply         # show diff, ask, then update this file
devpilot check src/app.py --provider gemini --fix           # show suggested changes as a diff
devpilot check src/app.py --provider gemini --fix --write   # + save to src/app.fixed.py
pbpaste | devpilot check --name app.py --provider gemini --fix   # review whatever you copied (macOS)
```

The fix step only applies the issues the review found and keeps everything else as it was. Read
the diff before using it, because AI-written fixes can be wrong.

**Real example:** pasting a small Java `Counter` class with three bugs (`==` on strings, an
unclosed `BufferedReader`, a non-atomic `count++`). DevPilot flagged all three and suggested this
fix:

```diff
+import java.util.concurrent.atomic.AtomicInteger;
-    private int count = 0;
+    private AtomicInteger count = new AtomicInteger(0);
-        count++;
+        count.incrementAndGet();
-        return role == "ADMIN";
+        return "ADMIN".equals(role);
-        BufferedReader reader = new BufferedReader(new FileReader(path));
-        return reader.readLine();
+        try (BufferedReader reader = new BufferedReader(new FileReader(path))) {
+            return reader.readLine();
+        }
```

The full review is in [docs/paste-review-example.md](docs/paste-review-example.md).

**Troubleshooting:**
- *"API key was rejected"* means the key isn't set or isn't valid. Run
  `export GEMINI_API_KEY=...` in the same Terminal window, then restart `devpilot web`.
- If port 8000 is busy because an old server is still running, stop it with
  `lsof -ti:8000 | xargs kill` or start on another port with `devpilot web --port 8001`.

---

## USE DEVPILOT WITH GITHUB

Follow the [GitHub setup and approval guide](docs/github-approvals.md) to install the workflow. Add a Gemini Actions secret for model-backed reviews. Repositories without the secret start with the offline pattern checker. Eligible pull requests receive inline findings, and direct pushes receive a commit review. The workflow can also propose a patch for findings it can fix.

To apply a proposal, inspect its `preview.diff`, then use **Actions → DevPilot review → Run workflow** on the default branch. Select the approval operation and enter the review run ID and proposal digest from the review. DevPilot checks the approving user's permissions, the reviewed commit and the patch, then opens a fix PR. Merging that PR remains a separate decision.

For new repositories, configure the onboarding webhook once for the owner or organization you want covered. It can propose the workflow in a setup PR after the default branch exists. Empty repositories have no code to review. Installation instructions and event coverage are in the [architecture guide](docs/architecture.md).

[Example of an earlier inline review](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/pull/1)

---

## SELF-HOSTED SERVER (SPRING BOOT GATEWAY)

Use this if you want to run the review service yourself instead of in GitHub Actions.

### 1. RUN THE SERVICES

```bash
cp .env.example .env        # fill in ANTHROPIC_API_KEY, GITHUB_TOKEN, GITHUB_WEBHOOK_SECRET
docker compose up --build   # postgres + agent (:8000) + gateway (:8080)
```

`GITHUB_TOKEN` is a fine-grained personal access token with **Pull requests: Read and write** and
**Contents: Read** on the repos you want reviewed.

### 2. EXPOSE THE GATEWAY AND ADD A WEBHOOK

For local testing, expose the gateway with a tunnel, e.g. `ngrok http 8080`. Then in your repo, go
to **Settings → Webhooks → Add webhook** and set:

- **Payload URL:** `https://<your-tunnel>/webhooks/github`
- **Content type:** `application/json`
- **Secret:** the same value as `GITHUB_WEBHOOK_SECRET`
- **Events:** *Let me select individual events* → **Pull requests**

Open a PR, and within a minute or two DevPilot posts its review.
`GET http://localhost:8080/api/reviews` shows job status, attempts, timings and errors.

### TRY GITHUB MODE WITHOUT GITHUB

`scripts/e2e_demo.sh` starts a fake GitHub API, the agent and the gateway, sends a **signed**
webhook, and prints the review that gets posted:

```bash
scripts/e2e_demo.sh            # offline (mock provider)
scripts/e2e_demo.sh anthropic  # real LLM, needs ANTHROPIC_API_KEY
```

Recorded output: [docs/e2e-demo-output.txt](docs/e2e-demo-output.txt).

---

## RESULTS

### DEVELOPMENT CONTRIBUTIONS AND VERIFICATION

| Development agent | Responsibility | Delivered and checked |
|---|---|---|
| 1. Architecture | Review and approval design, new repository setup | Documented the approval boundaries and implemented a signed GitHub webhook that offers a setup PR. Tests cover an empty repository, first push, duplicate deliveries and installation-token scope. |
| 2. Browser development | File upload, review chat and patch approval | Built the browser workspace, added contextual follow-up questions and a working offline example. Verified decline, approval and download in Chromium, including UTF-8 files with a byte order mark and Windows line endings. |
| 3. GitHub development | PR and push reviews, initial scans and approved fix PRs | Added patch artifacts, permission checks, revision checks and a separate fix PR. Tests exercise these operations with simulated GitHub responses. |
| 4. Deployment | Browser service and gateway configuration | Prepared the Railway service, runtime port and health check. Verified the browser flow locally with the offline provider. [Deployment guide](docs/deployment.md) |
| 5. Testing and debugging | Regression testing and end-to-end checks | Fixed exhausted review attempts reporting success. Checked failure handling, the Java gateway and the browser upload-to-download path using the offline provider. |

Local verification passed **89 Python tests and 8 Java tests**, plus a signed webhook test using the running gateway, Python service and a simulated GitHub API. Browser tests exercised upload, chat, decline, approval and download. Run the suites from the repository root:

```bash
(cd agent && python -m pytest -q)
(cd gateway && mvn test)
```

CI runs the agent tests on Python 3.10 and 3.12, plus the gateway tests and the offline benchmark, on
every push.

### END-TO-END RUN

A signed webhook flows through gateway → queue → worker → agent → verifier → GitHub review API.
The job completed on the first attempt (`status: DONE`), and one inline comment was posted on the
right line of the PR. See [docs/e2e-demo-output.txt](docs/e2e-demo-output.txt).

### SEEDED-BUG BENCHMARK

[`agent/evals/cases.py`](agent/evals/cases.py) contains 14 realistic PRs:

- 11 with a planted defect: SQL injection, `==` on strings, resource leak, race condition,
  `Optional.get()`, swallowed exception, off-by-one, hard-coded secret, mutable default argument,
  bare `except`, and an N+1 query
- 3 clean PRs that measure false positives

A comment counts as correct if it lands within ±2 lines of the planted bug.

```bash
cd agent
python -m evals.run_eval --provider mock        # offline baseline
python -m evals.run_eval --provider anthropic   # LLM agent (or openai / gemini)
```

Each run writes a Markdown and JSON report to `agent/evals/results/`.

| Reviewer | Precision | Recall | F1 | Bug-type accuracy | Clean PRs with false positives | Avg tool calls | Report |
|---|---|---|---|---|---|---|---|
| Rule-based baseline (`mock`, regex) | 1.000 | 0.273 | 0.429 | 1.000 | 0 / 3 | 3.0 | [mock.md](agent/evals/results/mock.md) |
| **LLM agent** (`gemini-3.1-flash-lite`, reasoning `minimal`) | **0.769** | **0.909** | **0.833** | 0.800 | 3 / 3 | 3.0 | [gemini.md](agent/evals/results/gemini.md) |

Gemini run: one pass over the 14 cases on 2026-11-22. The LLM agent found **10 of 11 planted
bugs** (recall 0.909), compared with 3 of 11 for the regex baseline. It caught the bugs that need
an understanding of the code: the race condition, the off-by-one error, the N+1 query and
`Optional.get()`. It missed the resource leak, where the reader isn't closed if an exception is
thrown. The weak spot is **false positives: it flagged one issue on each of the 3 clean PRs**, so
lowering noise on correct code is the next thing to improve, for example by tuning the verifier's
confidence threshold or adding a self-check step. Latency varied a lot (1–175 s per review)
because the API returned 503s and timeouts during the run, which DevPilot retried automatically.

When it found a bug, it named the right bug type (security, concurrency and so on) 80% of the time.
It used about 3 tool calls per review on average; on harder cases like `Optional.get()` and the
N+1 query it investigated further (7–8 tool calls). The whole run used about 46k tokens.

**Per case (Gemini):**

| Case | Found? | Tool calls |
|---|---|---|
| SQL injection (Java) | ✅ | 2 |
| `==` on strings (Java) | ✅ | 2 |
| Resource leak (Java) | ❌ missed | 1 |
| Race condition (Java) | ✅ | 2 |
| `Optional.get()` without check (Java) | ✅ | 7 |
| Swallowed exception (Java) | ✅ | 5 |
| Off-by-one (Java) | ✅ | 2 |
| Hard-coded secret (Python) | ✅ | 2 |
| Mutable default argument (Python) | ✅ | 1 |
| Bare `except` (Python) | ✅ | 2 |
| N+1 query (Python) | ✅ | 8 |
| Clean PR: Java refactor | ⚠️ 1 false positive | 2 |
| Clean PR: parameterized SQL (Python) | ⚠️ 1 false positive | 3 |
| Clean PR: try-with-resources (Java) | ⚠️ 1 false positive | 3 |

The summary report is [`agent/evals/results/gemini.md`](agent/evals/results/gemini.md); every
comment the agent made, with its line, severity and suggested fix, is in
[`gemini.json`](agent/evals/results/gemini.json).

These numbers come from a single run on a small benchmark, so treat them as indicative. To
reproduce them:

```bash
DEVPILOT_MODEL=gemini-3.1-flash-lite DEVPILOT_REASONING_EFFORT=minimal \
  python -m evals.run_eval --provider gemini
```

---

## CONFIGURATION

| Variable | Service | Default | Purpose |
|---|---|---|---|
| `DEVPILOT_PROVIDER` | agent | `anthropic` | `anthropic`, `openai`, `gemini` or `mock` |
| `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | agent | none | provider API key |
| `DEVPILOT_MODEL` | agent | `gemini-3.1-flash-lite` / `claude-sonnet-5-5` / `gpt-4.1` | model override |
| `DEVPILOT_REASONING_EFFORT` | agent | `minimal` for Gemini | `minimal`, `low`, `medium` or `high` (OpenAI-format providers) |
| `DEVPILOT_TIMEOUT` | agent | `120` | seconds to wait per model call; requests are retried on timeouts, 429 and 5xx |
| `DEVPILOT_MAX_STEPS` | agent | `8` | tool-use step budget |
| `DEVPILOT_MIN_CONFIDENCE` | agent | `0.5` | verifier confidence threshold |
| `DEVPILOT_REVIEW_FILES` | Action | `code` | `code` reviews source/config files only; `all` reviews every file |
| `DEVPILOT_FAIL_ON_CRITICAL` | Action | `false` | fail the check on a critical issue |
| `OPENAI_BASE_URL` | agent | OpenAI | point at Ollama/vLLM for self-hosted models |
| `GITHUB_TOKEN` | both | none | read PRs, post reviews |
| `GITHUB_WEBHOOK_SECRET` | gateway | none | HMAC secret for webhook verification |
| `DATABASE_URL` | gateway | in-memory H2 | Postgres JDBC URL in production |
| `AGENT_URL` | gateway | `http://localhost:8000` | agent service address |

## PROJECT STRUCTURE

```
agent/                      Python agent service + CLI
  devpilot_agent/
    agent.py                bounded tool-use loop
    tools.py                read_file, search_code, submit_review schemas + executor
    verifier.py             guardrail rules
    diff_parser.py          unified diff -> changed-line map, code-file filter
    repo.py                 InMemory / LocalGit / GitHub PR / GitHub commit repos, BM25 code index
    llm.py                  Anthropic + OpenAI-format adapters (OpenAI, Gemini, Ollama), retries, test double
    mock_provider.py        offline rule-based stand-in
    app.py                  FastAPI: /review, /check, paste page at /, /health, /metrics
    cli.py                  `devpilot review`, `check` (single file / paste), `web`
    snippet.py              review pasted code and produce a fixed version + diff
    static/                 browser workspace, file selection, diff approval, review chat
    github_action.py        GitHub Action mode: PR reviews and direct-push commit comments
  evals/                    seeded-bug benchmark + runner + results
  tests/
gateway/                    Java 21 / Spring Boot 3.5 gateway
  webhook/                  HMAC verification, webhook controller
  review/                   job entity, repository, worker, read API
  client/                   agent + GitHub REST clients
action.yml                  GitHub Action definition
examples/                   workflow to copy into your repos
scripts/                    one-step setup, e2e demo, fake GitHub API, pre-push hook installer
docs/                       recorded outputs and the paste-review example
.github/workflows/
  ci.yml                    tests (Python 3.10 + 3.12, Java) + offline eval on every push
  devpilot-review.yml       DevPilot reviewing this repo's own PRs and pushes
docker-compose.yml
```

## ROADMAP

- [x] GitHub Action: PR reviews, direct-push commit comments, code-only filtering
- [x] Paste code or check a single file, with a suggested fix shown as a diff
- [x] Gemini support (OpenAI-compatible endpoint, thought signatures), rate-limit-aware retries
- [x] Add 1,000-case synthetic dataset generator and parallel execution with checkpointing
- [ ] Run and validate the full live benchmark
- [ ] Cut false positives on clean PRs (currently 3/3 for Gemini Flash-Lite)
- [ ] One-click "Commit suggestion" buttons on PR comments (GitHub suggestion blocks)
- [ ] Run the benchmark against Claude, GPT and larger Gemini models and compare cost and latency per review
- [x] Optional local embedding-based code search alongside BM25 (hybrid retrieval); validate quality before production
- [ ] Re-review only new commits on `synchronize`, and resolve comments that were fixed
- [x] GitHub App installation tokens for new repository onboarding
- [ ] Installation tokens for the optional Java PR review gateway
- [x] Add Python syntax guard and optional isolated local test runner
- [ ] Integrate a hardened multi-language execution sandbox
- [ ] Deploy to AWS (ECS Fargate + RDS) with Terraform

## LICENSE

MIT

## DEVPILOT V3 REVIEW RELIABILITY (DEVELOPMENT)

V3 adds bounded per-agent retry budgets, provider/model diagnostics, compact line-local verifier evidence and a 1,200-token verification output limit. The three-provider router attempts each configured provider once per model step and falls back on errors. Default verifier budget is 40 seconds, with a 20-second OpenRouter HTTP timeout and 15-second Gemini/Groq HTTP timeouts. V3 wraps multi-agent HTTP attempts in an asynchronous elapsed-time timeout and shares a role-level time budget across provider fallbacks. Repository retrieval, scheduling and cancellation cleanup can still affect end-to-end latency.

A rejected or unverifiable candidate is explicitly listed in REVIEW DIAGNOSTICS rather than disappearing. Only verified findings feed code fixes or GitHub comments. Saved conversations retain filtered findings, verification state and per-specialist reports. Older saved records cannot recover previously omitted data. Live latency and accuracy improvements require local evaluation; no new accuracy result is claimed.

See [V3 local testing](docs/v3.md).

## LOCAL RUN AND DEBUG

VS Code includes a compound launch named **Run Entire DevPilot (Offline)** for launching FastAPI and Spring Boot together without Docker. It uses the mock provider, temporary H2 database and no persisted browser history. See [local debugging setup](docs/local-debug.md) for prerequisites, commands and limitations.

The V3 VS Code launcher also provides **Run Entire DevPilot (Live)** to reuse the private `.env` for the Gemini/Groq/OpenRouter multi-agent workflow. Both modes use port 8000 for FastAPI and port 8081 for the local H2-backed gateway. Persistent history and hybrid retrieval remain disabled for native debugging. The gateway uses a local-only test webhook value and a loopback GitHub endpoint, not production credentials.
