import pytest
from fastapi.testclient import TestClient
from devpilot_agent.app import app
from devpilot_agent.history import owner_key


def test_history_disabled_by_default(monkeypatch):
    monkeypatch.delenv("DEVPILOT_ENABLE_HISTORY", raising=False)
    assert TestClient(app).get("/history").status_code == 503


def test_workspace_token_is_hashed_and_validated(monkeypatch):
    monkeypatch.setenv("DEVPILOT_ENABLE_HISTORY", "true")
    monkeypatch.setenv("DEVPILOT_HISTORY_DSN", "postgresql://not-used")
    token = "ab" * 32
    assert owner_key(token) != token
    assert len(owner_key(token)) == 64
    assert TestClient(app).get("/history").status_code == 401
