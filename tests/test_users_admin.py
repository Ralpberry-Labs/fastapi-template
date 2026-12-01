from tests.conftest import register_and_login


def test_list_users_requires_superuser(client):
    user = register_and_login(client, "plain@example.com")
    assert client.get("/api/v1/users", headers=user).status_code == 403
    admin = register_and_login(client, "admin@example.com", "admin-password-123")
    emails = [u["email"] for u in client.get("/api/v1/users", headers=admin).json()]
    assert "plain@example.com" in emails and "admin@example.com" in emails
