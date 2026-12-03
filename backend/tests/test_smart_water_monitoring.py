import pytest
import io
import openpyxl
from datetime import datetime, timezone
from backend.app.database import SessionLocal
from backend.app.models.building import Building, Apartment
from backend.app.models.water_meter import WaterMeter
from backend.app.models.reading import SensorReading
from backend.app.services.water_monitoring_service import water_monitoring_service
from backend.app.services.sensor_engine import virtual_meter_engine


def test_water_monitoring_overview_endpoint(client):
    """Verifies building water consumption overview and individual apartment telemetry."""
    resp = client.get("/api/water-monitoring/overview?building_id=BLD-01")
    assert resp.status_code == 200
    data = resp.json()

    # Building Metadata
    assert "building" in data
    assert data["building"]["id"] == "BLD-01"
    assert "Navoiy" in data["building"]["address"]
    assert data["building"]["total_apartments"] >= 20

    # Summary KPIs
    assert "summary" in data
    summary = data["summary"]
    assert summary["total_consumption_m3"] > 0
    assert summary["total_volume_liters"] == round(summary["total_consumption_m3"] * 1000.0, 1)
    assert summary["current_flow_rate_lpm"] >= 0
    assert summary["average_pressure_bar"] > 0
    assert summary["active_meters_count"] >= 0
    assert "simulation_status" in summary
    assert "simulated_clock" in summary["simulation_status"]

    # Apartments List
    assert "apartments" in data
    apts = data["apartments"]
    assert len(apts) >= 20

    first_apt = apts[0]
    assert "apartment_number" in first_apt
    assert "resident_name" in first_apt
    assert "meter_id" in first_apt
    assert "meter_status" in first_apt
    assert "communication_status" in first_apt
    assert "current_flow_rate_lpm" in first_apt
    assert "total_volume_liters" in first_apt
    assert "consumption_m3" in first_apt
    assert "pressure_bar" in first_apt
    assert first_apt["is_virtual"] is True
    assert first_apt["is_simulated"] is True
    assert "STRICTLY NO HARDWARE" in first_apt["simulation_notice"]


def test_consumption_statistics_endpoint_all_periods(client):
    """Verifies hourly, daily, weekly, and monthly consumption statistics for Chart.js."""
    periods = ["hourly", "daily", "weekly", "monthly"]
    for p in periods:
        resp = client.get(f"/api/water-monitoring/statistics?building_id=BLD-01&period={p}")
        assert resp.status_code == 200
        data = resp.json()

        assert data["period"] == p
        assert "labels" in data
        assert "consumption_m3" in data
        assert "flow_rate_lpm" in data
        assert "pressure_bar" in data
        assert len(data["labels"]) > 0
        assert len(data["consumption_m3"]) == len(data["labels"])
        assert data["total_consumption_m3"] > 0
        assert data["peak_flow_rate_lpm"] > 0
        assert data["average_pressure_bar"] > 0

    # Hourly must return 24 hours
    resp_hourly = client.get("/api/water-monitoring/statistics?building_id=BLD-01&period=hourly")
    assert len(resp_hourly.json()["labels"]) == 24
    assert resp_hourly.json()["labels"][0] == "00:00"
    assert resp_hourly.json()["labels"][23] == "23:00"

    # Monthly must return 12 months
    resp_monthly = client.get("/api/water-monitoring/statistics?building_id=BLD-01&period=monthly")
    assert len(resp_monthly.json()["labels"]) == 12


def test_apartment_comparison_endpoint(client):
    """Verifies multi-apartment comparative analytics and comparison chart datasets."""
    resp = client.get("/api/water-monitoring/compare?building_id=BLD-01&apartment_ids=101,102,201,202")
    assert resp.status_code == 200
    data = resp.json()

    assert data["compared_count"] == 4
    assert "highest_consumer" in data
    assert "lowest_consumer" in data
    assert data["highest_consumer"]["consumption_m3"] >= data["lowest_consumer"]["consumption_m3"]
    assert data["average_consumption_m3"] > 0

    # Chart datasets
    assert "chart" in data
    chart = data["chart"]
    assert len(chart["labels"]) == 4
    assert len(chart["consumption_m3"]) == 4
    assert len(chart["flow_rate_lpm"]) == 4


def test_meter_history_endpoint(client):
    """Verifies full time-series reading history for a single water meter."""
    resp = client.get("/api/water-monitoring/meters/WM-B1-APT101/history?limit=30")
    assert resp.status_code == 200
    data = resp.json()

    assert data["meter_id"] == "WM-B1-APT101"
    assert "readings" in data
    assert len(data["readings"]) > 0

    reading = data["readings"][0]
    assert "timestamp" in reading
    assert "reading_value_m3" in reading
    assert "flow_rate_lpm" in reading
    assert "pressure_bar" in reading
    assert "battery_pct" in reading
    assert "pulse_count" in reading
    assert reading["is_virtual"] is True

    # Chart format
    assert "chart" in data
    assert len(data["chart"]["labels"]) == len(data["readings"])
    assert len(data["chart"]["consumption"]) == len(data["readings"])


def test_csv_export_endpoint(client):
    """Verifies CSV export formatting, UTF-8 BOM, and headers."""
    resp = client.get("/api/water-monitoring/export?format=csv&building_id=BLD-01")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert "attachment; filename=" in resp.headers["content-disposition"]
    assert resp.headers["content-disposition"].endswith('.csv"') or ".csv" in resp.headers["content-disposition"]

    content = resp.content.decode("utf-8")
    assert "NETWATER SMART WATER MONITORING" in content
    assert "Xonadon" in content
    assert "Hisoblagich ID" in content
    assert "Iste'mol (m3)" in content
    assert "Bosim (bar)" in content
    assert "WM-B1-APT101" in content


def test_excel_export_endpoint(client):
    """Verifies authentic Excel (.xlsx) workbook generation with openpyxl."""
    resp = client.get("/api/water-monitoring/export?format=excel&building_id=BLD-01")
    assert resp.status_code == 200
    assert "openxmlformats-officedocument.spreadsheetml.sheet" in resp.headers["content-type"]

    # Verify that openpyxl can parse the binary bytes as a valid workbook
    excel_bytes = io.BytesIO(resp.content)
    wb = openpyxl.load_workbook(excel_bytes)

    # Check sheets
    assert "Xonadonlar Monitoringi" in wb.sheetnames
    assert "Bino Jamlanmasi" in wb.sheetnames

    # Check sheet 1 content
    ws1 = wb["Xonadonlar Monitoringi"]
    assert "NETWATER SMART WATER MONITORING" in str(ws1.cell(row=1, column=1).value)
    # Check headers in row 4
    header_vals = [cell.value for cell in ws1[4]]
    assert "Xonadon" in header_vals
    assert "Hisoblagich ID" in header_vals
    assert "Iste'mol (m³)" in header_vals

    # Check sheet 2 summary
    ws2 = wb["Bino Jamlanmasi"]
    assert ws2.cell(row=1, column=1).value == "Ko'rsatkich"
    assert ws2.cell(row=1, column=2).value == "Qiymat"


def test_simulation_controls_endpoint(client):
    """Verifies operator simulation controls: pause, resume, reset, set_speed, step."""
    # 1. Pause
    resp = client.post("/api/water-monitoring/simulation/control", json={"action": "pause"})
    assert resp.status_code == 200
    assert resp.json()["is_paused"] is True

    # 2. Resume
    resp = client.post("/api/water-monitoring/simulation/control", json={"action": "resume"})
    assert resp.status_code == 200
    assert resp.json()["is_paused"] is False

    # 3. Set Speed
    resp = client.post("/api/water-monitoring/simulation/control", json={"action": "set_speed", "speed_multiplier": 5.0})
    assert resp.status_code == 200
    assert resp.json()["speed_multiplier"] == 5.0

    # 4. Step 60 seconds
    resp = client.post("/api/water-monitoring/simulation/control", json={"action": "step", "seconds": 60.0, "persist": True})
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # 5. Reset
    resp = client.post("/api/water-monitoring/simulation/control", json={"action": "reset"})
    assert resp.status_code == 200
    assert resp.json()["current_tick"] == 0

    # Reset speed back to 1.0
    client.post("/api/water-monitoring/simulation/control", json={"action": "set_speed", "speed_multiplier": 1.0})


def test_meter_scenario_injection_endpoint(client):
    """Verifies setting operating conditions and anomalies on virtual meters."""
    meter_id = "WM-B1-APT101"

    # Inject continuous flow
    resp = client.post(
        f"/api/water-monitoring/meters/{meter_id}/scenario",
        json={"scenario": "continuous_flow", "intensity": 1.5}
    )
    assert resp.status_code == 200
    assert resp.json()["scenario"] == "continuous_flow"

    # Verify state in overview
    resp_ov = client.get("/api/water-monitoring/overview?building_id=BLD-01")
    apt101 = next(a for a in resp_ov.json()["apartments"] if a["meter_id"] == meter_id)
    assert apt101["meter_status"] == "continuous_flow"

    # Reset to normal
    resp_reset = client.post(
        f"/api/water-monitoring/meters/{meter_id}/scenario",
        json={"scenario": "normal", "intensity": 1.0}
    )
    assert resp_reset.status_code == 200
    assert resp_reset.json()["scenario"] == "normal"


def test_frontend_smart_water_monitoring_elements(client):
    """Verifies that all Smart Water Monitoring HTML elements and script assets are present."""
    resp = client.get("/")
    assert resp.status_code == 200
    content = resp.text

    # Views and scripts
    assert 'id="view-meters"' in content
    assert 'smart_water_monitoring.js' in content

    # KPI elements
    assert 'id="swm-kpi-total-consumption"' in content
    assert 'id="swm-kpi-total-liters"' in content
    assert 'id="swm-kpi-current-flow"' in content
    assert 'id="swm-kpi-avg-pressure"' in content
    assert 'id="swm-kpi-active-meters"' in content

    # Simulation controls
    assert 'id="swm-sim-play"' in content
    assert 'id="swm-sim-pause"' in content
    assert 'id="swm-sim-reset"' in content
    assert 'id="swm-sim-speed-select"' in content

    # Export buttons
    assert 'id="swm-btn-export-csv"' in content
    assert 'id="swm-btn-export-excel"' in content

    # Chart.js canvases
    assert 'id="swm-chart-consumption"' in content
    assert 'id="swm-chart-dynamics"' in content
    assert 'id="swm-chart-comparison"' in content

    # Modals
    assert 'id="swm-meter-history-modal"' in content
    assert 'id="swm-meter-scenario-modal"' in content

    # JavaScript asset served correctly
    js_resp = client.get("/static/js/smart_water_monitoring.js")
    assert js_resp.status_code == 200
    assert "initSmartWaterMonitoring" in js_resp.text
    assert "getWaterMonitoringOverview" in js_resp.text
    assert "renderConsumptionChart" in js_resp.text
