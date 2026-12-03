import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.app.config import settings, STATIC_DIR
from backend.app.database import engine, Base, SessionLocal
from backend.app.models.device import Device
from backend.app.models.network import NetworkNode, NetworkLink
from backend.app.models.audit import AuditLog

# Import API routers
from backend.app.api.devices import router as devices_router
from backend.app.api.telemetry import router as telemetry_router
from backend.app.api.network import router as network_router
from backend.app.api.alarms import router as alarms_router
from backend.app.api.simulation import router as simulation_router
from backend.app.api.websocket import router as ws_router, broadcast_loop
from backend.app.api.management import router as management_router
from backend.app.api.dashboard import router as dashboard_router
from backend.app.api.auth import router as auth_router
from backend.app.api.network_infra import router as network_infra_router, ensure_network_infra_schema
from backend.app.api.subscriber_access import router as subscriber_access_router
from backend.app.api.water_monitoring import router as water_monitoring_router
from backend.app.api.leak_detection import router as leak_detection_router, ensure_leak_detection_schema
from backend.app.api.reports import router as reports_router

from backend.app.services.security import ensure_canonical_roles_and_users
from backend.app.services.optical_service import optical_service
from backend.app.services.management_service import management_service
from backend.app.services.sensor_engine import vse_engine
from backend.app.services.network_engine import network_simulator
from backend.app.services.mqtt_service import mqtt_simulator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("netwater.main")

def seed_initial_database():
    """Initializes tables and seeds initial metadata if empty."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # Ensure 5 canonical roles and default accounts exist
        ensure_canonical_roles_and_users(db)
        # Ensure network infrastructure schema & devices exist
        ensure_network_infra_schema(db)
        # Ensure default FTTH / GPON subscriber access network is seeded
        optical_service.ensure_default_optical_network(db)
        # Ensure subscriber, building & apartment management schema and sample data exist
        management_service.ensure_management_schema(db)
        management_service.seed_five_floor_building_sample_data(db)
        # Ensure intelligent leak & anomaly detection schema exists
        ensure_leak_detection_schema(db)

        # Check if devices already seeded
        existing_count = db.query(Device).count()
        if existing_count == 0:
            logger.info("Seeding initial devices and network nodes to database...")
            for dev_id, d in vse_engine.devices_state.items():
                db_dev = Device(
                    id=dev_id,
                    name=d["name"],
                    name_uz=d.get("name_uz"),
                    name_ru=d.get("name_ru"),
                    device_type=d["device_type"],
                    zone=d["zone"],
                    status=d.get("status", "online"),
                    is_active=True,
                    current_value=d.get("current_value", 0.0),
                    target_value=d.get("target_value", 0.0),
                    unit=d.get("unit", ""),
                    min_threshold=d.get("min_threshold", 0.0),
                    max_threshold=d.get("max_threshold", 100.0)
                )
                db.add(db_dev)
            db.commit()

            for nid, node in network_simulator.nodes.items():
                db_node = NetworkNode(
                    id=nid,
                    name=node["name"],
                    name_uz=node.get("name_uz"),
                    name_ru=node.get("name_ru"),
                    node_type=node["node_type"],
                    ip_address=node.get("ip_address", "10.0.0.1"),
                    mac_address=node.get("mac_address", "00:00:00:00:00:00"),
                    protocol=node.get("protocol", "Modbus-TCP"),
                    status=node.get("status", "online"),
                    cpu_load=node.get("cpu_load", 10.0),
                    memory_load=node.get("memory_load", 20.0),
                    pos_x=node.get("pos_x", 100),
                    pos_y=node.get("pos_y", 100),
                    device_id=node.get("device_id")
                )
                db.add(db_node)
            db.commit()

            for lid, link in network_simulator.links.items():
                db_link = NetworkLink(
                    id=lid,
                    source_node_id=link["source_node_id"],
                    target_node_id=link["target_node_id"],
                    link_type=link.get("link_type", "ethernet"),
                    bandwidth_kbps=link.get("bandwidth_kbps", 10000.0),
                    latency_ms=link.get("latency_ms", 5.0),
                    jitter_ms=link.get("jitter_ms", 1.0),
                    packet_loss_pct=link.get("packet_loss_pct", 0.0),
                    traffic_kbps=link.get("traffic_kbps", 100.0),
                    status=link.get("status", "healthy")
                )
                db.add(db_link)
            db.commit()

            db.add(AuditLog(
                action="SYSTEM_INIT",
                operator="SYSTEM",
                details="NETWATER initial database seed completed successfully."
            ))
            db.commit()
            logger.info("Database seeding complete.")
    finally:
        db.close()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions
    seed_initial_database()
    
    # Start simulation engines
    if settings.SIMULATION_AUTO_START:
        vse_engine.start()
        network_simulator.start()

    # Try optional real MQTT connection if configured
    if settings.MQTT_ENABLED:
        mqtt_simulator.try_connect_real_broker()

    # Start background WebSocket broadcaster task
    broadcast_task = asyncio.create_task(broadcast_loop())
    logger.info("NETWATER SCADA & Simulation Engine running.")

    yield

    # Shutdown actions
    broadcast_task.cancel()
    vse_engine.stop()
    network_simulator.stop()
    logger.info("NETWATER systems shutdown gracefully.")

from datetime import datetime, timezone
from sqlalchemy import text

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# Configure CORS securely for local development
ALLOWED_ORIGINS = [
    f"http://{settings.HOST}:{settings.PORT}",
    f"http://localhost:{settings.PORT}",
    f"http://127.0.0.1:{settings.PORT}",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

@app.get("/api/health", tags=["System Health"])
def health_check():
    """System health check endpoint verifying database connectivity and operational status."""
    db_status = "connected"
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database": db_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "simulation": {
            "is_running": vse_engine.is_running,
            "is_paused": vse_engine.is_paused,
            "speed": vse_engine.speed_multiplier
        }
    }

# Register API Routers
app.include_router(devices_router)
app.include_router(telemetry_router)
app.include_router(network_router)
app.include_router(alarms_router)
app.include_router(simulation_router)
app.include_router(ws_router)
app.include_router(management_router)
app.include_router(dashboard_router)
app.include_router(auth_router)
app.include_router(network_infra_router)
app.include_router(subscriber_access_router)
app.include_router(water_monitoring_router)
app.include_router(leak_detection_router)
app.include_router(reports_router)

# Mount static files directory
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    def serve_frontend():
        return FileResponse(STATIC_DIR / "index.html")
else:
    @app.get("/")
    def serve_placeholder():
        return {"app": settings.APP_NAME, "status": "Frontend initializing..."}
