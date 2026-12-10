# LIVE PR BENCHMARK

Eight labeled synthetic Python files in three real GitHub pull requests. Four clean files, four defective files with one expected defect each. No defect labels are included in the PR files or PR description. The reviewer can read only changed files; ground truth is kept on the base branch in dataset.json. Each PR runs the actual multi-agent provider workflow, not the mock adapter. No fixtures should be merged. Metrics are based on verified findings, not approvals. Location matching allows +/- 2 lines and one match per expected defect. Category accuracy is separate; a human should still inspect semantic correctness. Undefined metrics are null, incomplete reviews are not scored as clean. The metrics artifact and job summary are generated automatically even if review fails, independently of the human approval gate. The current eight-file dataset is small and synthetic, not production accuracy. Approval and patch correctness are evaluated separately.

## Verified live results (2026-12-10)

| PR / run | Files | TP | FP | FN | Correct files | Input tokens | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| [#8](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48496975672) | 2 | 0 | 0 | 0 | 2 | 9622 | 4310 |
| [#9](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48497000032) | 3 | 2 | 1 | 0 | 2 | 5629 | 1414 |
| [#10](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48497022736) | 3 | 2 | 0 | 0 | 3 | 10481 | 2909 |
| Total | 8 | 4 | 1 | 0 | 7 | 25732 | 8633 |

Micro-averaged precision 80%, recall 100%, F1 88.89%; location-based file accuracy 87.5%; matched-category accuracy 100% (4/4); clean-file false-positive rate 25% (1/4); live review completion 100% (3/3 PRs); total review tokens 34,365. These are small-sample synthetic-fixture results using actual AI providers, not production accuracy or patch correctness.

Native approval: #8 correctly skipped approval; #9 approval job ended in failure without downloadable job logs or a fix PR, so the exact reason is unverified; #10 approval succeeded and automatically created [fix PR #11](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/pull/11) targeting batch-03, not main. The patch replaces a mutable default with per-call initialization and uses a parameterized SQL query with %s placeholders (driver compatibility must be checked). Patch behavior has not been independently executed or validated. No test fixture or fix should be merged into main.
