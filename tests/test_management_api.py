import pytest

def test_api_list_buildings(client):
    resp = client.get("/api/management/buildings")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    if len(data) > 0:
        b = data[0]
        assert "id" in b
        assert "name" in b
        assert "district" in b

def test_api_building_detail(client):
    resp = client.get("/api/management/buildings/BLD-01")
    if resp.status_code == 200:
        data = resp.json()
        assert data["id"] == "BLD-01"
        assert "apartments" in data

def test_api_list_subscribers(client):
    resp = client.get("/api/management/subscribers")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)

def test_api_list_water_meters(client):
    resp = client.get("/api/management/water-meters")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)

def test_api_network_infra(client):
    resp = client.get("/api/management/network-infra")
    assert resp.status_code == 200
    data = resp.json()
    assert "devices" in data
    assert "connections" in data
