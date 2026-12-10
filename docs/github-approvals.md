# HUMAN-APPROVED FIXES

A verified bug, security, error-handling or concurrency finding may produce a scoped fix. Performance and maintainability-only refactors remain comments. Python patches pass syntax checks and multi-agent edits must remain near eligible findings. None of these checks establishes semantic correctness.

1. Open the review run and download the `devpilot-proposal` artifact.
2. Inspect `preview.diff` and test the intended change in a safe environment.
3. On the default branch, open Actions → DevPilot review → Run workflow and select approve.
4. Enter the exact review run ID and proposal SHA-256 from the review.
5. The workflow verifies the actor, originating workflow, digest, exact reviewed branch and source blobs. It creates a separate fix PR, never merges it.

A stale, changed or unauthorized proposal is rejected. GitHub must permit Actions to create pull requests. The original PR branch remains unchanged. The integration-only approval workflow is restricted to PR #4's synthetic fixture; never merge that fixture into main.

Actual fix artifact generation has been demonstrated. Approval/branch/PR creation logic passed simulated API tests. Real human-approved PR creation has not yet been demonstrated.
