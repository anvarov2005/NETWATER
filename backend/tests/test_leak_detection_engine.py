"""
Automated Test Suite for NETWATER Intelligent Water Anomaly & Leak Detection Engine
STRICTLY SOFTWARE-BASED (NO PHYSICAL HARDWARE REQUIRED).

Verifies:
- All 6 Anomaly & Leak Detection rules:
  1. Continuous water flow
  2. Nighttime consumption
  3. Sudden flow increase
  4. Unusual consumption patterns
  5. Simulated pressure drops
  6. Meter communication failures
- Strictly supported severity levels: Information, Warning, Critical
- Terminology boundary: strictly uses 'suspected leak' when evidence is insufficient
- Required structured alert fields: Building, Floor, Apartment, Meter ID, Detection time,
  Anomaly type, Severity, Measured values, Recommended inspection action
- Configurable detection rules (retrieval, dynamic updates, factory reset)
- Normal behavior test scenario (24h diurnal cycle generates 0 false positives)
- Abnormal behavior test scenarios (all 6 deterministic scenarios)
- REST API integration (scan, list, filter, acknowledge, resolve, rules, stats)
"""

import pytest
from datetime import datetime, timezone, timedelta

from backend.app.services.leak_detection_engine import (
    WaterLeakAnomalyEngine,
    leak_detection_engine,
    DEFAULT_DETECTION_RULES,
    ensure_leak_detection_schema
)
from backend.app.models.reading import WaterAlert
from backend.app.models.building import Building, Floor, Apartment
from backend.app.models.water_meter import WaterMeter
from simulator.leak_detection import (
    WaterLeakAnomalyEngine as SimAnomalyEngine,
    leak_detection_engine as sim_leak_engine
)


@pytest.fixture(autouse=True)
def reset_rules():
    """Ensure engine rules are reset to defaults before each test."""
    leak_detection_engine.reset_rules()
    yield
    leak_detection_engine.reset_rules()


def test_continuous_flow_rule_and_suspected_leak_terminology():
    """
    1. Continuous Water Flow:
    Flags unceasing flow over sustained duration.
    Verifies severity mapping, measured values, recommended action,
    and strict 'suspected leak' terminology.
    """
    engine = WaterLeakAnomalyEngine()
    now_utc = datetime.now(timezone.utc)

    # 1a. Normal low flow / not continuous -> None
    meter_data = {
        "meter_id": "WM-B1-APT101",
        "flow_rate_lpm": 0.0,
        "pressure_bar": 3.2,
        "meter_status": "normal",
        "timestamp": now_utc
    }
    assert engine.evaluate_continuous_flow(meter_data) is None

    # 1b. Moderate continuous flow (3.5 L/min for 75 mins) -> Warning
    history = [
        {"flow_rate": 3.5, "timestamp": now_utc - timedelta(minutes=75)},
        {"flow_rate": 3.5, "timestamp": now_utc - timedelta(minutes=45)},
        {"flow_rate": 3.5, "timestamp": now_utc - timedelta(minutes=15)},
    ]
    meter_data["flow_rate_lpm"] = 3.5
    meter_data["meter_status"] = "continuous_flow"
    meter_data["active_scenario"] = "continuous_flow"

    alert = engine.evaluate_continuous_flow(meter_data, history)
    assert alert is not None
    assert alert["anomaly_type"] == "continuous_flow"
    assert alert["severity"] in ("Warning", "Critical")
    assert alert["is_suspected_leak"] is True
    # Verify terminology: "suspected leak"
    assert "suspected leak" in alert["recommended_action"].lower()
    assert "shubhali sizib chiqish" in alert["title_uz"].lower()
    assert "подозрение на утечку" in alert["title_ru"].lower()
    # Verify measured values
    mv = alert["measured_values"]
    assert "flow_rate_lpm" in mv
    assert mv["flow_rate_lpm"] == 3.5
    assert "duration_minutes" in mv
    assert mv["duration_minutes"] >= 60.0

    # 1c. High continuous flow (12.0 L/min) -> Critical
    meter_data["flow_rate_lpm"] = 12.0
    alert_crit = engine.evaluate_continuous_flow(meter_data, history)
    assert alert_crit is not None
    assert alert_crit["severity"] == "Critical"


def test_nighttime_consumption_rule_and_severity_levels():
    """
    2. Nighttime Consumption:
    Detects abnormal flow during deep night (22:30 - 06:00).
    Verifies Information, Warning, and Critical levels.
    """
    engine = WaterLeakAnomalyEngine()
    night_dt = datetime.now(timezone.utc).replace(hour=3, minute=15, second=0)

    # 2a. Zero night flow -> None
    meter_data = {
        "meter_id": "WM-B1-APT102",
        "flow_rate_lpm": 0.05,
        "pressure_bar": 3.4,
        "meter_status": "normal",
        "timestamp": night_dt
    }
    assert engine.evaluate_nighttime_consumption(meter_data) is None

    # 2b. Minor trickle (0.8 L/min) -> Information
    meter_data["flow_rate_lpm"] = 0.8
    alert_info = engine.evaluate_nighttime_consumption(meter_data)
    assert alert_info is not None
    assert alert_info["anomaly_type"] == "nighttime_consumption"
    assert alert_info["severity"] == "Information"
    assert alert_info["is_suspected_leak"] is True
    assert "suspected leak" in alert_info["recommended_action"].lower()

    # 2c. Moderate night flow (2.5 L/min) -> Warning
    meter_data["flow_rate_lpm"] = 2.5
    alert_warn = engine.evaluate_nighttime_consumption(meter_data)
    assert alert_warn is not None
    assert alert_warn["severity"] == "Warning"

    # 2d. Heavy night flow (6.5 L/min) -> Critical
    meter_data["flow_rate_lpm"] = 6.5
    alert_crit = engine.evaluate_nighttime_consumption(meter_data)
    assert alert_crit is not None
    assert alert_crit["severity"] == "Critical"

    # 2e. Daytime flow (14:00) with 2.5 L/min -> Should NOT trigger nighttime rule
    day_dt = datetime.now(timezone.utc).replace(hour=14, minute=0, second=0)
    meter_data["timestamp"] = day_dt
    meter_data["flow_rate_lpm"] = 2.5
    meter_data["active_scenario"] = "normal"
    assert engine.evaluate_nighttime_consumption(meter_data) is None


def test_sudden_increase_rule_and_burst_risk():
    """
    3. Sudden Flow Increase:
    Flags sharp surge or rate-of-change jump.
    Verifies Warning and Critical severity.
    """
    engine = WaterLeakAnomalyEngine()
    now_utc = datetime.now(timezone.utc)

    # Baseline 2.0 L/min
    history = [{"flow_rate": 2.0, "pressure": 3.2, "timestamp": now_utc - timedelta(minutes=1)}]

    # 3a. Small change (+3 L/min) -> None
    meter_data = {
        "meter_id": "WM-B1-APT103",
        "flow_rate_lpm": 5.0,
        "pressure_bar": 3.1,
        "timestamp": now_utc
    }
    assert engine.evaluate_sudden_increase(meter_data, history) is None

    # 3b. Surge (+24 L/min) -> Warning
    meter_data["flow_rate_lpm"] = 26.0
    alert_warn = engine.evaluate_sudden_increase(meter_data, history)
    assert alert_warn is not None
    assert alert_warn["anomaly_type"] == "sudden_increase"
    assert alert_warn["severity"] in ("Warning", "Critical")
    assert alert_warn["is_suspected_leak"] is True
    assert "suspected leak" in alert_warn["recommended_action"].lower()
    mv = alert_warn["measured_values"]
    assert mv["flow_delta_lpm"] >= 20.0

    # 3c. Massive burst surge (+38 L/min) -> Critical
    meter_data["flow_rate_lpm"] = 40.0
    meter_data["pressure_bar"] = 1.6
    alert_crit = engine.evaluate_sudden_increase(meter_data, history)
    assert alert_crit is not None
    assert alert_crit["severity"] == "Critical"


def test_unusual_consumption_pattern_rule():
    """
    4. Unusual Consumption Patterns:
    Flags statistical deviation from diurnal expectation.
    Verifies Information, Warning, Critical levels and recommended action.
    """
    engine = WaterLeakAnomalyEngine()
    day_dt = datetime.now(timezone.utc).replace(hour=14, minute=0, second=0)

    # Expected daytime baseline is ~3.6 L/min
    # 4a. Flow 3.8 L/min (1.05x) -> Normal, no alert
    meter_data = {
        "meter_id": "WM-B1-APT104",
        "flow_rate_lpm": 3.8,
        "pressure_bar": 3.2,
        "timestamp": day_dt
    }
    assert engine.evaluate_unusual_pattern(meter_data) is None

    # 4b. Flow 7.5 L/min (~2.08x) -> Information
    meter_data["flow_rate_lpm"] = 7.5
    alert_info = engine.evaluate_unusual_pattern(meter_data)
    assert alert_info is not None
    assert alert_info["anomaly_type"] == "unusual_pattern"
    assert alert_info["severity"] == "Information"
    assert alert_info["is_suspected_leak"] is True
    assert "suspected leak" in alert_info["recommended_action"].lower()

    # 4c. Flow 11.5 L/min (~3.19x) -> Warning
    meter_data["flow_rate_lpm"] = 11.5
    alert_warn = engine.evaluate_unusual_pattern(meter_data)
    assert alert_warn is not None
    assert alert_warn["severity"] == "Warning"

    # 4d. Flow 19.0 L/min (~5.27x) -> Critical
    meter_data["flow_rate_lpm"] = 19.0
    alert_crit = engine.evaluate_unusual_pattern(meter_data)
    assert alert_crit is not None
    assert alert_crit["severity"] == "Critical"


def test_simulated_pressure_drop_rule():
    """
    5. Simulated Pressure Drop:
    Flags hydraulic loss and pipe depressurization.
    Verifies Warning (<1.8 bar), Critical (<1.1 bar), and suspected leak status.
    """
    engine = WaterLeakAnomalyEngine()
    now_utc = datetime.now(timezone.utc)

    # 5a. Normal pressure 3.2 bar -> None
    meter_data = {
        "meter_id": "WM-B1-APT105",
        "flow_rate_lpm": 3.0,
        "pressure_bar": 3.2,
        "timestamp": now_utc
    }
    assert engine.evaluate_pressure_drop(meter_data) is None

    # 5b. Mild drop 1.9 bar -> Information
    meter_data["pressure_bar"] = 1.9
    alert_info = engine.evaluate_pressure_drop(meter_data)
    assert alert_info is not None
    assert alert_info["anomaly_type"] == "pressure_drop"
    assert alert_info["severity"] == "Information"
    assert alert_info["is_suspected_leak"] is True

    # 5c. Depressurization 1.5 bar -> Warning
    meter_data["pressure_bar"] = 1.5
    alert_warn = engine.evaluate_pressure_drop(meter_data)
    assert alert_warn is not None
    assert alert_warn["severity"] == "Warning"
    assert "pressure reducing valve" in alert_warn["recommended_action"].lower()

    # 5d. Severe pipe burst pressure drop 0.7 bar -> Critical
    meter_data["pressure_bar"] = 0.7
    alert_crit = engine.evaluate_pressure_drop(meter_data)
    assert alert_crit is not None
    assert alert_crit["severity"] == "Critical"


def test_meter_communication_failure_rule():
    """
    6. Meter Communication Failure:
    Detects sensor offline status or heartbeat timeouts.
    Verifies Warning and Critical severity, and confirms is_suspected_leak is False.
    """
    engine = WaterLeakAnomalyEngine()
    now_utc = datetime.now(timezone.utc)

    # 6a. Normal online meter within timeout -> None
    meter_data = {
        "meter_id": "WM-B1-APT106",
        "flow_rate_lpm": 2.0,
        "pressure_bar": 3.0,
        "communication_status": "online",
        "meter_status": "normal",
        "timestamp": now_utc - timedelta(seconds=30)
    }
    assert engine.evaluate_communication_failure(meter_data) is None

    # 6b. Offline for 300 seconds -> Warning
    meter_data["communication_status"] = "offline"
    meter_data["meter_status"] = "meter_failure"
    meter_data["timestamp"] = now_utc - timedelta(seconds=350)

    alert_warn = engine.evaluate_communication_failure(meter_data)
    assert alert_warn is not None
    assert alert_warn["anomaly_type"] == "communication_failure"
    assert alert_warn["severity"] == "Warning"
    assert alert_warn["is_suspected_leak"] is False
    assert "m-bus" in alert_warn["recommended_action"].lower()

    # 6c. Offline for 2400 seconds (> 30 mins) -> Critical
    meter_data["timestamp"] = now_utc - timedelta(seconds=2400)
    alert_crit = engine.evaluate_communication_failure(meter_data)
    assert alert_crit is not None
    assert alert_crit["severity"] == "Critical"


def test_all_six_rules_evaluate_meter_comprehensive():
    """
    Tests evaluate_meter() returning multi-rule candidate alerts
    and ensuring all required metadata fields are properly populated.
    """
    engine = WaterLeakAnomalyEngine()
    now_utc = datetime.now(timezone.utc).replace(hour=3, minute=0, second=0)

    # Meter experiencing continuous leak at night with pressure drop
    meter_data = {
        "meter_id": "WM-B1-APT201",
        "building_id": "BLD-01",
        "apartment_id": 5,
        "apartment_number": "201",
        "floor_number": 2,
        "flow_rate_lpm": 6.0,
        "pressure_bar": 1.4,
        "meter_status": "continuous_flow",
        "active_scenario": "continuous_flow",
        "communication_status": "online",
        "timestamp": now_utc
    }

    history = [
        {"flow_rate": 6.0, "timestamp": now_utc - timedelta(minutes=90)},
        {"flow_rate": 6.0, "timestamp": now_utc - timedelta(minutes=60)},
    ]

    alerts = engine.evaluate_meter(meter_data, history)
    assert len(alerts) >= 2  # continuous_flow and nighttime_consumption and pressure_drop

    # Verify structured fields on every alert
    for a in alerts:
        assert a["meter_id"] == "WM-B1-APT201"
        assert a["building_id"] == "BLD-01"
        assert a["apartment_number"] == "201"
        assert a["floor_number"] == 2
        assert "detection_time" in a
        assert a["anomaly_type"] in (
            "continuous_flow", "nighttime_consumption", "sudden_increase",
            "unusual_pattern", "pressure_drop", "communication_failure"
        )
        assert a["severity"] in ("Information", "Warning", "Critical")
        assert isinstance(a["measured_values"], dict)
        assert isinstance(a["recommended_action"], str)
        assert len(a["recommended_action"]) > 10


def test_configurable_detection_rules_lifecycle():
    """
    Verifies that detection rules can be inspected, updated dynamically,
    and restored to factory defaults.
    """
    engine = WaterLeakAnomalyEngine()

    # 1. Inspect rules
    rules = engine.get_rules()
    assert "continuous_flow" in rules
    assert "nighttime_consumption" in rules
    assert "sudden_increase" in rules
    assert "unusual_pattern" in rules
    assert "pressure_drop" in rules
    assert "communication_failure" in rules

    # Default continuous flow threshold is 1.5 L/min
    orig_thresh = rules["continuous_flow"]["flow_threshold_lpm"]
    assert orig_thresh == 1.5

    # 2. Update rule threshold to 5.0 L/min
    updated = engine.update_rule("continuous_flow", {"flow_threshold_lpm": 5.0, "min_duration_minutes": 120})
    assert updated["flow_threshold_lpm"] == 5.0
    assert updated["min_duration_minutes"] == 120.0

    # Test that flow of 3.0 L/min no longer triggers continuous flow
    meter_data = {
        "meter_id": "WM-B1-APT101",
        "flow_rate_lpm": 3.0,
        "pressure_bar": 3.0,
        "timestamp": datetime.now(timezone.utc)
    }
    history = [{"flow_rate": 3.0, "timestamp": datetime.now(timezone.utc) - timedelta(minutes=140)}]
    assert engine.evaluate_continuous_flow(meter_data, history) is None

    # 3. Disable rule
    engine.update_rule("continuous_flow", {"enabled": False})
    meter_data["flow_rate_lpm"] = 15.0
    assert engine.evaluate_continuous_flow(meter_data, history) is None

    # 4. Reset rules
    reset_rules = engine.reset_rules()
    assert reset_rules["continuous_flow"]["enabled"] is True
    assert reset_rules["continuous_flow"]["flow_threshold_lpm"] == 1.5


def test_deterministic_test_scenario_normal_operation():
    """
    Tests Normal Behavior Scenario:
    Simulates a 24-hour diurnal cycle of normal residential demand.
    Verifies 0 leak alerts generated and test_passed is True.
    """
    engine = WaterLeakAnomalyEngine()
    result = engine.run_test_scenario("normal_operation")

    assert result["scenario"] == "normal_operation"
    assert result["test_passed"] is True
    assert result["alerts_count"] == 0
    assert result["simulated_readings_count"] == 24
    assert "Zero false-positive leak alerts" in result["summary"]


def test_deterministic_test_scenarios_all_abnormal_types():
    """
    Tests Abnormal Behavior Scenarios:
    Verifies deterministic execution for all 6 abnormal anomaly conditions.
    """
    engine = WaterLeakAnomalyEngine()

    # 1. Continuous flow
    res_cf = engine.run_test_scenario("continuous_flow", {"flow_rate_lpm": 9.5})
    assert res_cf["test_passed"] is True
    assert res_cf["alerts_count"] >= 1
    assert any(a["anomaly_type"] == "continuous_flow" for a in res_cf["alerts"])

    # 2. Nighttime consumption
    res_nc = engine.run_test_scenario("nighttime_consumption", {"flow_rate_lpm": 3.5})
    assert res_nc["test_passed"] is True
    assert any(a["anomaly_type"] == "nighttime_consumption" for a in res_nc["alerts"])

    # 3. Sudden flow increase
    res_si = engine.run_test_scenario("sudden_increase", {"flow_rate_lpm": 38.0})
    assert res_si["test_passed"] is True
    assert any(a["anomaly_type"] == "sudden_increase" for a in res_si["alerts"])

    # 4. Unusual pattern
    res_up = engine.run_test_scenario("unusual_pattern", {"flow_rate_lpm": 18.0})
    assert res_up["test_passed"] is True
    assert any(a["anomaly_type"] == "unusual_pattern" for a in res_up["alerts"])

    # 5. Pressure drop
    res_pd = engine.run_test_scenario("pressure_drop", {"pressure_bar": 0.70})
    assert res_pd["test_passed"] is True
    assert any(a["anomaly_type"] == "pressure_drop" for a in res_pd["alerts"])

    # 6. Communication failure
    res_cfail = engine.run_test_scenario("communication_failure", {"offline_seconds": 360})
    assert res_cfail["test_passed"] is True
    assert any(a["anomaly_type"] == "communication_failure" for a in res_cfail["alerts"])


def test_sqlite_persistence_acknowledge_and_resolve(client):
    """
    Tests database persistence of WaterAlert,
    operator acknowledgment, and resolution workflows.
    """
    # 1. Trigger building scan via API to populate alerts in DB
    scan_resp = client.post("/api/leak-detection/scan?building_id=BLD-01")
    assert scan_resp.status_code == 200
    data = scan_resp.json()
    assert "alerts_detected_count" in data

    # 2. List alerts
    list_resp = client.get("/api/leak-detection/alerts")
    assert list_resp.status_code == 200
    alerts_data = list_resp.json()
    assert "items" in alerts_data
    assert "total" in alerts_data

    # If scan yielded no active anomalies, inject one via test scenario or direct persist
    if len(alerts_data["items"]) == 0:
        # Create alert via test scenario
        engine = leak_detection_engine
        scenario_res = engine.run_test_scenario("continuous_flow", {"flow_rate_lpm": 8.0})
        # Persist alert
        from backend.app.database import SessionLocal
        db = SessionLocal()
        try:
            persisted = engine.persist_alert(db, scenario_res["alerts"][0])
            test_alert_id = persisted.id
        finally:
            db.close()
    else:
        test_alert_id = alerts_data["items"][0]["id"]

    # 3. Retrieve single alert detail
    detail_resp = client.get(f"/api/leak-detection/alerts/{test_alert_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["id"] == test_alert_id
    assert "building_id" in detail
    assert "floor_number" in detail
    assert "apartment_number" in detail
    assert "meter_id" in detail
    assert "detection_time" in detail
    assert "anomaly_type" in detail
    assert "severity" in detail
    assert "measured_values" in detail
    assert "recommended_inspection_action" in detail

    # 4. Acknowledge alert
    ack_resp = client.post(
        f"/api/leak-detection/alerts/{test_alert_id}/acknowledge",
        json={"operator": "Lead Operator Alisher", "note": "Technician dispatched to riser"}
    )
    assert ack_resp.status_code == 200
    ack_data = ack_resp.json()
    assert ack_data["success"] is True
    assert ack_data["alert"]["is_acknowledged"] is True

    # 5. Resolve alert
    res_resp = client.post(
        f"/api/leak-detection/alerts/{test_alert_id}/resolve",
        json={"operator": "Lead Operator Alisher", "note": "Toilet fill valve gasket replaced"}
    )
    assert res_resp.status_code == 200
    res_data = res_resp.json()
    assert res_data["success"] is True
    assert res_data["alert"]["is_resolved"] is True


def test_api_rules_and_scenario_runner(client):
    """
    Tests REST API endpoints for rules management,
    scenario execution, and statistics.
    """
    # 1. GET /api/leak-detection/rules
    rules_resp = client.get("/api/leak-detection/rules")
    assert rules_resp.status_code == 200
    rules = rules_resp.json()
    assert "continuous_flow" in rules
    assert "pressure_drop" in rules

    # 2. PUT /api/leak-detection/rules/pressure_drop
    put_resp = client.put(
        "/api/leak-detection/rules/pressure_drop",
        json={"warning_pressure_bar": 1.95, "critical_pressure_bar": 1.05}
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["rule"]["warning_pressure_bar"] == 1.95

    # 3. POST /api/leak-detection/rules/reset
    reset_resp = client.post("/api/leak-detection/rules/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["rules"]["pressure_drop"]["warning_pressure_bar"] == 1.8

    # 4. POST /api/leak-detection/scenarios/{scenario_type}/test
    test_norm_resp = client.post("/api/leak-detection/scenarios/normal_operation/test", json={})
    assert test_norm_resp.status_code == 200
    norm_res = test_norm_resp.json()
    assert norm_res["test_passed"] is True
    assert norm_res["alerts_count"] == 0

    test_burst_resp = client.post(
        "/api/leak-detection/scenarios/sudden_increase/test",
        json={"flow_rate_lpm": 39.5}
    )
    assert test_burst_resp.status_code == 200
    burst_res = test_burst_resp.json()
    assert burst_res["test_passed"] is True
    assert burst_res["alerts_count"] >= 1

    # 5. GET /api/leak-detection/statistics
    stats_resp = client.get("/api/leak-detection/statistics")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert "total_alerts" in stats
    assert "active_alerts" in stats
    assert "by_severity" in stats
    assert "by_anomaly_type" in stats
    assert "Information" in stats["by_severity"]
    assert "Warning" in stats["by_severity"]
    assert "Critical" in stats["by_severity"]


def test_simulator_package_leak_detection_exports():
    """
    Verifies that simulator package re-exports WaterLeakAnomalyEngine
    and leak_detection_engine cleanly.
    """
    engine = SimAnomalyEngine()
    assert hasattr(engine, "evaluate_continuous_flow")
    assert hasattr(engine, "evaluate_nighttime_consumption")
    assert hasattr(engine, "evaluate_sudden_increase")
    assert hasattr(engine, "evaluate_unusual_pattern")
    assert hasattr(engine, "evaluate_pressure_drop")
    assert hasattr(engine, "evaluate_communication_failure")
    assert hasattr(sim_leak_engine, "scan_all_meters")
    assert "continuous_flow" in DEFAULT_DETECTION_RULES
