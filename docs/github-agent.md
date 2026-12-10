# GITHUB AGENT SETUP

Use [the example](../examples/devpilot-review.yml) and configure the three Actions secrets. GitHub supplies GITHUB_TOKEN; do not paste keys into source. Pin the composite action to a trusted immutable commit. The production mode is always multi-agent; the offline mock is used for regression tests only.

The included repository workflow reviews same-repository PRs to main, direct main pushes and manual baseline requests. Only trusted repository writers should have access to the workflows and provider credentials. Fork PRs are skipped. The workflow checks out trusted implementation code, reads PR changes through the GitHub API, and never executes submitted source.

GitHub runners are ephemeral; no backend server is required. The API keys must have valid model access. Gemini and Groq quotas depend on the account; OpenRouter is restricted to free routing. Per-process request caps and timeouts limit each run, not aggregate daily billing. Live evaluation is opt-in by manual workflow dispatch to avoid unnecessary API usage.

The model sees source excerpts and tool responses. Do not use on code that cannot be shared with these providers. Reports and proposals are available as Actions artifacts for seven days; private code should only be used with appropriate repository access controls.

The former web/Java app is archived on legacy-web-app. Hosting that branch is separate from GitHub agent operation.
