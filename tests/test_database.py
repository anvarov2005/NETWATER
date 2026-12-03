import pytest
import uuid
from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError

from backend.app.database import SessionLocal
from backend.app.models.user import Role, User
from backend.app.models.building import Building, Floor, Apartment
from backend.app.models.subscriber import Subscriber
from backend.app.models.water_meter import AccessDevice, WaterMeter
from backend.app.models.reading import SensorReading, WaterAlert
from backend.app.models.network_infra import NetworkDevice, NetworkInterface, IPAddress, NetworkConnection
from backend.app.models.audit import AuditLog

@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def test_roles_and_users(db_session):
    """Verifies Role and User creation, relationships, and unique constraints."""
    uid = uuid.uuid4().hex[:6]
    role = Role(name=f"test_op_{uid}", description="Test operator role")
    db_session.add(role)
    db_session.commit()

    user = User(
        username=f"test_user_{uid}",
        email=f"test_{uid}@netwater.local",
        hashed_password="hash",
        full_name="Test Operator",
        role_id=role.id
    )
    db_session.add(user)
    db_session.commit()

    assert user.id is not None
    assert user.role.name == f"test_op_{uid}"
    assert len(role.users) >= 1

    # Unique username violation check
    dup_user = User(
        username=f"test_user_{uid}",
        email=f"another_{uid}@netwater.local",
        hashed_password="hash",
        full_name="Duplicate",
        role_id=role.id
    )
    db_session.add(dup_user)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

def test_building_hierarchy(db_session):
    """Verifies Building -> Floor -> Apartment relationships and cascades."""
    uid = uuid.uuid4().hex[:6]
    bld = Building(
        id=f"BLD-T-{uid}",
        name=f"Test Residence {uid}",
        address="Test Address, 10",
        district="DMA-1 Center",
        total_floors=3,
        total_apartments=6
    )
    db_session.add(bld)
    db_session.commit()

    floor1 = Floor(building_id=bld.id, floor_number=1, description="1st Floor")
    db_session.add(floor1)
    db_session.commit()

    apt1 = Apartment(
        building_id=bld.id,
        floor_id=floor1.id,
        apartment_number="1A",
        resident_name="Test Resident",
        area_sqm=55.0
    )
    db_session.add(apt1)
    db_session.commit()

    assert apt1.id is not None
    assert apt1.floor.floor_number == 1
    assert apt1.building.name == f"Test Residence {uid}"
    assert len(bld.apartments) >= 1

def test_subscriber_and_meter(db_session):
    """Verifies Subscriber and WaterMeter association."""
    uid = uuid.uuid4().hex[:6]
    bld = db_session.query(Building).first()
    apt = db_session.query(Apartment).first()

    sub = Subscriber(
        id=f"SUB-T-{uid}",
        account_number=f"ACC-T-{uid}",
        apartment_id=apt.id if apt else None,
        full_name="Test Subscriber",
        phone="+998900000001",
        status="active",
        balance=50000.0
    )
    db_session.add(sub)
    db_session.commit()

    meter = WaterMeter(
        id=f"WM-T-{uid}",
        meter_number=f"MTR-T-{uid}",
        meter_type="ultrasonic",
        diameter_mm=20,
        building_id=bld.id if bld else None,
        apartment_id=apt.id if apt else None,
        subscriber_id=sub.id,
        status="active",
        initial_reading=10.0,
        current_reading=12.5
    )
    db_session.add(meter)
    db_session.commit()

    assert meter.subscriber.account_number == f"ACC-T-{uid}"
    assert len(sub.water_meters) >= 1

def test_sensor_readings_and_alerts(db_session):
    """Verifies time-series SensorReading and WaterAlert insertion and queries."""
    meter = db_session.query(WaterMeter).first()
    assert meter is not None

    reading = SensorReading(
        meter_id=meter.id,
        reading_value=125.4,
        pulse_count=125400,
        flow_rate=0.35,
        pressure=3.5,
        temperature=15.0,
        battery_pct=95.0,
        signal_rssi=-70.0,
        status_flags="normal"
    )
    db_session.add(reading)

    alert = WaterAlert(
        meter_id=meter.id,
        alert_type="high_pressure",
        severity="warning",
        title_uz="Yuqori bosim aniqlandi",
        title_ru="Обнаружено повышенное давление",
        description_uz="Bosim me'yordan oshdi",
        description_ru="Давление превысило норму"
    )
    db_session.add(alert)
    db_session.commit()

    assert reading.id is not None
    assert alert.id is not None
    assert alert.water_meter.id == meter.id

    # Acknowledge alert
    alert.is_acknowledged = True
    alert.acknowledged_at = datetime.now(timezone.utc)
    db_session.commit()
    assert alert.is_acknowledged is True

def test_network_infrastructure(db_session):
    """Verifies NetworkDevice -> NetworkInterface -> IPAddress -> NetworkConnection."""
    uid = uuid.uuid4().hex[:6]
    dev1 = NetworkDevice(
        id=f"NET-RTR-{uid}",
        name="Test Industrial Router",
        device_type="router",
        serial_number=f"SN-RTR-{uid}",
        status="online"
    )
    dev2 = NetworkDevice(
        id=f"NET-SW-{uid}",
        name="Test Managed Switch",
        device_type="switch",
        serial_number=f"SN-SW-{uid}",
        status="online"
    )
    db_session.add_all([dev1, dev2])
    db_session.commit()

    mac1 = f"52:54:00:{uid[:2]}:{uid[2:4]}:01"
    mac2 = f"52:54:00:{uid[:2]}:{uid[2:4]}:02"
    if1 = NetworkInterface(
        id=f"IF-RTR-{uid}-E0",
        network_device_id=dev1.id,
        name="eth0",
        mac_address=mac1,
        interface_type="ethernet_1g"
    )
    if2 = NetworkInterface(
        id=f"IF-SW-{uid}-E0",
        network_device_id=dev2.id,
        name="eth0",
        mac_address=mac2,
        interface_type="ethernet_1g"
    )
    db_session.add_all([if1, if2])
    db_session.commit()

    ip_b = int(uid[:2], 16) % 200 + 10
    ip_c = int(uid[2:4], 16) % 250 + 1
    ip = IPAddress(
        interface_id=if1.id,
        ip_address=f"172.16.{ip_b}.{ip_c}",
        subnet_mask="255.255.255.0"
    )
    db_session.add(ip)

    conn = NetworkConnection(
        id=f"CONN-T-{uid}",
        name="Test Patch Cable",
        source_interface_id=if1.id,
        target_interface_id=if2.id,
        connection_type="cat6a_ethernet",
        bandwidth_mbps=1000.0,
        latency_ms=1.0,
        status="up"
    )
    db_session.add(conn)
    db_session.commit()

    assert if1.network_device.name == "Test Industrial Router"
    assert if1.ip_addresses[0].ip_address == f"172.16.{ip_b}.{ip_c}"
    assert conn.source_interface.id == if1.id
    assert conn.target_interface.id == if2.id

def test_audit_logs(db_session):
    """Verifies AuditLog creation and query."""
    user = db_session.query(User).first()

    audit = AuditLog(
        user_id=user.id if user else None,
        operator="admin",
        action="TEST_ACTION",
        entity_type="WaterMeter",
        entity_id="WM-TEST-01",
        details="Tested database operation successfully",
        status="success"
    )
    db_session.add(audit)
    db_session.commit()

    assert audit.id is not None
    assert audit.action == "TEST_ACTION"
