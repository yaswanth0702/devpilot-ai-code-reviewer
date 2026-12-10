# EVALUATION

The generator in agent/evals/expanded_cases.py produces 1,000 labeled synthetic examples from 22 defect templates. It includes 250 Python, 250 Java, 150 JavaScript, 150 TypeScript, 100 Go and 100 SQL cases; 700 contain a labeled defect and 300 are labeled clean.

The offline benchmark executes the rule-based mock adapter and validates the evaluation harness. It does not measure live model accuracy.

The recorded live stratified run [48484392503](https://github.com/yaswanth0702/devpilot-ai-code-reviewer/actions/runs/48484392503) attempted 12 cases: 8 completed, 4 errored. On completed cases only, location-based precision was 83.3%, recall 100%, and F1 90.9%. Location tolerance is ±2 lines; category correctness is separately measured. Errors are not clean results and must be reported alongside metrics. The corpus is synthetic and small, not a real-world production benchmark.

Run V3 live benchmark manually through GitHub Actions. It writes the expected labels, actual full structured review, specialist reports, filtered findings, suggested fixes, verification state, latency and token counters into a downloadable JSON artifact. Failures have classified diagnostics; no raw provider error bodies are stored. An unavailable verifier counts as an error. The existing expanded benchmark runner supports checkpoints, but account-wide quota tracking and cross-run resumption are not implemented.

For stronger evidence, add independently collected multi-file defects and clean cases, audit labels, and increase live sample size in quota-aware batches.
