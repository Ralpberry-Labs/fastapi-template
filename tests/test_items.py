from tests.conftest import register_and_login


def test_crud_flow(client, auth_headers):
    r = client.post("/api/v1/items", headers=auth_headers, json={"title": "First", "description": "hello"})
    assert r.status_code == 201
    item = r.json()

    assert client.get(f"/api/v1/items/{item['id']}", headers=auth_headers).json()["title"] == "First"

    r = client.patch(f"/api/v1/items/{item['id']}", headers=auth_headers, json={"title": "Renamed"})
    assert r.status_code == 200
    assert r.json()["title"] == "Renamed"
    assert r.json()["description"] == "hello"  # PATCH leaves unsent fields alone

    assert client.delete(f"/api/v1/items/{item['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"/api/v1/items/{item['id']}", headers=auth_headers).status_code == 404


def test_users_cannot_see_each_others_items(client):
    alice = register_and_login(client, "alice@example.com")
    bob = register_and_login(client, "bob@example.com")
    item = client.post("/api/v1/items", headers=alice, json={"title": "Private"}).json()

    assert client.get(f"/api/v1/items/{item['id']}", headers=bob).status_code == 404
    assert client.patch(f"/api/v1/items/{item['id']}", headers=bob, json={"title": "hacked"}).status_code == 404
    assert client.delete(f"/api/v1/items/{item['id']}", headers=bob).status_code == 404
    assert client.get("/api/v1/items", headers=bob).json()["total"] == 0


def test_superuser_sees_all_items(client):
    alice = register_and_login(client, "alice@example.com")
    client.post("/api/v1/items", headers=alice, json={"title": "Alice item"})
    admin = register_and_login(client, "admin@example.com", "admin-password-123")  # created at startup
    assert client.get("/api/v1/items", headers=admin).json()["total"] == 1


def test_pagination_and_search(client, auth_headers):
    for i in range(25):
        client.post("/api/v1/items", headers=auth_headers, json={"title": f"Task {i}"})
    page = client.get("/api/v1/items?limit=10&offset=20", headers=auth_headers).json()
    assert page["total"] == 25
    assert len(page["items"]) == 5
    found = client.get("/api/v1/items?q=Task 1", headers=auth_headers).json()
    assert found["total"] == 11  # Task 1, Task 10..19


def test_validation_errors(client, auth_headers):
    assert client.post("/api/v1/items", headers=auth_headers, json={"title": ""}).status_code == 422
    assert client.get("/api/v1/items?limit=1000", headers=auth_headers).status_code == 422
