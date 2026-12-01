from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

import app.models  # noqa: F401  (registers tables on Base.metadata)
from app.core.config import Settings
from app.db.base import Base
from app.db.session import make_engine
from app.main import create_app


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        secret_key=SecretStr("test-secret-key-that-is-long-enough-123456"),
        first_superuser_email="admin@example.com",
        first_superuser_password=SecretStr("admin-password-123"),
        _env_file=None,  # ignore any local .env during tests
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    application = create_app(settings)
    # Create the schema directly for speed; test_migrations.py covers Alembic separately.
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    engine.dispose()
    with TestClient(application) as c:  # `with` runs the lifespan (startup/shutdown)
        yield c


def register_and_login(
    client: TestClient, email: str = "user@example.com", password: str = "password-123"
) -> dict[str, str]:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": password, "full_name": "Test User"})
    assert r.status_code in (201, 409), r.text
    r = client.post("/api/v1/auth/token", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    return register_and_login(client)
