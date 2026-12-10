# HUMAN-APPROVED FIXES

## Native GitHub approval interface (one-time setup)

1. Repository Settings → Environments → New environment. Name it `devpilot-fix-approval`.
2. Enable Required reviewers and select a trusted repository writer. Disable administrator bypass. If you are the only reviewer, leave Prevent self-review unchecked; for separation of duties, enable it and appoint another reviewer.
3. Save the protection rules. Allow PR workflow refs to use this environment. Do not restrict it to main only, because PR workflows use merge refs.
4. Settings → Secrets and variables → Actions → Variables → New repository variable: `DEVPILOT_NATIVE_APPROVAL` = `true`.
5. Open a new same-repository PR. If a fix is generated, the workflow pauses at Human approval. Download the proposal artifact, inspect `preview.diff`, then click Review deployments, select the environment, and approve or reject. A rejection produces no fix PR. A clean review has no gate.

The gated job checks GitHub's review history for exactly one explicit human approval for the named environment and validates repository write permission before applying the same-run digest. Missing history, wrong environment, bots and reruns fail closed. The job does not trust environment existence alone. No reviewed source is executed, and no merge is performed. The manual run-ID/digest procedure below remains available as an explicitly initiated alternative. Native UI and live approval were verified on [PR #10](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/pull/10), generating [fix PR #11](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/pull/11).

## Manual approval fallback

A verified bug, security, error-handling or concurrency finding may produce a scoped fix. Performance and maintainability-only refactors remain comments. Python patches pass syntax checks and multi-agent edits must remain near eligible findings. None of these checks establishes semantic correctness.

1. Open the review run and download the `devpilot-proposal` artifact.
2. Inspect `preview.diff` and test the intended change in a safe environment.
3. On the default branch, open Actions → DevPilot review → Run workflow and select approve.
4. Enter the exact review run ID and proposal SHA-256 from the review.
5. The workflow verifies the actor, originating workflow, digest, exact reviewed branch and source blobs. It creates a separate fix PR, never merges it.

A stale, changed or unauthorized proposal is rejected. GitHub must permit Actions to create pull requests. The original PR branch remains unchanged. The integration-only approval workflow is restricted to PR #4's synthetic fixture; never merge that fixture into main.

Actual fix artifact generation has been demonstrated. Approval/branch/PR creation logic passed simulated API tests. Real human-approved PR creation was demonstrated on PR #10 with fix PR #11. Patch correctness and merge are separate.
