from datetime import timedelta

from app.core.security import create_access_token
from tests.conftest import register_and_login


def test_register_returns_public_fields_only(client):
    r = client.post("/api/v1/auth/register", json={"email": "New@Example.com", "password": "password-123"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "new@example.com"  # normalized
    assert "hashed_password" not in body and "password" not in body


def test_duplicate_email_conflicts(client):
    payload = {"email": "dup@example.com", "password": "password-123"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    assert client.post("/api/v1/auth/register", json=payload).status_code == 409


def test_register_validates_input(client):
    assert (
        client.post("/api/v1/auth/register", json={"email": "not-an-email", "password": "password-123"}).status_code
        == 422
    )
    assert client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "short"}).status_code == 422


def test_login_wrong_password_and_unknown_user(client):
    register_and_login(client, "x@example.com", "password-123")
    assert (
        client.post("/api/v1/auth/token", data={"username": "x@example.com", "password": "wrong-pass"}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/token", data={"username": "nobody@example.com", "password": "password-123"}
        ).status_code
        == 401
    )


def test_me_requires_valid_token(client, auth_headers):
    assert client.get("/api/v1/users/me").status_code == 401
    assert client.get("/api/v1/users/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    r = client.get("/api/v1/users/me", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["email"] == "user@example.com"


def test_expired_token_is_rejected(client, settings, auth_headers):
    me = client.get("/api/v1/users/me", headers=auth_headers).json()
    token = create_access_token(me["id"], settings, expires_delta=timedelta(seconds=-1))
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_token_signed_with_other_key_is_rejected(client, settings, auth_headers):
    me = client.get("/api/v1/users/me", headers=auth_headers).json()
    other = settings.model_copy(
        update={"secret_key": settings.secret_key.__class__("another-secret-key-also-long-enough-999")}
    )
    token = create_access_token(me["id"], other)
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_update_me_changes_password(client, auth_headers):
    r = client.patch(
        "/api/v1/users/me", headers=auth_headers, json={"password": "new-password-456", "full_name": "Renamed"}
    )
    assert r.status_code == 200 and r.json()["full_name"] == "Renamed"
    assert (
        client.post(
            "/api/v1/auth/token", data={"username": "user@example.com", "password": "new-password-456"}
        ).status_code
        == 200
    )
