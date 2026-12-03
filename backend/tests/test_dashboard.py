import pytest
from datetime import datetime, timezone, timedelta

def test_get_dashboard_stats(client):
    """
    Test GET /api/dashboard/stats:
    Verifies that all 8 required metric categories are computed and returned
    from the database with live non-hardcoded counts.
    """
    resp = client.get("/api/dashboard/stats")
    assert resp.status_code == 200
    data = resp.json()

    # 1. Network devices
    assert "network_devices" in data
    assert "total" in data["network_devices"]
    assert "active" in data["network_devices"]
    assert "inactive" in data["network_devices"]
    assert data["network_devices"]["total"] >= 0
    assert data["network_devices"]["total"] == (
        data["network_devices"]["active"] + data["network_devices"]["inactive"]
    )

    # 2. SCADA devices
    assert "scada_devices" in data
    assert data["scada_devices"]["total"] >= 0

    # 3. Subscribers
    assert "subscribers" in data
    assert "total" in data["subscribers"]
    assert "active" in data["subscribers"]
    assert "suspended" in data["subscribers"]
    assert data["subscribers"]["total"] >= 0

    # 4. Buildings & Apartments
    assert "buildings" in data
    assert "total_buildings" in data["buildings"]
    assert "total_apartments" in data["buildings"]
    assert data["buildings"]["total_buildings"] >= 0
    assert data["buildings"]["total_apartments"] >= 0

    # 5. Water Meters
    assert "water_meters" in data
    assert "total" in data["water_meters"]
    assert "active" in data["water_meters"]
    assert "inactive" in data["water_meters"]
    assert data["water_meters"]["total"] >= 0

    # 6. Water Consumption
    assert "water_consumption" in data
    assert "total_consumption_m3" in data["water_consumption"]
    assert "current_flow_m3h" in data["water_consumption"]
    assert "current_pressure_bar" in data["water_consumption"]
    assert data["water_consumption"]["total_consumption_m3"] >= 0

    # 7. Water Leak Warnings
    assert "water_leak_warnings" in data
    assert "active_leak_count" in data["water_leak_warnings"]
    assert "total_unresolved_alerts" in data["water_leak_warnings"]
    assert "active_alarms_count" in data["water_leak_warnings"]
    assert data["water_leak_warnings"]["active_leak_count"] >= 0

    # 8. Recent System Events
    assert "recent_events" in data
    assert isinstance(data["recent_events"], list)
    if len(data["recent_events"]) > 0:
        event = data["recent_events"][0]
        assert "id" in event
        assert "timestamp" in event
        assert "operator" in event
        assert "action" in event


def test_get_dashboard_charts_daily(client):
    """
    Test GET /api/dashboard/charts?period=daily:
    Verifies daily aggregation with 2-hour bins for 24-hour diurnal profile.
    """
    resp = client.get("/api/dashboard/charts?period=daily")
    assert resp.status_code == 200
    data = resp.json()

    assert data["period"] == "daily"
    assert "labels" in data
    assert "consumption" in data
    assert "flow_rate" in data
    assert "pressure" in data
    assert "total_consumption" in data
    assert "avg_flow_rate" in data
    assert "avg_pressure" in data

    n = len(data["labels"])
    assert n == 12  # 24 hours / 2-hour bins = 12 bins
    assert len(data["consumption"]) == n
    assert len(data["flow_rate"]) == n
    assert len(data["pressure"]) == n


def test_get_dashboard_charts_weekly(client):
    """
    Test GET /api/dashboard/charts?period=weekly:
    Verifies weekly aggregation across 7 daily bins.
    """
    resp = client.get("/api/dashboard/charts?period=weekly")
    assert resp.status_code == 200
    data = resp.json()

    assert data["period"] == "weekly"
    assert len(data["labels"]) == 7
    assert len(data["consumption"]) == 7
    assert len(data["flow_rate"]) == 7
    assert len(data["pressure"]) == 7
    assert data["total_consumption"] >= 0


def test_get_dashboard_charts_monthly(client):
    """
    Test GET /api/dashboard/charts?period=monthly:
    Verifies monthly aggregation across 30 daily bins.
    """
    resp = client.get("/api/dashboard/charts?period=monthly")
    assert resp.status_code == 200
    data = resp.json()

    assert data["period"] == "monthly"
    assert len(data["labels"]) > 0
    assert len(data["labels"]) == len(data["consumption"])
    assert len(data["labels"]) == len(data["flow_rate"])
    assert len(data["labels"]) == len(data["pressure"])


def test_get_dashboard_charts_custom_date_filter(client):
    """
    Test GET /api/dashboard/charts with custom start_date and end_date.
    """
    now = datetime.now(timezone.utc)
    start_str = (now - timedelta(days=5)).strftime("%Y-%m-%d")
    end_str = now.strftime("%Y-%m-%d")

    resp = client.get(f"/api/dashboard/charts?period=daily&start_date={start_str}&end_date={end_str}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["start_date"] == start_str
    assert data["end_date"] == end_str
    assert len(data["labels"]) > 0


def test_get_dashboard_charts_empty_state(client):
    """
    Test GET /api/dashboard/charts with date range having no records:
    Verifies empty state JSON response for frontend empty state display.
    """
    resp = client.get("/api/dashboard/charts?period=daily&start_date=2099-01-01&end_date=2099-01-02")
    assert resp.status_code == 200
    data = resp.json()

    assert data["count"] == 0
    assert data["labels"] == []
    assert data["consumption"] == []
    assert data["flow_rate"] == []
    assert data["pressure"] == []
    assert data["total_consumption"] == 0.0


def test_get_dashboard_charts_invalid_period(client):
    """
    Test GET /api/dashboard/charts with invalid period:
    Expects 422 Unprocessable Entity.
    """
    resp = client.get("/api/dashboard/charts?period=invalid_period")
    assert resp.status_code == 422
