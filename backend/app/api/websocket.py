"""
NETWATER Clean Event-Driven Real-Time WebSocket Architecture
STRICTLY SOFTWARE-BASED (NO EXTERNAL CLOUD SERVICES REQUIRED).

Features:
- Resilient WebSocket connection manager supporting multiple simultaneous browser clients
- Monotonically increasing packet sequence numbers (seq) ensuring consistent client state
- Safe broadcast mechanism that gracefully discards disconnected clients without blocking peers
- Comprehensive telemetry snapshots:
  * Live dashboard statistics
  * Live virtual sensor readings (instantaneous flow rates, pressures, volumes, statuses)
  * Live network simulation engine status (nodes, links, latency, packet loss, throughput)
  * Real-time alerts (SCADA alarms and intelligent suspected leak alerts)
  * Connection status monitoring (connected clients count, latency ping-pong, server uptime)
- Clean event-driven architecture with targeted broadcast events:
  * alert_event
  * alert_acknowledged
  * alert_resolved
  * telemetry_update
  * client_status
"""

import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from typing import Set, Dict, Any, Optional, List
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.app.services.sensor_engine import vse_engine, virtual_meter_engine
from backend.app.services.network_engine import network_simulator
from backend.app.services.alarm_engine import alarm_engine
from backend.app.services.scenario_manager import scenario_manager
from backend.app.services.mqtt_service import mqtt_simulator

logger = logging.getLogger("netwater.ws")
router = APIRouter(tags=["WebSocket Real-Time Stream"])


class ConnectionManager:
    """
    Thread-safe & async-safe WebSocket Connection Hub.
    Maintains active browser connections and broadcasts consistent updates.
    """

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.sequence_number: int = 0
        self.start_time: float = time.time()
        self._lock = asyncio.Lock()
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    async def connect(self, websocket: WebSocket):
        """Accepts and registers a new WebSocket client."""
        await websocket.accept()
        try:
            self.loop = asyncio.get_running_loop()
        except RuntimeError:
            pass
        async with self._lock:
            self.active_connections.add(websocket)
        logger.info(f"WebSocket client connected. Total clients: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        """Unregisters a disconnected WebSocket client."""
        self.active_connections.discard(websocket)
        logger.info(f"WebSocket client disconnected. Total clients: {len(self.active_connections)}")

    async def broadcast(self, message: Dict[str, Any]):
        """
        Broadcasts a message to all connected clients.
        Automatically removes dead/disconnected sockets safely.
        """
        if not self.active_connections:
            return

        self.sequence_number += 1
        message["seq"] = self.sequence_number
        message["connected_clients"] = len(self.active_connections)

        text_data = json.dumps(message)
        dead_sockets = set()

        for connection in list(self.active_connections):
            try:
                await connection.send_text(text_data)
            except Exception:
                dead_sockets.add(connection)

        if dead_sockets:
            async with self._lock:
                for s in dead_sockets:
                    self.active_connections.discard(s)

    def broadcast_sync(self, message: Dict[str, Any]):
        """Synchronously schedules a broadcast on the active running event loop (thread-safe)."""
        target_loop = self.loop
        if not target_loop or not target_loop.is_running():
            try:
                target_loop = asyncio.get_running_loop()
            except RuntimeError:
                target_loop = None

        if target_loop and target_loop.is_running():
            try:
                cur_loop = asyncio.get_running_loop()
                if cur_loop is target_loop:
                    cur_loop.create_task(self.broadcast(message))
                    return
            except RuntimeError:
                pass
            try:
                asyncio.run_coroutine_threadsafe(self.broadcast(message), target_loop)
            except Exception as e:
                logger.debug(f"Error in run_coroutine_threadsafe broadcast: {e}")

    async def emit_alert_acknowledged(self, alert_id: int, alert_type: str = "water_alert", operator: str = "Operator", note: Optional[str] = None):
        """Broadcasts real-time alert acknowledgment across all connected clients."""
        await self.broadcast({
            "type": "alert_acknowledged",
            "alert_id": alert_id,
            "alert_type": alert_type,
            "operator": operator,
            "note": note,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })

    async def emit_alert_resolved(self, alert_id: int, alert_type: str = "water_alert", operator: str = "Operator", note: Optional[str] = None):
        """Broadcasts real-time alert resolution across all connected clients."""
        await self.broadcast({
            "type": "alert_resolved",
            "alert_id": alert_id,
            "alert_type": alert_type,
            "operator": operator,
            "note": note,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })

    def get_client_count(self) -> int:
        return len(self.active_connections)


manager = ConnectionManager()


def build_telemetry_packet() -> Dict[str, Any]:
    """
    Constructs unified real-time telemetry snapshot containing:
    - Live dashboard statistics
    - Live virtual sensor readings
    - Live network simulation status
    - Real-time alerts (SCADA + intelligent leak alerts)
    - Connection health metrics
    """
    now_utc = datetime.now(timezone.utc)
    alarm_engine.evaluate_rules()

    # 1. Virtual Water Meters Live Telemetry
    v_meters = virtual_meter_engine.meters
    virtual_readings: List[Dict[str, Any]] = []
    tot_vol = 0.0
    tot_cons = 0.0
    tot_flow = 0.0
    tot_press = 0.0
    online_cnt = 0
    offline_cnt = 0

    for m in v_meters.values():
        tot_vol += m.total_volume_liters
        tot_cons += m.consumption_m3
        tot_flow += m.flow_rate_lpm
        tot_press += m.pressure_bar

        if m.communication_status == "online":
            online_cnt += 1
        else:
            offline_cnt += 1

        apt_num = m.meter_id.split("APT")[-1] if "APT" in m.meter_id else "1"
        virtual_readings.append({
            "meter_id": m.meter_id,
            "apartment_number": apt_num,
            "building_id": m.building_id or "BLD-01",
            "flow_rate_lpm": round(m.flow_rate_lpm, 2),
            "total_volume_liters": round(m.total_volume_liters, 1),
            "consumption_m3": round(m.consumption_m3, 3),
            "pressure_bar": round(m.pressure_bar, 2),
            "status": m.meter_status,
            "active_scenario": m.active_scenario,
            "communication_status": m.communication_status,
            "battery_level": round(m.battery_level, 1),
            "signal_rssi": round(m.signal_rssi, 1),
            "timestamp": m.timestamp.isoformat() if m.timestamp else now_utc.isoformat()
        })

    meter_count = len(v_meters)
    avg_pressure = round(tot_press / max(1, meter_count), 2)

    # 2. Live Dashboard Statistics
    raw_inflow = vse_engine.devices_state.get("TNK-01", {}).get("inflow_m3h", 418.5)
    net_summary = network_simulator.get_summary()
    scada_alarms = alarm_engine.get_all_active()

    # Query active unresolved leak alerts from SQLite
    active_leak_alerts: List[Dict[str, Any]] = []
    suspected_leaks_count = 0
    crit_count = 0

    try:
        from backend.app.database import SessionLocal
        from backend.app.models.reading import WaterAlert
        db = SessionLocal()
        try:
            db_alerts = db.query(WaterAlert).filter(
                WaterAlert.is_resolved == False
            ).order_by(WaterAlert.timestamp.desc()).limit(20).all()

            for da in db_alerts:
                dict_rep = da.to_dict()
                active_leak_alerts.append(dict_rep)
                if da.is_suspected_leak:
                    suspected_leaks_count += 1
                if (da.severity or "").lower() == "critical":
                    crit_count += 1
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"Could not load db alerts for ws: {e}")

    # Count critical SCADA alarms as well
    for alm in scada_alarms:
        if alm.get("severity") == "critical" and not alm.get("is_resolved"):
            crit_count += 1

    total_active_alerts = len(scada_alarms) + len(active_leak_alerts)

    dashboard_stats = {
        "sim_time": f"{int(vse_engine.simulated_hour):02d}:{int((vse_engine.simulated_hour % 1) * 60):02d}",
        "sim_running": vse_engine.is_running and not vse_engine.is_paused,
        "sim_speed": vse_engine.speed_multiplier,
        "inflow_rate_m3h": round(raw_inflow, 1),
        "inflow_rate_lpm": round((raw_inflow * 1000.0) / 60.0, 1),
        "total_building_consumption_m3": round(tot_cons, 3),
        "total_building_volume_liters": round(tot_vol, 1),
        "total_building_flow_lpm": round(tot_flow, 1),
        "average_pressure_bar": avg_pressure,
        "active_meters_count": meter_count,
        "online_meters_count": online_cnt,
        "offline_meters_count": offline_cnt,
        "active_alerts_count": total_active_alerts,
        "suspected_leaks_count": suspected_leaks_count,
        "critical_alerts_count": crit_count,
        "network_health_pct": net_summary.get("network_health_percent", 100),
        "district_water_loss_pct": round(vse_engine.get_district_water_balance().get("loss_percentage", 3.2), 1)
    }

    # 3. Live Network Simulation Status
    network_simulation_status = {
        "is_running": getattr(network_simulator, "is_running", False) and not getattr(network_simulator, "is_paused", False),
        "summary": net_summary,
        "nodes_count": len(network_simulator.nodes),
        "online_nodes": sum(1 for n in network_simulator.nodes.values() if (n.get("status") if isinstance(n, dict) else getattr(n, "status", None)) == "online"),
        "offline_nodes": sum(1 for n in network_simulator.nodes.values() if (n.get("status") if isinstance(n, dict) else getattr(n, "status", None)) in ("offline", "rebooting")),
        "links_count": len(network_simulator.links),
        "up_links": sum(1 for l in network_simulator.links.values() if (l.get("status") if isinstance(l, dict) else getattr(l, "status", None)) in ("healthy", "degraded", "up")),
        "down_links": sum(1 for l in network_simulator.links.values() if (l.get("status") if isinstance(l, dict) else getattr(l, "status", None)) in ("severed", "down")),
        "average_latency_ms": net_summary.get("average_latency_ms", 1.8),
        "packet_loss_pct": net_summary.get("average_packet_loss_pct", net_summary.get("average_packet_loss_percent", 0.0)),
        "throughput_mbps": net_summary.get("total_throughput_mbps", 450.0)
    }

    return {
        "type": "telemetry_update",
        "timestamp": now_utc.isoformat(),
        "simulated_time": dashboard_stats["sim_time"],
        "sim_running": dashboard_stats["sim_running"],
        "sim_speed": dashboard_stats["sim_speed"],
        "active_scenario": scenario_manager.active_scenario_id,
        "dashboard": dashboard_stats,
        "virtual_sensors": virtual_readings,
        "network_status": network_simulation_status,
        "alarms": scada_alarms,
        "water_alerts": active_leak_alerts,
        "devices": vse_engine.devices_state,
        "balance": vse_engine.get_district_water_balance(),
        "network": {
            "summary": net_summary,
            "nodes": network_simulator.get_all_nodes(),
            "links": network_simulator.get_all_links()
        },
        "connection_status": {
            "connected_clients": len(manager.active_connections),
            "server_time": now_utc.isoformat(),
            "server_uptime_seconds": round(time.time() - manager.start_time, 1),
            "is_healthy": True
        }
    }


@router.websocket("/ws/telemetry")
async def websocket_telemetry_endpoint(websocket: WebSocket):
    """
    Main real-time WebSocket connection endpoint.
    Transmits live telemetry updates and handles client commands:
    - ping/pong latency checks
    - snapshot requests
    - real-time alert acknowledgment & resolution
    """
    await manager.connect(websocket)
    try:
        # Send initial immediate snapshot
        initial_packet = build_telemetry_packet()
        await websocket.send_text(json.dumps(initial_packet))

        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                action = msg.get("action")

                if action == "ping":
                    # Respond to latency health check
                    await websocket.send_text(json.dumps({
                        "type": "pong",
                        "client_time": msg.get("client_time"),
                        "server_time": datetime.now(timezone.utc).isoformat(),
                        "connected_clients": len(manager.active_connections)
                    }))

                elif action == "request_snapshot":
                    # Send fresh telemetry snapshot
                    await websocket.send_text(json.dumps(build_telemetry_packet()))

                elif action == "acknowledge_alert":
                    alert_id = msg.get("alert_id")
                    operator = msg.get("operator", "Operator")
                    note = msg.get("note")

                    # Handle acknowledgment in DB
                    from backend.app.database import SessionLocal
                    from backend.app.services.leak_detection_engine import leak_detection_engine
                    db = SessionLocal()
                    try:
                        leak_detection_engine.acknowledge_alert(db, alert_id, operator=operator, note=note)
                    finally:
                        db.close()

                    # Broadcast acknowledgment to all connected browser clients
                    await manager.emit_alert_acknowledged(alert_id, "water_alert", operator=operator, note=note)

                elif action == "resolve_alert":
                    alert_id = msg.get("alert_id")
                    operator = msg.get("operator", "Operator")
                    note = msg.get("note")

                    from backend.app.database import SessionLocal
                    from backend.app.services.leak_detection_engine import leak_detection_engine
                    db = SessionLocal()
                    try:
                        leak_detection_engine.resolve_alert(db, alert_id, operator=operator, note=note)
                    finally:
                        db.close()

                    # Broadcast resolution to all connected browser clients
                    await manager.emit_alert_resolved(alert_id, "water_alert", operator=operator, note=note)

            except Exception as e:
                logger.debug(f"Error processing client ws message: {e}")

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.warning(f"WebSocket connection closed: {e}")
        manager.disconnect(websocket)


async def broadcast_loop():
    """
    Background event-driven broadcast loop.
    Broadcasts real-time telemetry updates to all active browser sessions every ~1.0 second.
    """
    try:
        manager.loop = asyncio.get_running_loop()
    except RuntimeError:
        pass
    while True:
        try:
            if manager.active_connections:
                packet = build_telemetry_packet()
                await manager.broadcast(packet)

                # Simulated MQTT topic publishing
                if mqtt_simulator:
                    for dev_id, dev_data in vse_engine.devices_state.items():
                        mqtt_simulator.publish(f"telemetry/{dev_id}", {
                            "device_id": dev_id,
                            "value": dev_data.get("current_value"),
                            "unit": dev_data.get("unit"),
                            "status": dev_data.get("status")
                        })
            await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Error in ws broadcast loop: {e}")
            await asyncio.sleep(1.0)
