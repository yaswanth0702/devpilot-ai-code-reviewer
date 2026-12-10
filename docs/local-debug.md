# LOCAL RUN AND DEBUG

Open the repository root (the folder containing agent, gateway, and .vscode) in VS Code.
Install Microsoft's Python, Python Debugger, and Extension Pack for Java extensions. If an alternative Java extension intercepts the launch, disable that extension for this workspace and reload VS Code.

## ONE-TIME SETUP

Use Python 3.10 or later (3.12 matches the Docker image) and JDK 21 (matches the Maven project and CI). In VS Code, use Java: Configure Java Runtime to select JDK 21 for the Maven project. Install Maven or let the Java extensions import the Maven project.

From the repository root, in the integrated terminal on macOS:

    python3 -m venv agent/.venv
    agent/.venv/bin/python -m pip install -e './agent[dev]'

The initial dependency installation and Java Maven import require network access. Stop DevPilot's Docker services if they use ports 8000 or 8080:

    docker compose stop

## START THE APPLICATION

Open Run and Debug (Command+Shift+D on Mac). Select **Run Entire DevPilot (Offline)** and press the green play button or F5. The compound launches FastAPI and Spring Boot together. For individual breakpoints, either backend can be launched independently. If a launch fails, inspect its terminal output. No reload process is used so the debugger can attach directly; restart after editing as needed.

- Website: http://localhost:8000
- Python health: http://localhost:8000/health
- Python API docs: http://localhost:8000/docs
- Java health: http://localhost:8080/actuator/health

The offline launch uses the mock provider, single-agent mode, an in-memory H2 gateway database and disabled conversation history and hybrid retrieval. It binds both services to localhost and does not load the private project .env file for the Python launch. Java uses a localhost-only dummy GitHub API URL and blank GitHub credentials. Do not test real GitHub webhooks using this configuration.

The compound runs both application backends and the browser UI, not native PostgreSQL or Redis. Use the existing Docker Compose setup for full persistence and live multi-agent tests, or configure native database services separately. The offline debugger does not touch existing PostgreSQL volumes or API keys. H2 data is temporary. After dependencies are installed, offline debugging does not require hosted AI API calls.

## RUN TESTS

    cd agent
    .venv/bin/python -m pytest -q

For Java, from the repository root:

    cd gateway
    mvn test

The launch configuration is intended for macOS/Linux. Windows users must adjust the Python interpreter path to agent/.venv/Scripts/python.exe. The compound still requires verification on the developer's local VS Code installation.
