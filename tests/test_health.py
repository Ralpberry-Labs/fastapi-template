def test_liveness(client):
    r = client.get("/api/v1/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_readiness_checks_database(client):
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json()["database"] == "ok"


def test_request_id_header_is_returned_and_propagated(client):
    assert len(client.get("/api/v1/health/live").headers["X-Request-ID"]) == 32
    r = client.get("/api/v1/health/live", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"


def test_openapi_available_outside_production(client):
    assert client.get("/api/v1/openapi.json").status_code == 200
