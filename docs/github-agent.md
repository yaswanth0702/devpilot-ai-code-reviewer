# GITHUB-FIRST DEVPILOT V3

DevPilot is a reusable event-driven Python/LangGraph code-review agent. GitHub hosts the runner and starts it on pull requests, pushes to the default main branch and manual requests. The runner stops when the review finishes. Java, FastAPI, Docker, Redis, PostgreSQL and cloud hosting are optional application components, not prerequisites for GitHub mode.

## REVIEW PIPELINE

1. Gemini plans the review.
2. Gemini security and Groq bug/performance specialists run in parallel.
3. Deterministic checks anchor findings to changed lines, reject low-confidence/noisy findings, and consolidate known equivalent root causes at the same line.
4. OpenRouter (free-model routing) verifies supported findings. Fallback is only among configured providers. A failed verifier is not a clean review.
5. Post inline comments and a summary including timings, tokens and provider attempts. Optionally generate a separate Gemini fix artifact.
6. A human repository writer must inspect the exact patch and approve its digest to create a separate fix PR. The agent never merges.

## INSTALL

Create the three repository Actions secrets: GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY. Use free-tier accounts without paid billing. Process-local request limits are not account-wide or billing guarantees.

For another repository, use the following workflow, replacing REVIEWED_COMMIT with a verified immutable DevPilot commit:

```yaml
name: DevPilot review
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]
permissions: {}
jobs:
  review:
    if: github.event.pull_request.head.repo.full_name == github.repository && !github.event.pull_request.draft
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: yaswanth0702/devpilot-ai-code-reviewer@REVIEWED_COMMIT
        with:
          provider: gemini
          review-mode: multi
          gemini-api-key: ${{ secrets.GEMINI_API_KEY }}
          groq-api-key: ${{ secrets.GROQ_API_KEY }}
          openrouter-api-key: ${{ secrets.OPENROUTER_API_KEY }}
          propose-fixes: 'false'
```

The example is review-only. For proposals and human-approved fix PRs use the repository's production workflow including its approval operation, pin the action to a trusted release, and enable GitHub Actions PR creation in repository settings if needed. Only use secrets with trusted repository writers/workflows; fork PRs are intentionally skipped. Code under review is read through GitHub's API, not executed. Source is sent to configured model providers; do not install on code that cannot be shared with them.

## VALIDATION

The V3 standalone workflow runs Python-only regression tests and a bounded synthetic live smoke test. The integration-test branch has an intentionally defective fixture and must never be merged. Its dedicated workflow verifies real GitHub comments and can generate a proposal artifact, but does not apply or merge changes. The broader offline synthetic benchmark is not a live accuracy benchmark.

The production configuration is staged on devpilot-v3 until reviewed and merged. The original application and existing main-branch deployment are preserved.

## PATCH SAFETY AND BENCHMARK

Multi-agent proposals exclude performance and maintainability-only findings and reject edits outside the immediate area of eligible findings. This is not a semantic proof. Always inspect the exact patch and run the application's own tests before approving. A real proposal was generated in PR #4's first improved run; its digest and Python syntax were valid, but its duplicate-search rewrite changed output multiplicity, so it was not approved. The new policy avoids automatic performance rewrites.

The 12-case live benchmark uses one labeled defective and one labeled clean example from each of six languages. It runs sequentially with process-local request caps, records failed or incomplete reviews separately, and publishes the report artifact. The result is a small synthetic test, not a claim about 1,000 real LLM evaluations.
