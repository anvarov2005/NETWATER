import pytest

def test_health_check_endpoint(client):
    """Verifies that the /api/health endpoint returns 200 with operational status."""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert "NETWATER" in data["app_name"]
    assert "timestamp" in data
    assert "simulation" in data

def test_static_frontend_serving(client):
    """Verifies that the root path correctly serves the static frontend HTML."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert "NETWATER" in resp.text
    assert "text/html" in resp.headers["content-type"]

def test_cors_headers(client):
    """Verifies CORS headers for allowed local development origins."""
    headers = {
        "Origin": "http://127.0.0.1:8000",
        "Access-Control-Request-Method": "GET"
    }
    resp = client.options("/api/health", headers=headers)
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://127.0.0.1:8000"
