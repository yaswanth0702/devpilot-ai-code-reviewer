# EVALUATION

The generator in agent/evals/expanded_cases.py produces 1,000 labeled synthetic examples from 22 defect templates. It includes 250 Python, 250 Java, 150 JavaScript, 150 TypeScript, 100 Go and 100 SQL cases; 700 contain a labeled defect and 300 are labeled clean.

The offline benchmark executes the rule-based mock adapter and validates the evaluation harness. It does not measure live model accuracy.

The recorded live stratified run [48484392503](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48484392503) attempted 12 cases: 8 completed, 4 errored. On completed cases only, location-based precision was 83.3%, recall 100%, and F1 90.9%. Location tolerance is ±2 lines; category correctness is separately measured. Errors are not clean results and must be reported alongside metrics. The corpus is synthetic and small, not a real-world production benchmark.

Run V3 live benchmark manually through GitHub Actions. It writes the expected labels, actual full structured review, specialist reports, filtered findings, suggested fixes, verification state, latency and token counters into a downloadable JSON artifact. Failures have classified diagnostics; no raw provider error bodies are stored. An unavailable verifier counts as an error. The existing expanded benchmark runner supports checkpoints, but account-wide quota tracking and cross-run resumption are not implemented.

For stronger evidence, add independently collected multi-file defects and clean cases, audit labels, and increase live sample size in quota-aware batches.

## SCALE VALIDATION

The optional 10,000-case corpus retains the same six languages and 22 defect templates; it expands parameterized samples rather than adding independent defect families. CI runs it using the deterministic mock adapter. The scripted load harness runs the actual LangGraph graph with provider substitutes and 20 simultaneous review starts per wave, 100 reviews total. The scripted outcomes intentionally test duplicate filtering, invalid file paths, empty reviews, disputed findings, verifier failures and cross-review isolation. They do not measure LLM accuracy or provider throughput. Live evaluations remain quota-limited and separate.

Recorded CI [48486909807](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48486909807): 83 tests passed on Python 3.10 and 3.12; all 10,000 mock cases completed on both; 100 scripted graph reviews completed with 20 concurrent workers. The simulation's p95 was 0.569 seconds and wall time 1.108 seconds on that runner; these do not represent live LLM throughput.

## PERSISTED DATASET

The [datasets directory](../datasets/) contains six JSONL files totaling 10,000 records. The original generator remains authoritative; the exporter and CI check ensure the committed snapshot exactly matches it. No additional live AI evaluation was performed to export these records.

Latest main-branch CI [48491910584](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48491910584) verified the persisted 10,000 records on both Python versions, passed 83 regression tests and completed all 10,000 mock cases per version without harness errors. The 100-review simulation with 20 workers completed with zero assertion failures, 1.270 s wall time and 0.675 s p95 latency. No new live LLM accuracy or human approval results are implied.

## CASE-LEVEL ACCURACY

Recomputed from the recorded live benchmark [48484392503](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48484392503): five completed defective samples had a matching finding, two completed clean samples had no findings, one clean sample had a false positive, and four attempts errored. Exact case-level location accuracy (all labeled locations matched within ±2 lines, no unmatched findings) is 7/8 = 87.5% among completed cases. Correct review rate including errors is 7/12 = 58.3%; completion rate is 8/12 = 66.7%. Matched-finding category accuracy is 80%. These are separate metrics from defect-location precision, recall and F1. The expanded benchmark now reports case_accuracy, correct_review_rate and completion_rate automatically, including per-language summaries. No new live requests were made to derive these historical results.

## APPROVAL LIFECYCLE SIMULATION

Run `python -m evals.approval_lifecycle --out /tmp/approval/report.json` from `agent/`. CI shards the 10,000 cases by language. It uses the real review graph, scoped fix preparation and approval service with scripted provider responses, template repairs and a mock REST transport. No human actually approves any fixture, no model inference is measured, and no actual GitHub fix PR is created. Clean cases bypass approval. Rejection is modeled as no dispatch. Invalid actor, stale head and tampered preview must cause zero simulated writes; approved cases verify idempotent retry. Full CI execution is required before claiming results.

Verified [CI run #62](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48493103871): 10,000/10,000 approval-lifecycle simulations passed, zero errors, 4,000 simulated fix PRs, zero real fix PRs. All six language shards and aggregate assertions passed. Real human-approved PR creation remains separate and is not demonstrated by this result.
