from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="geoagent-tests-"))
os.environ.update({
    "APP_ENV": "test",
    "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "DATA_DIR": str(_TMP / "data"),
    "JWT_SECRET": "test-secret-not-for-production-use-0123456789",
    "JOBS_SYNC": "true",
    "LLM_PROVIDER": "none",
    "LLM_PLANNING_MODE": "always",
    "LLM_EXPLAIN": "true",
    "SATELLITE_ENABLED": "false",
    "GEOCODER_ENABLED": "false",
    "LOGIN_RATE_LIMIT_PER_MINUTE": "1000",
    "BOOTSTRAP_ADMIN_EMAIL": "admin@example.com",
    "BOOTSTRAP_ADMIN_PASSWORD": "AdminPass123",
})

from fastapi.testclient import TestClient  # noqa: E402

from app.agents.llm import LLMProvider, clear_llm_override  # noqa: E402
from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.main import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_llm() -> Iterator[None]:
    clear_llm_override()
    yield
    clear_llm_override()


_counter = {"n": 0}


def register(client: TestClient, email: str | None = None) -> dict[str, str]:
    _counter["n"] += 1
    email = email or f"user{_counter['n']}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "Secret123", "full_name": "Test"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client: TestClient) -> dict[str, str]:
    return register(client)


@pytest.fixture
def demo(client: TestClient, auth: dict[str, str]) -> dict[str, Any]:
    r = client.post("/api/v1/demo/project", headers=auth)
    assert r.status_code == 201, r.text
    project = r.json()
    layers = client.get(f"/api/v1/projects/{project['id']}/layers", headers=auth).json()
    by_role: dict[str, list[dict]] = {}
    for l in layers:
        by_role.setdefault(l["role"], []).append(l)
    return {"project": project, "layers": layers, "by_role": by_role, "headers": auth}


class FakeLLM(LLMProvider):
    """LLM simulé : renvoie des réponses JSON scriptées (tests des workflows LangGraph)."""

    name = "fake"
    model = "fake-model"

    def __init__(self, responses: list[dict[str, Any] | Exception]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        self.calls.append((system, user))
        if not self.responses:
            return {"text": ""}
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
