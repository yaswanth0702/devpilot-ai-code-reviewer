# LOCAL RUN AND DEBUG

Open the repository root (the folder containing agent, gateway, and .vscode) in VS Code.
Install Microsoft's Python, Python Debugger, and Extension Pack for Java extensions. If an alternative Java extension intercepts the launch, disable that extension for this workspace and reload VS Code.

## ONE-TIME SETUP

Use Python 3.10 or later (3.12 matches the Docker image) and JDK 21 (matches the Maven project and CI). In VS Code, use Java: Configure Java Runtime to select JDK 21 for the Maven project. Install Maven or let the Java extensions import the Maven project.

From the repository root, in the integrated terminal on macOS:

    python3 -m venv agent/.venv
    agent/.venv/bin/python -m pip install -e './agent[dev]'

The initial dependency installation and Java Maven import require network access. Stop DevPilot's Docker services if they use ports 8000 or 8081:

    docker compose stop

## START THE APPLICATION

Open Run and Debug (Command+Shift+D on Mac). Select **Run Entire DevPilot (Offline)** and press the green play button or F5. The compound launches FastAPI and Spring Boot together. For individual breakpoints, either backend can be launched independently. If a launch fails, inspect its terminal output. No reload process is used so the debugger can attach directly; restart after editing as needed.

- Website: http://localhost:8000
- Python health: http://localhost:8000/health
- Python API docs: http://localhost:8000/docs
- Java health: http://localhost:8081/actuator/health

The offline launch uses the mock provider, single-agent mode, an in-memory H2 gateway database and disabled conversation history and hybrid retrieval. It binds both services to localhost and does not load the private project .env file for the Python launch. Java uses a localhost-only dummy GitHub API URL, a blank GitHub token, and a non-secret local test webhook signing value required by SignatureVerifier. Never use that value in production. Do not test real GitHub webhooks using this configuration.

The compound runs both application backends and the browser UI, not native PostgreSQL or Redis. Use the existing Docker Compose setup for full persistence, or configure native database services separately. The offline debugger does not touch existing PostgreSQL volumes or API keys. H2 data is temporary. After dependencies are installed, offline debugging does not require hosted AI API calls.

## RUN TESTS

    cd agent
    .venv/bin/python -m pytest -q

For Java, from the repository root:

    cd gateway
    mvn test

The launch configuration is intended for macOS/Linux. Windows users must adjust the Python interpreter path to agent/.venv/Scripts/python.exe. The compound still requires verification on the developer's local VS Code installation.

## LIVE AI DEBUGGING WITHOUT DOCKER

Stop any manually launched or debug sessions before switching modes. Keep the private `.env` in the repository root, with your existing `GEMINI_API_KEY`, `GROQ_API_KEY` and `OPENROUTER_API_KEY` values. Do not commit or share that file. Select **Run Entire DevPilot (Live)** to launch the same local Java gateway and the Python multi-agent workflow. The Python-only live configuration is also available independently. Both configurations bind to loopback. Live mode loads the private `.env`, overrides provider and mode to Gemini/multi, disables history and hybrid retrieval until native services are configured, and clears GitHub and other paid-provider credentials. The gateway still uses the temporary H2 database and cannot contact the actual GitHub API through its configured loopback URL. The local webhook test value is not a production secret.

Verify `http://localhost:8000/health` returns provider `gemini`, mode `multi`, and history_enabled `false`. Verify `http://localhost:8081/actuator/health` returns `UP`. Then use a non-sensitive test file in the browser and inspect REVIEW DIAGNOSTICS and provider attempts. A healthy endpoint alone does not verify the external APIs. Live mode requires internet access and consumes existing API quotas; free access is subject to provider limits. Do not add paid billing just for testing. Actual VS Code compound startup and live review must be tested on the local machine.
