import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def client(tmp_path, monkeypatch):
    from app.main import create_app

    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    with TestClient(create_app()) as client:
        yield client
