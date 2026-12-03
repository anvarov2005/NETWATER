import asyncio
import json
import logging
import math
import random
import time
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger("netwater.vse")

def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()

class VirtualSensorEngine:
    """
    Virtual Sensor Engine (VSE) for NETWATER.
    Simulates:
    - Diurnal municipal water consumption cycles
    - Pressure head, flow rates, and hydraulic resistance
    - Reservoir storage mass balance (dLevel/dt = Inflow - Outflow)
    - Pump discharge dynamics and electrical power
    - Water quality parameters (pH, Turbidity, Chlorine, Temperature, Conductivity)
    - Anomaly injection (bursts, leaks, contamination, valve jams, pump faults)
    """

    def __init__(self):
        self.is_running = False
        self.is_paused = False
        self.speed_multiplier = 1.0
        self.tick_interval = 1.0  # base seconds
        self.current_tick = 0
        self.simulated_hour = 8.0  # starts at 08:00 AM
        self.active_scenario: Optional[str] = None
        self.active_anomalies: Dict[str, Dict[str, Any]] = {}

        # In-memory device state cache for ultra-low latency reads and WS broadcasts
        self.devices_state: Dict[str, Dict[str, Any]] = {}
        self.total_accumulated_volume = 142580.0  # m3 baseline
        self.recent_telemetry_cache: Dict[str, List[Dict[str, Any]]] = {}

        # Callbacks registered for alarm generation or event broadcast
        self.telemetry_listeners = []
        self.alarm_listeners = []

        self._task: Optional[asyncio.Task] = None
        self.meter_engine: Optional[Any] = None
        self._init_default_topology_devices()

    def _init_default_topology_devices(self):
        """Initializes default virtual device states with realistic physical baselines."""
        self.devices_state = {
            # Reservoirs
            "TNK-01": {
                "id": "TNK-01",
                "name": "Intake Raw Water Reservoir",
                "name_uz": "Suv qabul qilish bosh rezervuari",
                "name_ru": "Главный приемный резервуар сырой воды",
                "device_type": "reservoir",
                "zone": "Intake-Source",
                "status": "online",
                "current_value": 78.5,  # Level %
                "target_value": 80.0,
                "unit": "%",
                "min_threshold": 25.0,
                "max_threshold": 95.0,
                "capacity_m3": 5000.0,
                "level_percent": 78.5,
                "inflow_m3h": 420.0,
                "outflow_m3h": 415.0,
                "ph": 7.35,
                "turbidity": 0.42,
                "chlorine": 0.45,
                "temperature": 14.2,
                "conductivity": 330.0,
            },
            "TNK-02": {
                "id": "TNK-02",
                "name": "Residential High-Zone Reservoir",
                "name_uz": "Aholi mavzesi yuqori bosimli rezervuari",
                "name_ru": "Резервуар жилого массива высокой зоны",
                "device_type": "reservoir",
                "zone": "DMA-3 Residential",
                "status": "online",
                "current_value": 64.2,
                "target_value": 75.0,
                "unit": "%",
                "min_threshold": 20.0,
                "max_threshold": 92.0,
                "capacity_m3": 2500.0,
                "level_percent": 64.2,
                "inflow_m3h": 140.0,
                "outflow_m3h": 138.0,
                "ph": 7.42,
                "turbidity": 0.38,
                "chlorine": 0.32,
                "temperature": 14.8,
                "conductivity": 335.0,
            },

            # Pumps
            "PUMP-01": {
                "id": "PUMP-01",
                "name": "Main Intake High-Lift Pump #1",
                "name_uz": "1-sonli bosh suv ko'tarish nasosi",
                "name_ru": "Главный насос высокого подъема №1",
                "device_type": "pump",
                "zone": "Intake-Source",
                "status": "online",
                "current_value": 1480.0,  # RPM
                "target_value": 1500.0,
                "unit": "RPM",
                "min_threshold": 500.0,
                "max_threshold": 1600.0,
                "is_running": True,
                "power_kw": 45.2,
                "head_bar": 5.8,
                "vibration_mms": 1.4,
                "fault": None,
            },
            "PUMP-02": {
                "id": "PUMP-02",
                "name": "Intake Standby Pump #2",
                "name_uz": "2-sonli zaxira nasos",
                "name_ru": "Резервный насос водозабора №2",
                "device_type": "pump",
                "zone": "Intake-Source",
                "status": "standby",
                "current_value": 0.0,
                "target_value": 0.0,
                "unit": "RPM",
                "min_threshold": 0.0,
                "max_threshold": 1600.0,
                "is_running": False,
                "power_kw": 0.0,
                "head_bar": 0.0,
                "vibration_mms": 0.0,
                "fault": None,
            },
            "PUMP-03": {
                "id": "PUMP-03",
                "name": "DMA-3 Residential Booster Pump",
                "name_uz": "DMA-3 aholi mavzesi kuchaytiruvchi nasosi",
                "name_ru": "Повысительный насос DMA-3 жилого массива",
                "device_type": "pump",
                "zone": "DMA-3 Residential",
                "status": "online",
                "current_value": 1250.0,
                "target_value": 1300.0,
                "unit": "RPM",
                "min_threshold": 400.0,
                "max_threshold": 1500.0,
                "is_running": True,
                "power_kw": 22.8,
                "head_bar": 3.6,
                "vibration_mms": 1.1,
                "fault": None,
            },

            # Control Valves
            "VLV-01": {
                "id": "VLV-01",
                "name": "Main Distribution Trunk Valve",
                "name_uz": "Bosh magistral taqsimlash klapani",
                "name_ru": "Клапан главной распределительной магистрали",
                "device_type": "valve",
                "zone": "Main-Trunk",
                "status": "online",
                "current_value": 100.0,  # % open
                "target_value": 100.0,
                "unit": "%",
                "min_threshold": 0.0,
                "max_threshold": 100.0,
                "percent_open": 100.0,
                "is_actuating": False,
            },
            "VLV-02": {
                "id": "VLV-02",
                "name": "DMA-2 Industrial District Isolation Valve",
                "name_uz": "DMA-2 sanoat hududi izolyatsiya klapani",
                "name_ru": "Изолирующий клапан промзоны DMA-2",
                "device_type": "valve",
                "zone": "DMA-2 Industrial",
                "status": "online",
                "current_value": 85.0,
                "target_value": 85.0,
                "unit": "%",
                "min_threshold": 0.0,
                "max_threshold": 100.0,
                "percent_open": 85.0,
                "is_actuating": False,
            },
            "VLV-03": {
                "id": "VLV-03",
                "name": "DMA-3 Residential Pressure Reducing Valve (PRV)",
                "name_uz": "DMA-3 aholi mavzesi bosim pasaytiruvchi klapani",
                "name_ru": "Редукционный клапан давления DMA-3 (РКД)",
                "device_type": "valve",
                "zone": "DMA-3 Residential",
                "status": "online",
                "current_value": 70.0,
                "target_value": 70.0,
                "unit": "%",
                "min_threshold": 0.0,
                "max_threshold": 100.0,
                "percent_open": 70.0,
                "is_actuating": False,
            },

            # Flow Meters
            "FM-01": {
                "id": "FM-01",
                "name": "Main Water Intake Ultrasonic Flow Meter",
                "name_uz": "Suv qabul qilish bosh ultratovushli sarf o'lchagich",
                "name_ru": "Главный ультразвуковой расходомер водозабора",
                "device_type": "flow_meter",
                "zone": "Intake-Source",
                "status": "online",
                "current_value": 418.5,  # m3/h
                "target_value": 420.0,
                "unit": "m³/h",
                "min_threshold": 50.0,
                "max_threshold": 650.0,
                "flow_rate": 418.5,
                "total_volume": 142580.0,
                "battery_level": 98.0,
                "signal_strength": -62.0,
            },
            "FM-02": {
                "id": "FM-02",
                "name": "DMA-1 City Center District Flow Meter",
                "name_uz": "DMA-1 shahar markazi sarf o'lchagich",
                "name_ru": "Расходомер центрального района DMA-1",
                "device_type": "flow_meter",
                "zone": "DMA-1 Center",
                "status": "online",
                "current_value": 152.0,
                "target_value": 150.0,
                "unit": "m³/h",
                "min_threshold": 20.0,
                "max_threshold": 250.0,
                "flow_rate": 152.0,
                "total_volume": 58240.0,
                "battery_level": 94.0,
                "signal_strength": -68.0,
            },
            "FM-03": {
                "id": "FM-03",
                "name": "DMA-2 Industrial District Flow Meter",
                "name_uz": "DMA-2 sanoat hududi sarf o'lchagich",
                "name_ru": "Расходомер промышленного сектора DMA-2",
                "device_type": "flow_meter",
                "zone": "DMA-2 Industrial",
                "status": "online",
                "current_value": 124.5,
                "target_value": 125.0,
                "unit": "m³/h",
                "min_threshold": 10.0,
                "max_threshold": 220.0,
                "flow_rate": 124.5,
                "total_volume": 44120.0,
                "battery_level": 100.0,
                "signal_strength": -58.0,
            },
            "FM-04": {
                "id": "FM-04",
                "name": "DMA-3 Residential District Flow Meter",
                "name_uz": "DMA-3 aholi mavzesi sarf o'lchagich",
                "name_ru": "Расходомер жилого массива DMA-3",
                "device_type": "flow_meter",
                "zone": "DMA-3 Residential",
                "status": "online",
                "current_value": 136.2,
                "target_value": 135.0,
                "unit": "m³/h",
                "min_threshold": 15.0,
                "max_threshold": 240.0,
                "flow_rate": 136.2,
                "total_volume": 49810.0,
                "battery_level": 91.0,
                "signal_strength": -72.0,
            },

            # Pressure Sensors
            "PS-01": {
                "id": "PS-01",
                "name": "Main Transmission Pipeline Pressure Sensor",
                "name_uz": "Bosh uzatish quvuri bosim datchigi",
                "name_ru": "Датчик давления магистрального трубопровода",
                "device_type": "pressure_sensor",
                "zone": "Main-Trunk",
                "status": "online",
                "current_value": 5.42,  # bar
                "target_value": 5.5,
                "unit": "bar",
                "min_threshold": 3.0,
                "max_threshold": 7.5,
                "pressure": 5.42,
                "battery_level": 97.0,
                "signal_strength": -64.0,
            },
            "PS-02": {
                "id": "PS-02",
                "name": "DMA-1 Center Distribution Pressure Sensor",
                "name_uz": "DMA-1 markaz taqsimlash bosim datchigi",
                "name_ru": "Датчик давления распределения DMA-1",
                "device_type": "pressure_sensor",
                "zone": "DMA-1 Center",
                "status": "online",
                "current_value": 4.15,
                "target_value": 4.2,
                "unit": "bar",
                "min_threshold": 2.2,
                "max_threshold": 6.0,
                "pressure": 4.15,
                "battery_level": 95.0,
                "signal_strength": -69.0,
            },
            "PS-03": {
                "id": "PS-03",
                "name": "DMA-2 Industrial Feeder Pressure Sensor",
                "name_uz": "DMA-2 sanoat tarmog'i bosim datchigi",
                "name_ru": "Датчик давления фидера промзоны DMA-2",
                "device_type": "pressure_sensor",
                "zone": "DMA-2 Industrial",
                "status": "online",
                "current_value": 4.60,
                "target_value": 4.6,
                "unit": "bar",
                "min_threshold": 2.5,
                "max_threshold": 6.5,
                "pressure": 4.60,
                "battery_level": 99.0,
                "signal_strength": -60.0,
            },
            "PS-04": {
                "id": "PS-04",
                "name": "DMA-3 Residential High-End Pressure Sensor",
                "name_uz": "DMA-3 aholi mavzesi oxirgi nuqta bosim datchigi",
                "name_ru": "Концевой датчик давления жилого массива DMA-3",
                "device_type": "pressure_sensor",
                "zone": "DMA-3 Residential",
                "status": "online",
                "current_value": 3.75,
                "target_value": 3.8,
                "unit": "bar",
                "min_threshold": 2.0,
                "max_threshold": 5.5,
                "pressure": 3.75,
                "battery_level": 89.0,
                "signal_strength": -75.0,
            },

            # Water Quality Multi-Parameter Analyzers
            "WQ-01": {
                "id": "WQ-01",
                "name": "Clean Water Station Water Quality Multi-Analyzer",
                "name_uz": "Toza suv stansiyasi suv sifati ko'p parametrli analizatori",
                "name_ru": "Мультианализатор качества воды станции водоочистки",
                "device_type": "quality_sensor",
                "zone": "Intake-Source",
                "status": "online",
                "current_value": 0.42,  # Turbidity NTU
                "target_value": 0.40,
                "unit": "NTU",
                "min_threshold": 0.0,
                "max_threshold": 1.5,
                "ph": 7.35,
                "turbidity": 0.42,
                "chlorine": 0.45,
                "temperature": 14.2,
                "conductivity": 330.0,
                "battery_level": 100.0,
                "signal_strength": -55.0,
            },
            "WQ-02": {
                "id": "WQ-02",
                "name": "DMA-3 Residential End-of-Line Quality Node",
                "name_uz": "DMA-3 tarmoq oxiridagi suv sifati datchigi",
                "name_ru": "Концевой анализатор качества воды района DMA-3",
                "device_type": "quality_sensor",
                "zone": "DMA-3 Residential",
                "status": "online",
                "current_value": 0.38,
                "target_value": 0.35,
                "unit": "NTU",
                "min_threshold": 0.0,
                "max_threshold": 1.5,
                "ph": 7.42,
                "turbidity": 0.38,
                "chlorine": 0.31,
                "temperature": 15.1,
                "conductivity": 338.0,
                "battery_level": 92.0,
                "signal_strength": -70.0,
            }
        }

    def _get_diurnal_factor(self, hour: float) -> float:
        """
        Calculates municipal diurnal demand curve factor based on time of day.
        Standard double-peak curve (morning peak + evening peak).
        """
        # Range 0.0 to 24.0
        h = hour % 24.0
        # Fourier approximation of municipal water demand
        base = 0.95
        # Morning peak around 8:00
        m_peak = 0.50 * math.exp(-0.5 * ((h - 8.2) / 1.5) ** 2)
        # Evening peak around 19:30
        e_peak = 0.65 * math.exp(-0.5 * ((h - 19.5) / 1.8) ** 2)
        # Night minimum around 03:00
        night_dip = -0.55 * math.exp(-0.5 * ((h - 3.0) / 2.2) ** 2)

        factor = base + m_peak + e_peak + night_dip
        return max(0.30, min(1.85, factor))

    def inject_anomaly(self, anomaly_type: str, target_id: str, intensity: float = 1.0, duration_seconds: int = 60):
        """Injects a physical anomaly into the virtual sensor engine."""
        expire_tick = self.current_tick + int(duration_seconds / max(0.1, self.tick_interval))
        self.active_anomalies[target_id] = {
            "type": anomaly_type,
            "target_id": target_id,
            "intensity": intensity,
            "expire_tick": expire_tick,
            "started_at": utc_now_iso(),
            "duration_seconds": duration_seconds
        }
        logger.warning(f"VSE: Injected anomaly '{anomaly_type}' on target '{target_id}', intensity={intensity}")

    def clear_anomaly(self, target_id: str):
        if target_id in self.active_anomalies:
            del self.active_anomalies[target_id]
            logger.info(f"VSE: Cleared anomaly on target '{target_id}'")

    def clear_all_anomalies(self):
        self.active_anomalies.clear()
        self.active_scenario = None
        logger.info("VSE: Cleared all active anomalies and scenarios.")

    def set_device_control(self, device_id: str, action: str, value: Optional[float] = None) -> Dict[str, Any]:
        """Handles operator SCADA commands (valve actuations, pump start/stop)."""
        if device_id not in self.devices_state:
            raise ValueError(f"Device '{device_id}' not found in VSE.")

        dev = self.devices_state[device_id]
        if dev["device_type"] == "valve":
            if action in ("open", "100"):
                dev["target_value"] = 100.0
                dev["percent_open"] = 100.0
                dev["current_value"] = 100.0
            elif action in ("close", "0"):
                dev["target_value"] = 0.0
                dev["percent_open"] = 0.0
                dev["current_value"] = 0.0
            elif action == "throttle" and value is not None:
                clamped = max(0.0, min(100.0, float(value)))
                dev["target_value"] = clamped
                dev["percent_open"] = clamped
                dev["current_value"] = clamped
            dev["status"] = "online" if dev["percent_open"] > 0 else "standby"

        elif dev["device_type"] == "pump":
            if action in ("start", "run"):
                dev["is_running"] = True
                dev["target_value"] = float(value) if value is not None else 1450.0
                dev["current_value"] = dev["target_value"]
                dev["status"] = "online"
            elif action in ("stop", "halt"):
                dev["is_running"] = False
                dev["target_value"] = 0.0
                dev["current_value"] = 0.0
                dev["status"] = "standby"
                dev["power_kw"] = 0.0
                dev["head_bar"] = 0.0

        elif dev["device_type"] in ("flow_meter", "pressure_sensor"):
            if action == "calibrate":
                dev["status"] = "online"
                self.clear_anomaly(device_id)

        return dev

    def step_physics_simulation(self):
        """
        One discrete physics calculation tick.
        Calculates pressures, flow balances, reservoir storage changes,
        and water quality propagation.
        """
        self.current_tick += 1
        # Advance simulated clock (1 tick = 1 simulated minute or based on multiplier)
        time_step_hours = (self.tick_interval / 3600.0) * self.speed_multiplier * 60.0  # 1 min sim per real sec
        self.simulated_hour = (self.simulated_hour + time_step_hours) % 24.0

        demand_factor = self._get_diurnal_factor(self.simulated_hour)

        # Step virtual water meters in synchronization
        if hasattr(self, "meter_engine") and self.meter_engine:
            self.meter_engine.step(seconds=self.tick_interval * self.speed_multiplier)

        # Expire old anomalies
        expired_keys = [k for k, v in self.active_anomalies.items() if self.current_tick >= v["expire_tick"]]
        for k in expired_keys:
            del self.active_anomalies[k]

        # 1. Pump Operations
        p1 = self.devices_state["PUMP-01"]
        p2 = self.devices_state["PUMP-02"]
        p3 = self.devices_state["PUMP-03"]

        # Check pump anomalies
        p1_fault = "PUMP-01" in self.active_anomalies
        if p1_fault:
            p1["is_running"] = False
            p1["status"] = "fault"
            p1["current_value"] = 0.0
            p1["power_kw"] = 0.0
            p1["head_bar"] = 0.0
        else:
            if p1["is_running"]:
                noise_rpm = random.gauss(0, 5)
                p1["current_value"] = max(0.0, round(p1["target_value"] + noise_rpm, 1))
                p1["head_bar"] = round(5.8 * (p1["current_value"] / 1500.0) ** 2, 2)
                p1["power_kw"] = round(45.0 * (p1["current_value"] / 1500.0) ** 2.7, 1)
                p1["status"] = "online"

        if p2["is_running"]:
            noise_rpm = random.gauss(0, 5)
            p2["current_value"] = max(0.0, round(p2["target_value"] + noise_rpm, 1))
            p2["head_bar"] = round(5.8 * (p2["current_value"] / 1500.0) ** 2, 2)
            p2["power_kw"] = round(45.0 * (p2["current_value"] / 1500.0) ** 2.7, 1)
            p2["status"] = "online"

        # 2. Valves
        v1 = self.devices_state["VLV-01"]
        v2 = self.devices_state["VLV-02"]
        v3 = self.devices_state["VLV-03"]

        # Check valve anomalies
        if "VLV-02" in self.active_anomalies and self.active_anomalies["VLV-02"]["type"] == "valve_jam":
            v2["percent_open"] = 5.0
            v2["current_value"] = 5.0
            v2["status"] = "fault"

        # 3. Main Pipe Flow & Pressure
        v1_factor = (v1["percent_open"] / 100.0)
        v2_factor = (v2["percent_open"] / 100.0)
        v3_factor = (v3["percent_open"] / 100.0)

        total_pump_head = max(p1["head_bar"] if p1["is_running"] else 0.0,
                              p2["head_bar"] if p2["is_running"] else 0.0)
        if total_pump_head == 0.0:
            total_pump_head = 0.5  # residual gravity head

        # Base nominal demands for districts
        dma1_demand = 150.0 * demand_factor * v1_factor
        dma2_demand = 125.0 * demand_factor * v2_factor
        dma3_demand = 135.0 * demand_factor * v3_factor

        # Anomaly adjustments: Pipe Bursts
        burst_in_dma2 = "FM-03" in self.active_anomalies or "PS-03" in self.active_anomalies or "VLV-02" in self.active_anomalies
        burst_flow_loss = 0.0
        if burst_in_dma2:
            burst_flow_loss = 75.0 * self.active_anomalies.get("FM-03", self.active_anomalies.get("PS-03", {})).get("intensity", 1.0)
            dma2_demand += burst_flow_loss

        # Total inflow required
        total_flow = (dma1_demand + dma2_demand + dma3_demand)

        # Flow Meter 01 (Main Intake)
        fm1 = self.devices_state["FM-01"]
        fm1_noise = random.gauss(0, 1.2)
        fm1["flow_rate"] = round(max(0.0, total_flow + fm1_noise), 2)
        fm1["current_value"] = fm1["flow_rate"]
        # Increment volume (flow * dt)
        vol_increment = (fm1["flow_rate"] / 3600.0) * self.tick_interval * self.speed_multiplier
        fm1["total_volume"] = round(fm1["total_volume"] + vol_increment, 2)

        # Pressure Sensor 01 (Main Trunk)
        ps1 = self.devices_state["PS-01"]
        # Bernoulli pressure drop with flow squared
        friction_loss = 0.000004 * (fm1["flow_rate"] ** 2)
        main_pressure = max(0.2, total_pump_head - friction_loss)
        if burst_in_dma2:
            main_pressure = max(0.5, main_pressure - 1.2)
        ps1["pressure"] = round(main_pressure + random.gauss(0, 0.03), 2)
        ps1["current_value"] = ps1["pressure"]

        # DMA 1 (Center)
        fm2 = self.devices_state["FM-02"]
        ps2 = self.devices_state["PS-02"]
        fm2["flow_rate"] = round(max(0.0, dma1_demand + random.gauss(0, 0.6)), 2)
        fm2["current_value"] = fm2["flow_rate"]
        fm2["total_volume"] = round(fm2["total_volume"] + (fm2["flow_rate"] / 3600.0) * self.tick_interval, 2)
        ps2["pressure"] = round(max(0.1, ps1["pressure"] - 0.9 * (fm2["flow_rate"] / 150.0) ** 1.8 + random.gauss(0, 0.02)), 2)
        ps2["current_value"] = ps2["pressure"]

        # DMA 2 (Industrial)
        fm3 = self.devices_state["FM-03"]
        ps3 = self.devices_state["PS-03"]
        fm3["flow_rate"] = round(max(0.0, dma2_demand + random.gauss(0, 0.8)), 2)
        fm3["current_value"] = fm3["flow_rate"]
        fm3["total_volume"] = round(fm3["total_volume"] + (fm3["flow_rate"] / 3600.0) * self.tick_interval, 2)
        # In a burst, pressure drops severely
        if burst_in_dma2:
            ps3["pressure"] = round(max(0.4, 1.8 - (burst_flow_loss / 60.0) + random.gauss(0, 0.04)), 2)
            ps3["status"] = "fault"
            fm3["status"] = "warning"
        else:
            ps3["pressure"] = round(max(0.2, (ps1["pressure"] - 0.6) * v2_factor + random.gauss(0, 0.02)), 2)
            ps3["status"] = "online"
            fm3["status"] = "online"
        ps3["current_value"] = ps3["pressure"]

        # DMA 3 (Residential + Tank TNK-02 + Booster PUMP-03)
        fm4 = self.devices_state["FM-04"]
        ps4 = self.devices_state["PS-04"]
        tnk2 = self.devices_state["TNK-02"]

        # P3 Booster dynamic
        if p3["is_running"]:
            p3["current_value"] = round(p3["target_value"] + random.gauss(0, 4), 1)
            p3["head_bar"] = round(3.6 * (p3["current_value"] / 1300.0) ** 2, 2)
            p3["power_kw"] = round(22.0 * (p3["current_value"] / 1300.0) ** 2.5, 1)
        else:
            p3["current_value"] = 0.0
            p3["head_bar"] = 0.0
            p3["power_kw"] = 0.0

        fm4["flow_rate"] = round(max(0.0, dma3_demand + random.gauss(0, 0.5)), 2)
        fm4["current_value"] = fm4["flow_rate"]
        fm4["total_volume"] = round(fm4["total_volume"] + (fm4["flow_rate"] / 3600.0) * self.tick_interval, 2)

        # Tank 2 level delta
        tnk2["inflow_m3h"] = fm4["flow_rate"]
        tnk2["outflow_m3h"] = round(135.0 * demand_factor, 2)
        level_change_pct = ((tnk2["inflow_m3h"] - tnk2["outflow_m3h"]) / tnk2["capacity_m3"]) * (self.tick_interval / 3600.0) * 100.0 * 60.0
        tnk2["level_percent"] = round(max(5.0, min(100.0, tnk2["level_percent"] + level_change_pct)), 2)
        tnk2["current_value"] = tnk2["level_percent"]

        # Residential endpoint pressure
        tank_head = (tnk2["level_percent"] / 100.0) * 1.5
        ps4["pressure"] = round(max(0.2, (ps1["pressure"] * 0.5) + tank_head + (p3["head_bar"] * 0.6) + random.gauss(0, 0.02)), 2)
        ps4["current_value"] = ps4["pressure"]

        # Intake Reservoir (TNK-01)
        tnk1 = self.devices_state["TNK-01"]
        tnk1["outflow_m3h"] = fm1["flow_rate"]
        # Raw intake inflow auto-regulates around 420 m3/h
        raw_inflow = 420.0 + (80.0 - tnk1["level_percent"]) * 2.5
        tnk1["inflow_m3h"] = round(max(0.0, raw_inflow), 2)
        tnk1_change_pct = ((tnk1["inflow_m3h"] - tnk1["outflow_m3h"]) / tnk1["capacity_m3"]) * (self.tick_interval / 3600.0) * 100.0 * 60.0
        tnk1["level_percent"] = round(max(2.0, min(100.0, tnk1["level_percent"] + tnk1_change_pct)), 2)
        tnk1["current_value"] = tnk1["level_percent"]

        # 4. Water Quality Simulation
        wq1 = self.devices_state["WQ-01"]
        wq2 = self.devices_state["WQ-02"]

        is_contaminated = "WQ-01" in self.active_anomalies or "TNK-01" in self.active_anomalies
        if is_contaminated:
            wq1["turbidity"] = round(4.8 + random.gauss(0, 0.2), 2)
            wq1["chlorine"] = round(0.08 + random.gauss(0, 0.02), 2)
            wq1["ph"] = round(8.65 + random.gauss(0, 0.05), 2)
            wq1["status"] = "fault"
            wq1["current_value"] = wq1["turbidity"]

            # Contamination reaches DMA-3 after latency
            wq2["turbidity"] = round(3.2 + random.gauss(0, 0.15), 2)
            wq2["chlorine"] = round(0.12 + random.gauss(0, 0.02), 2)
            wq2["ph"] = round(8.40 + random.gauss(0, 0.04), 2)
            wq2["status"] = "warning"
            wq2["current_value"] = wq2["turbidity"]
        else:
            wq1["turbidity"] = round(max(0.1, 0.42 + random.gauss(0, 0.03)), 2)
            wq1["chlorine"] = round(max(0.2, 0.45 + random.gauss(0, 0.02)), 2)
            wq1["ph"] = round(7.35 + random.gauss(0, 0.02), 2)
            wq1["temperature"] = round(14.2 + math.sin(self.simulated_hour / 24.0 * 2 * math.pi) * 1.5, 1)
            wq1["conductivity"] = round(330.0 + random.gauss(0, 2.0), 1)
            wq1["status"] = "online"
            wq1["current_value"] = wq1["turbidity"]

            # Chlorine decay along pipeline
            wq2["turbidity"] = round(max(0.1, 0.38 + random.gauss(0, 0.02)), 2)
            wq2["chlorine"] = round(max(0.1, 0.32 + random.gauss(0, 0.02)), 2)
            wq2["ph"] = round(7.42 + random.gauss(0, 0.02), 2)
            wq2["temperature"] = round(14.8 + math.sin((self.simulated_hour - 1) / 24.0 * 2 * math.pi) * 1.6, 1)
            wq2["conductivity"] = round(335.0 + random.gauss(0, 2.0), 1)
            wq2["status"] = "online"
            wq2["current_value"] = wq2["turbidity"]

        # Cache recent snapshot for telemetry queries
        now_str = utc_now_iso()
        for dev_id, state in self.devices_state.items():
            if dev_id not in self.recent_telemetry_cache:
                self.recent_telemetry_cache[dev_id] = []
            
            entry = {
                "timestamp": now_str,
                "value": state["current_value"],
                "unit": state["unit"],
                "status": state["status"]
            }
            if "pressure" in state:
                entry["pressure"] = state["pressure"]
            if "flow_rate" in state:
                entry["flow_rate"] = state["flow_rate"]
            if "ph" in state:
                entry["ph"] = state["ph"]
                entry["turbidity"] = state["turbidity"]
                entry["chlorine"] = state["chlorine"]

            self.recent_telemetry_cache[dev_id].append(entry)
            if len(self.recent_telemetry_cache[dev_id]) > 60:
                self.recent_telemetry_cache[dev_id].pop(0)

    def get_district_water_balance(self) -> Dict[str, Any]:
        """Calculates real-time District Metering Area (DMA) water balance & Non-Revenue Water (NRW)."""
        fm1 = self.devices_state.get("FM-01", {})
        fm2 = self.devices_state.get("FM-02", {})
        fm3 = self.devices_state.get("FM-03", {})
        fm4 = self.devices_state.get("FM-04", {})

        inflow = fm1.get("flow_rate", 0.0)
        outflow = (fm2.get("flow_rate", 0.0) + fm3.get("flow_rate", 0.0) + fm4.get("flow_rate", 0.0))
        net_storage_change = (self.devices_state.get("TNK-02", {}).get("inflow_m3h", 0.0) -
                              self.devices_state.get("TNK-02", {}).get("outflow_m3h", 0.0))

        estimated_loss = max(0.0, inflow - outflow - net_storage_change)
        loss_pct = (estimated_loss / inflow * 100.0) if inflow > 0 else 0.0

        pressures = [
            self.devices_state.get("PS-01", {}).get("pressure", 0.0),
            self.devices_state.get("PS-02", {}).get("pressure", 0.0),
            self.devices_state.get("PS-03", {}).get("pressure", 0.0),
            self.devices_state.get("PS-04", {}).get("pressure", 0.0),
        ]
        avg_pressure = sum(pressures) / len(pressures) if pressures else 0.0

        return {
            "total_inflow_m3h": round(inflow, 2),
            "total_outflow_m3h": round(outflow, 2),
            "net_storage_change_m3h": round(net_storage_change, 2),
            "estimated_loss_m3h": round(estimated_loss, 2),
            "loss_percentage": round(loss_pct, 2),
            "average_system_pressure_bar": round(avg_pressure, 2),
            "active_meters_count": len([d for d in self.devices_state.values() if d["status"] == "online"]),
            "active_anomalies_count": len(self.active_anomalies),
            "simulated_time": f"{int(self.simulated_hour):02d}:{int((self.simulated_hour % 1) * 60):02d}"
        }

    def get_all_devices(self) -> List[Dict[str, Any]]:
        return list(self.devices_state.values())

    def get_device(self, device_id: str) -> Optional[Dict[str, Any]]:
        return self.devices_state.get(device_id)

    async def run_loop(self):
        """Asynchronous execution loop for the Virtual Sensor Engine."""
        logger.info("Virtual Sensor Engine loop started.")
        self.is_running = True
        while self.is_running:
            try:
                if not self.is_paused:
                    self.step_physics_simulation()
                    # Trigger listeners
                    for listener in self.telemetry_listeners:
                        try:
                            if asyncio.iscoroutinefunction(listener):
                                await listener(self.devices_state)
                            else:
                                listener(self.devices_state)
                        except Exception as e:
                            logger.error(f"Error in telemetry listener: {e}")

                sleep_time = max(0.05, self.tick_interval / max(0.1, self.speed_multiplier))
                await asyncio.sleep(sleep_time)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in VSE loop: {e}", exc_info=True)
                await asyncio.sleep(1.0)
        self.is_running = False
        logger.info("Virtual Sensor Engine loop terminated.")

    def start(self):
        if not self.is_running:
            self.is_running = True
            self.is_paused = False
            self._task = asyncio.create_task(self.run_loop())

    def stop(self):
        self.is_running = False
        if self._task and not self._task.done():
            self._task.cancel()

    def pause(self):
        self.is_paused = True
        if hasattr(self, "meter_engine") and self.meter_engine:
            self.meter_engine.pause()

    def resume(self):
        self.is_paused = False
        if hasattr(self, "meter_engine") and self.meter_engine:
            self.meter_engine.resume()

    def set_speed(self, multiplier: float):
        self.speed_multiplier = max(0.1, min(10.0, float(multiplier)))
        if hasattr(self, "meter_engine") and self.meter_engine:
            self.meter_engine.set_speed(self.speed_multiplier)


# ==============================================================================
# NETWATER Virtual Water Sensor Engine (Software-based Smart Water Meters)
# STRICTLY NO HARDWARE - Pure Software Simulation Engine
# ==============================================================================

class VirtualWaterMeter:
    """
    Virtual Smart Water Meter for NETWATER.
    STRICTLY SOFTWARE-BASED (NO PHYSICAL HARDWARE REQUIRED).

    Simulates:
    - Water flow rate in liters per minute (L/min)
    - Total water volume in liters (L)
    - Water consumption in cubic meters (m³ = liters / 1000.0)
    - Simulated hydraulic pressure (bar)
    - Meter status (normal, continuous_flow, sudden_increase, pipe_leakage, pressure_drop, meter_failure)
    - Timestamp (UTC ISO 8601)
    - Sensor communication status (online, offline, degraded)
    - Battery percentage (0-100%) and Signal RSSI (-30 to -120 dBm)
    - Clearly identified simulated / virtual metadata
    """

    def __init__(
        self,
        meter_id: str,
        meter_number: Optional[str] = None,
        initial_reading_m3: float = 0.0,
        nominal_pressure_bar: float = 3.5,
        building_id: Optional[str] = None,
        apartment_id: Optional[int] = None,
        subscriber_id: Optional[str] = None,
        capacity_factor: float = 1.0,
    ):
        self.meter_id = meter_id
        self.meter_number = meter_number or f"VWM-{meter_id}"
        self.building_id = building_id
        self.apartment_id = apartment_id
        self.subscriber_id = subscriber_id
        self.capacity_factor = max(0.2, min(5.0, float(capacity_factor)))
        self.nominal_pressure_bar = float(nominal_pressure_bar)

        # Cumulative volume state
        self.consumption_m3 = round(float(initial_reading_m3), 4)
        self.total_volume_liters = round(self.consumption_m3 * 1000.0, 3)
        self.pulse_count = int(self.total_volume_liters)

        # Dynamic physical state
        self.flow_rate_lpm = 0.0
        self.pressure_bar = self.nominal_pressure_bar
        self.meter_status = "normal"
        self.communication_status = "online"
        self.battery_level = 100.0
        self.signal_rssi = -65.0
        self.timestamp = datetime.now(timezone.utc)

        # Scenario controls
        self.active_scenario = "normal"
        self.scenario_intensity = 1.0

        # Virtual Identification Flags (STRICTLY NO HARDWARE)
        self.is_virtual = True
        self.is_simulated = True
        self.hardware_present = False
        self.sensor_type = "virtual_water_meter"
        self.simulation_notice = "SIMULATED SENSOR - STRICTLY NO HARDWARE"

    @staticmethod
    def get_diurnal_period(hour: float) -> str:
        """
        Classifies current time-of-day into diurnal consumption phase:
        - 'morning': 06:00 - 09:30 (sharp morning peak: showers, kitchen, morning routine)
        - 'daytime': 09:30 - 17:30 (moderate steady demand: laundry, light daytime usage)
        - 'evening': 17:30 - 22:30 (secondary evening peak: cooking, family dining, evening baths)
        - 'nighttime': 22:30 - 06:00 (low base trickle or near zero standby)
        """
        h = hour % 24.0
        if 6.0 <= h < 9.5:
            return "morning"
        elif 9.5 <= h < 17.5:
            return "daytime"
        elif 17.5 <= h < 22.5:
            return "evening"
        else:
            return "nighttime"

    def get_base_flow_rate_lpm(self, hour: float, prng: Optional[random.Random] = None) -> float:
        """
        Derives realistic base flow rate in L/min based on the diurnal consumption cycle.
        """
        rng = prng if prng is not None else random
        h = hour % 24.0
        period = self.get_diurnal_period(h)

        if period == "morning":
            # Sharp morning peak centered at 07:45 (7.75) with peak ~13.5 L/min
            center = 7.75
            width = 1.0
            peak_height = 13.5
            bell = math.exp(-0.5 * ((h - center) / width) ** 2)
            base = 8.0 + (peak_height - 8.0) * bell
            noise = rng.uniform(-0.6, 0.6)
            flow = max(0.0, base + noise)
        elif period == "daytime":
            # Moderate steady demand
            base = 3.6
            noise = rng.uniform(-0.8, 0.8)
            flow = max(0.2, base + noise)
        elif period == "evening":
            # Secondary evening peak centered at 19:30 (19.5) with peak ~11.5 L/min
            center = 19.5
            width = 1.3
            peak_height = 11.5
            bell = math.exp(-0.5 * ((h - center) / width) ** 2)
            base = 7.0 + (peak_height - 7.0) * bell
            noise = rng.uniform(-0.6, 0.6)
            flow = max(0.0, base + noise)
        else:  # nighttime
            # Low base trickle / near zero (mostly 0, occasional 0.05-0.30 L/min trickle)
            trickle_dice = rng.random()
            if trickle_dice > 0.85:
                flow = rng.uniform(0.05, 0.30)
            else:
                flow = 0.0

        return round(flow * self.capacity_factor, 2)

    def set_scenario(self, scenario: str, intensity: float = 1.0):
        """Sets active simulation scenario for this virtual water meter."""
        valid_scenarios = (
            "normal",
            "continuous_flow",
            "sudden_increase",
            "pipe_leakage",
            "pressure_drop",
            "meter_failure"
        )
        if scenario not in valid_scenarios:
            raise ValueError(f"Invalid scenario '{scenario}'. Supported scenarios: {valid_scenarios}")
        self.active_scenario = scenario
        self.scenario_intensity = max(0.1, min(10.0, float(intensity)))
        self.meter_status = scenario
        if scenario == "meter_failure":
            self.communication_status = "offline"
            self.signal_rssi = -120.0
            self.flow_rate_lpm = 0.0
            self.pressure_bar = 0.0
        else:
            if self.communication_status == "offline":
                self.communication_status = "online"
                self.signal_rssi = -65.0

    def reset_scenario(self):
        """Resets meter scenario back to normal operation."""
        self.active_scenario = "normal"
        self.scenario_intensity = 1.0
        self.meter_status = "normal"
        self.communication_status = "online"
        self.signal_rssi = -65.0

    def step(
        self,
        elapsed_seconds: float,
        current_hour: float,
        prng: Optional[random.Random] = None,
        current_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Advances meter simulation by elapsed_seconds.
        Calculates flow rate, pressure, volume accumulation, and updates status.
        """
        rng = prng if prng is not None else random
        if current_time:
            self.timestamp = current_time
        else:
            self.timestamp = datetime.now(timezone.utc)

        base_flow = self.get_base_flow_rate_lpm(current_hour, rng)
        scenario = self.active_scenario
        intensity = self.scenario_intensity

        if scenario == "continuous_flow":
            # Continuous water flow (e.g. running tap, stuck valve) 24/7 without night cessation
            continuous_flow_rate = 9.5 * intensity
            self.flow_rate_lpm = max(base_flow, continuous_flow_rate) + rng.uniform(-0.3, 0.3)
            self.flow_rate_lpm = round(max(1.0, self.flow_rate_lpm), 2)
            self.meter_status = "continuous_flow"
            self.communication_status = "online"
            friction = self.flow_rate_lpm * 0.015
            self.pressure_bar = round(max(1.0, self.nominal_pressure_bar - friction + rng.uniform(-0.02, 0.02)), 2)

        elif scenario == "sudden_increase":
            # Sudden consumption surge (e.g. major burst, pool filling, sudden peak)
            surge = 30.0 * intensity
            self.flow_rate_lpm = round(base_flow + surge + rng.uniform(-1.0, 1.0), 2)
            self.meter_status = "sudden_increase"
            self.communication_status = "online"
            pressure_loss = min(2.2, 0.9 + (self.flow_rate_lpm * 0.022))
            self.pressure_bar = round(max(0.8, self.nominal_pressure_bar - pressure_loss + rng.uniform(-0.03, 0.03)), 2)

        elif scenario == "pipe_leakage":
            # Persistent baseline leakage flow added continuously (does not stop at night)
            leak_rate = 4.2 * intensity
            self.flow_rate_lpm = round(base_flow + leak_rate + rng.uniform(-0.2, 0.2), 2)
            self.meter_status = "pipe_leakage"
            self.communication_status = "online"
            leak_drop = 0.65 * intensity
            self.pressure_bar = round(max(1.2, self.nominal_pressure_bar - leak_drop + rng.uniform(-0.02, 0.02)), 2)

        elif scenario == "pressure_drop":
            # Severe hydraulic supply pressure drop
            self.pressure_bar = round(max(0.3, 0.85 / intensity + rng.uniform(-0.03, 0.03)), 2)
            # Throttled flow rate as function of remaining pressure head: Q proportional to sqrt(P/P0)
            throttle = math.sqrt(max(0.04, self.pressure_bar / self.nominal_pressure_bar))
            self.flow_rate_lpm = round(base_flow * throttle, 2)
            self.meter_status = "pressure_drop"
            self.communication_status = "online"

        elif scenario == "meter_failure":
            # Meter hardware / sensor communication failure
            self.flow_rate_lpm = 0.0
            self.pressure_bar = 0.0
            self.meter_status = "meter_failure"
            self.communication_status = "offline"
            self.signal_rssi = -120.0

        else:  # "normal"
            self.flow_rate_lpm = round(base_flow, 2)
            self.meter_status = "normal"
            self.communication_status = "online"
            friction = self.flow_rate_lpm * 0.012
            self.pressure_bar = round(max(1.5, self.nominal_pressure_bar - friction + rng.uniform(-0.02, 0.02)), 2)

        # Volume accumulation (unless meter is failed)
        if self.meter_status != "meter_failure":
            elapsed_minutes = elapsed_seconds / 60.0
            delta_liters = self.flow_rate_lpm * elapsed_minutes
            self.total_volume_liters = round(self.total_volume_liters + delta_liters, 3)
            self.consumption_m3 = round(self.total_volume_liters / 1000.0, 4)
            self.pulse_count = int(self.total_volume_liters)
            self.battery_level = max(5.0, round(self.battery_level - (0.000005 * elapsed_minutes), 4))
            if self.communication_status == "online":
                self.signal_rssi = round(-65.0 + rng.uniform(-2.5, 2.5), 1)

        return self.get_reading()

    def get_reading(self) -> Dict[str, Any]:
        """Returns standard simulated telemetry dict with explicit virtual labeling."""
        h = (self.timestamp.hour + self.timestamp.minute / 60.0) if hasattr(self.timestamp, "hour") else 8.0
        ts_str = self.timestamp.isoformat() if hasattr(self.timestamp, "isoformat") else str(self.timestamp)
        return {
            "meter_id": self.meter_id,
            "meter_number": self.meter_number,
            "flow_rate_lpm": round(self.flow_rate_lpm, 2),
            "total_volume_liters": round(self.total_volume_liters, 2),
            "consumption_m3": round(self.consumption_m3, 4),
            "pressure_bar": round(self.pressure_bar, 2),
            "meter_status": self.meter_status,
            "communication_status": self.communication_status,
            "timestamp": ts_str,
            "battery_level": round(self.battery_level, 1),
            "signal_rssi": round(self.signal_rssi, 1),
            "pulse_count": self.pulse_count,
            "diurnal_period": self.get_diurnal_period(h),
            "active_scenario": self.active_scenario,
            "is_virtual": True,
            "is_simulated": True,
            "hardware_present": False,
            "sensor_type": self.sensor_type,
            "simulation_notice": self.simulation_notice,
        }

    def to_dict(self) -> Dict[str, Any]:
        return self.get_reading()


class VirtualWaterMeterEngine:
    """
    Virtual Water Meter Engine for NETWATER.
    STRICTLY SOFTWARE-BASED (NO PHYSICAL HARDWARE REQUIRED).
    Manages all virtual water meters, simulation ticks, scenarios, determinism, and SQLite persistence.
    """

    def __init__(self):
        self.meters: Dict[str, VirtualWaterMeter] = {}
        self.is_running: bool = False
        self.is_paused: bool = False
        self.speed_multiplier: float = 1.0
        self.simulated_hour: float = 8.0  # Starts at 08:00 AM (morning peak)
        self.current_tick: int = 0
        self.is_deterministic: bool = False
        self.deterministic_seed: int = 42
        self._prng: Optional[random.Random] = None
        self._task: Optional[asyncio.Task] = None
        self._init_default_meters()

    def _init_default_meters(self):
        """Initializes virtual meters for residential building BLD-01 (20 apartments, 5 floors)."""
        for floor in range(1, 6):
            for apt_seq in range(1, 5):
                apt_num = floor * 100 + apt_seq
                meter_id = f"WM-B1-APT{apt_num}"
                meter_num = f"UZB-WM-45{apt_num}"
                initial_m3 = round(15.0 + (floor * 5.0) + (apt_seq * 2.3), 3)
                capacity = 0.85 + (apt_seq * 0.1)
                self.meters[meter_id] = VirtualWaterMeter(
                    meter_id=meter_id,
                    meter_number=meter_num,
                    initial_reading_m3=initial_m3,
                    nominal_pressure_bar=3.5 - (floor * 0.12),
                    building_id="BLD-01",
                    apartment_id=apt_num,
                    capacity_factor=capacity,
                )

    def register_meter(self, meter: VirtualWaterMeter) -> VirtualWaterMeter:
        self.meters[meter.meter_id] = meter
        return meter

    def unregister_meter(self, meter_id: str) -> bool:
        if meter_id in self.meters:
            del self.meters[meter_id]
            return True
        return False

    def get_meter(self, meter_id: str) -> Optional[VirtualWaterMeter]:
        return self.meters.get(meter_id)

    def get_all_meters(self) -> List[Dict[str, Any]]:
        return [m.get_reading() for m in self.meters.values()]

    def set_deterministic(self, seed: int = 42):
        """Activates deterministic simulation with reproducible PRNG seed."""
        self.is_deterministic = True
        self.deterministic_seed = int(seed)
        self._prng = random.Random(self.deterministic_seed)
        logger.info(f"VSE: Deterministic simulation activated with seed {seed}")

    def set_non_deterministic(self):
        """Deactivates deterministic mode, restoring natural stochastic variations."""
        self.is_deterministic = False
        self._prng = None
        logger.info("VSE: Non-deterministic mode activated.")

    def set_speed(self, multiplier: float):
        self.speed_multiplier = max(0.1, min(100.0, float(multiplier)))

    def pause(self):
        self.is_paused = True

    def resume(self):
        self.is_paused = False

    def set_meter_scenario(self, meter_id: str, scenario: str, intensity: float = 1.0):
        if meter_id == "ALL":
            for m in self.meters.values():
                m.set_scenario(scenario, intensity)
        elif meter_id in self.meters:
            self.meters[meter_id].set_scenario(scenario, intensity)
        else:
            raise ValueError(f"Meter '{meter_id}' not found in VirtualWaterMeterEngine.")

    def reset_meter_scenario(self, meter_id: str):
        if meter_id == "ALL":
            self.reset_all_scenarios()
        elif meter_id in self.meters:
            self.meters[meter_id].reset_scenario()
        else:
            raise ValueError(f"Meter '{meter_id}' not found in VirtualWaterMeterEngine.")

    def reset_all_scenarios(self):
        for m in self.meters.values():
            m.reset_scenario()

    def reset_simulation(self):
        """Resets ticks, simulated hour, and PRNG to starting baseline."""
        self.current_tick = 0
        self.simulated_hour = 8.0
        if self.is_deterministic:
            self._prng = random.Random(self.deterministic_seed)
        self.reset_all_scenarios()

    def step(self, seconds: float = 60.0) -> List[Dict[str, Any]]:
        """
        Advances the virtual water meter simulation by given elapsed seconds.
        If paused, advances nothing and returns current snapshot.
        """
        if self.is_paused:
            return [m.get_reading() for m in self.meters.values()]

        effective_seconds = seconds * self.speed_multiplier
        self.simulated_hour = (self.simulated_hour + (effective_seconds / 3600.0)) % 24.0
        self.current_tick += 1

        results = []
        for meter in self.meters.values():
            reading = meter.step(
                elapsed_seconds=effective_seconds,
                current_hour=self.simulated_hour,
                prng=self._prng
            )
            results.append(reading)
        return results

    def sync_from_db(self, db: Optional[Any] = None) -> int:
        """
        Scans SQLite 'water_meters' table and registers any missing meters into the virtual engine.
        """
        from backend.app.database import SessionLocal
        from backend.app.models.water_meter import WaterMeter

        owns_session = False
        if db is None:
            db = SessionLocal()
            owns_session = True

        synced_count = 0
        try:
            db_meters = db.query(WaterMeter).all()
            for m in db_meters:
                if m.id not in self.meters:
                    self.meters[m.id] = VirtualWaterMeter(
                        meter_id=m.id,
                        meter_number=m.meter_number,
                        initial_reading_m3=m.current_reading or 0.0,
                        nominal_pressure_bar=3.5,
                        building_id=m.building_id,
                        apartment_id=m.apartment_id,
                        subscriber_id=m.subscriber_id,
                    )
                    synced_count += 1
                else:
                    vm = self.meters[m.id]
                    vm.building_id = m.building_id
                    vm.apartment_id = m.apartment_id
                    vm.subscriber_id = m.subscriber_id
        finally:
            if owns_session:
                db.close()

        return synced_count

    def persist_to_db(self, db: Optional[Any] = None, meter_ids: Optional[List[str]] = None) -> int:
        """
        Saves virtual water meter readings to SQLite:
        - Inserts rows into 'sensor_readings' table
        - Updates 'current_reading', 'last_reading_at', 'status', 'battery_level' in 'water_meters' table
        """
        from backend.app.database import SessionLocal
        from backend.app.models.water_meter import WaterMeter
        from backend.app.models.reading import SensorReading

        owns_session = False
        if db is None:
            db = SessionLocal()
            owns_session = True

        persisted_count = 0
        now_utc = datetime.now(timezone.utc)
        target_meters = [
            m for m_id, m in self.meters.items()
            if meter_ids is None or m_id in meter_ids
        ]

        try:
            for vm in target_meters:
                # 1. Update or create WaterMeter record in DB
                db_meter = db.query(WaterMeter).filter(WaterMeter.id == vm.meter_id).first()
                if not db_meter:
                    from backend.app.models.building import Building, Apartment
                    from backend.app.models.subscriber import Subscriber

                    bld_id = vm.building_id if (vm.building_id and db.query(Building).filter(Building.id == vm.building_id).first()) else None
                    apt_id = vm.apartment_id if (vm.apartment_id and db.query(Apartment).filter(Apartment.id == vm.apartment_id).first()) else None
                    sub_id = vm.subscriber_id if (vm.subscriber_id and db.query(Subscriber).filter(Subscriber.id == vm.subscriber_id).first()) else None

                    db_meter = WaterMeter(
                        id=vm.meter_id,
                        meter_number=vm.meter_number,
                        meter_type="cold_water",
                        diameter_mm=15,
                        building_id=bld_id,
                        apartment_id=apt_id,
                        subscriber_id=sub_id,
                        initial_reading=0.0,
                        current_reading=vm.consumption_m3,
                        last_reading_at=now_utc,
                        battery_level=vm.battery_level,
                        status="active"
                    )
                    db.add(db_meter)
                    db.flush()
                else:
                    db_meter.current_reading = vm.consumption_m3
                    db_meter.last_reading_at = now_utc
                    db_meter.battery_level = vm.battery_level
                    if vm.meter_status in ("pipe_leakage", "continuous_flow"):
                        db_meter.status = "leak_suspected"
                    elif vm.communication_status == "offline":
                        db_meter.status = "offline"
                    elif vm.meter_status in ("meter_failure", "pressure_drop"):
                        db_meter.status = "fault"
                    else:
                        db_meter.status = "active"

                # 2. Append SensorReading record in SQLite
                reading = SensorReading(
                    meter_id=vm.meter_id,
                    timestamp=now_utc,
                    reading_value=vm.consumption_m3,
                    pulse_count=vm.pulse_count,
                    flow_rate=vm.flow_rate_lpm,
                    pressure=vm.pressure_bar,
                    battery_pct=vm.battery_level,
                    signal_rssi=vm.signal_rssi,
                    status_flags=f"virtual:{vm.meter_status}"
                )
                db.add(reading)
                persisted_count += 1

            db.commit()
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to persist virtual sensor readings to SQLite: {e}")
            raise
        finally:
            if owns_session:
                db.close()

        return persisted_count

    def get_engine_state(self) -> Dict[str, Any]:
        """Returns overall state summary of the virtual meter engine."""
        readings = [m.get_reading() for m in self.meters.values()]
        total_flow = sum(r["flow_rate_lpm"] for r in readings)
        total_vol = sum(r["total_volume_liters"] for r in readings)
        total_m3 = sum(r["consumption_m3"] for r in readings)
        avg_pressure = sum(r["pressure_bar"] for r in readings) / len(readings) if readings else 0.0

        return {
            "meter_count": len(self.meters),
            "is_running": self.is_running,
            "is_paused": self.is_paused,
            "speed_multiplier": self.speed_multiplier,
            "simulated_hour": round(self.simulated_hour, 2),
            "simulated_time_clock": f"{int(self.simulated_hour):02d}:{int((self.simulated_hour % 1) * 60):02d}",
            "current_tick": self.current_tick,
            "is_deterministic": self.is_deterministic,
            "deterministic_seed": self.deterministic_seed,
            "total_flow_rate_lpm": round(total_flow, 2),
            "total_volume_liters": round(total_vol, 2),
            "total_consumption_m3": round(total_m3, 4),
            "average_pressure_bar": round(avg_pressure, 2),
            "online_meters_count": sum(1 for r in readings if r["communication_status"] == "online"),
            "offline_meters_count": sum(1 for r in readings if r["communication_status"] == "offline"),
            "anomalous_meters_count": sum(1 for r in readings if r["meter_status"] != "normal"),
            "is_virtual": True,
            "is_simulated": True,
            "hardware_present": False,
            "simulation_notice": "SIMULATED SENSOR ENGINE - STRICTLY NO HARDWARE"
        }


# Global singleton instances
virtual_meter_engine = VirtualWaterMeterEngine()
vse_engine = VirtualSensorEngine()
vse_engine.meter_engine = virtual_meter_engine
