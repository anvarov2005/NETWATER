#!/usr/bin/env python3
"""
NETWATER Sample Development Data Seeder
Populates a comprehensive, realistic multi-tier urban water distribution network:
- Users across all functional roles
- Residential buildings, floors, and apartments
- Subscribers with accounts and balances
- Access devices / M-Bus concentrators
- Smart ultrasonic and electromagnetic water meters
- Historical sensor telemetry readings
- Water alerts (leaks, pressure anomalies)
- Complete network infrastructure (devices, interfaces, IPs, links)
- Operator audit logs
"""
import sys
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database import SessionLocal, Base, engine
from backend.app.models.user import Role, User
from backend.app.models.building import Building, Floor, Apartment
from backend.app.models.subscriber import Subscriber
from backend.app.models.water_meter import AccessDevice, WaterMeter
from backend.app.models.reading import SensorReading, WaterAlert
from backend.app.models.network_infra import NetworkDevice, NetworkInterface, IPAddress, NetworkConnection
from backend.app.models.audit import AuditLog
from database.seed_prod import seed_production_baseline

def utc_now():
    return datetime.now(timezone.utc)

def seed_development_sample_data():
    """Seeds rich development data covering all models and relationships."""
    # Ensure production baseline roles exist first
    seed_production_baseline()

    db = SessionLocal()
    try:
        # Check if already seeded to prevent duplicate inserts
        if db.query(Building).count() > 0:
            print("Development sample data already exists in database. Skipping duplicate seed.")
            return

        print("Seeding rich development sample data...")

        # -----------------------------------------------------------------
        # 1. Users
        # -----------------------------------------------------------------
        operator_role = db.query(Role).filter(Role.name == "operator").first()
        technician_role = db.query(Role).filter(Role.name == "technician").first()
        subscriber_role = db.query(Role).filter(Role.name == "subscriber").first()
        auditor_role = db.query(Role).filter(Role.name == "auditor").first()

        dev_users = [
            User(
                username="scada_op1",
                email="operator1@netwater.local",
                hashed_password="pbkdf2:sha256:dummy_operator_hash",
                full_name="Jamshid Alimov (Lead SCADA Operator)",
                phone_number="+998901234501",
                is_active=True,
                role_id=operator_role.id
            ),
            User(
                username="tech_rustam",
                email="rustam@netwater.local",
                hashed_password="pbkdf2:sha256:dummy_tech_hash",
                full_name="Rustam Qodirov (Field Instrumentation Tech)",
                phone_number="+998901234502",
                is_active=True,
                role_id=technician_role.id
            ),
            User(
                username="auditor_elena",
                email="elena.auditor@netwater.local",
                hashed_password="pbkdf2:sha256:dummy_auditor_hash",
                full_name="Elena Smirnova (Water Compliance Auditor)",
                phone_number="+998901234503",
                is_active=True,
                role_id=auditor_role.id
            ),
            User(
                username="resident_anvar",
                email="anvar.resident@mail.uz",
                hashed_password="pbkdf2:sha256:dummy_sub_hash",
                full_name="Anvar Rahimov",
                phone_number="+998901234510",
                is_active=True,
                role_id=subscriber_role.id
            )
        ]
        db.add_all(dev_users)
        db.commit()

        # -----------------------------------------------------------------
        # 2. Buildings, Floors, Apartments
        # -----------------------------------------------------------------
        bld1 = Building(
            id="BLD-01",
            name="Navoiy Residence Tower A",
            address="Alisher Navoiy ko'chasi, 45-uy",
            district="DMA-1 Center",
            total_floors=5,
            total_apartments=10,
            gps_lat=41.311081,
            gps_lng=69.240562
        )
        bld2 = Building(
            id="BLD-02",
            name="Temur Malik Industrial Park Complex",
            address="Temur Malik shox ko'chasi, 12-bino",
            district="DMA-2 Industrial",
            total_floors=2,
            total_apartments=4,
            gps_lat=41.341512,
            gps_lng=69.324128
        )
        bld3 = Building(
            id="BLD-03",
            name="Yunusobod Smart Eco-Block #7",
            address="Yunusobod 14-mavze, 7-uy",
            district="DMA-3 Residential",
            total_floors=4,
            total_apartments=8,
            gps_lat=41.365412,
            gps_lng=69.289114
        )
        db.add_all([bld1, bld2, bld3])
        db.commit()

        # Floors for BLD-01
        floors = []
        for fn in range(1, 6):
            floors.append(Floor(building_id="BLD-01", floor_number=fn, description=f"{fn}-Qavat"))
        db.add_all(floors)
        db.commit()

        # Apartments for BLD-01
        fl1 = db.query(Floor).filter(Floor.building_id == "BLD-01", Floor.floor_number == 1).first()
        fl2 = db.query(Floor).filter(Floor.building_id == "BLD-01", Floor.floor_number == 2).first()

        apt101 = Apartment(
            building_id="BLD-01",
            floor_id=fl1.id,
            apartment_number="101",
            resident_name="Anvar Rahimov",
            contact_phone="+998901234510",
            area_sqm=76.5
        )
        apt102 = Apartment(
            building_id="BLD-01",
            floor_id=fl1.id,
            apartment_number="102",
            resident_name="Sardor Umarov",
            contact_phone="+998901234511",
            area_sqm=64.0
        )
        apt201 = Apartment(
            building_id="BLD-01",
            floor_id=fl2.id,
            apartment_number="201",
            resident_name="Nilufar Karimova",
            contact_phone="+998901234512",
            area_sqm=92.0
        )
        db.add_all([apt101, apt102, apt201])
        db.commit()

        # -----------------------------------------------------------------
        # 3. Subscribers
        # -----------------------------------------------------------------
        res_user = db.query(User).filter(User.username == "resident_anvar").first()
        sub1 = Subscriber(
            id="SUB-100234",
            account_number="ACC-UZB-99801",
            user_id=res_user.id if res_user else None,
            apartment_id=apt101.id,
            full_name="Anvar Rahimov",
            phone="+998901234510",
            email="anvar.resident@mail.uz",
            address="Navoiy Residence Tower A, Apt 101",
            status="active",
            balance=145000.0  # UZS balance
        )
        sub2 = Subscriber(
            id="SUB-100235",
            account_number="ACC-UZB-99802",
            apartment_id=apt102.id,
            full_name="Sardor Umarov",
            phone="+998901234511",
            email="sardor.u@mail.uz",
            address="Navoiy Residence Tower A, Apt 102",
            status="active",
            balance=82000.0
        )
        db.add_all([sub1, sub2])
        db.commit()

        # -----------------------------------------------------------------
        # 4. Access Devices & Water Meters
        # -----------------------------------------------------------------
        acc_dev1 = AccessDevice(
            id="ACC-GW-B01",
            name="Navoiy Tower A M-Bus / LoRaWAN Master Concentrator",
            model="W-MBUS-GW-5000",
            serial_number="SN-ACC-B01-98712",
            ip_address="10.0.1.50",
            mac_address="52:54:00:AA:BB:01",
            protocol="Wireless-M-Bus",
            building_id="BLD-01",
            status="online",
            firmware_version="v2.4.1",
            last_heartbeat=utc_now()
        )
        acc_dev2 = AccessDevice(
            id="ACC-GW-B02",
            name="Industrial Park Modbus Gateway",
            model="IND-RTU-MODBUS-200",
            serial_number="SN-ACC-B02-45199",
            ip_address="10.0.2.50",
            mac_address="52:54:00:AA:BB:02",
            protocol="Modbus-RTU",
            building_id="BLD-02",
            status="online",
            firmware_version="v3.1.0",
            last_heartbeat=utc_now()
        )
        db.add_all([acc_dev1, acc_dev2])
        db.commit()

        # Smart Water Meters
        meter1 = WaterMeter(
            id="WM-B1-F1-101",
            meter_number="MTR-2026-000101",
            meter_type="ultrasonic",
            diameter_mm=15,
            building_id="BLD-01",
            apartment_id=apt101.id,
            subscriber_id=sub1.id,
            access_device_id=acc_dev1.id,
            status="active",
            initial_reading=124.50,
            current_reading=142.85,
            last_reading_at=utc_now(),
            battery_level=97.0
        )
        meter2 = WaterMeter(
            id="WM-B1-F1-102",
            meter_number="MTR-2026-000102",
            meter_type="cold_water",
            diameter_mm=15,
            building_id="BLD-01",
            apartment_id=apt102.id,
            subscriber_id=sub2.id,
            access_device_id=acc_dev1.id,
            status="active",
            initial_reading=88.20,
            current_reading=94.15,
            last_reading_at=utc_now(),
            battery_level=94.0
        )
        meter_industrial = WaterMeter(
            id="WM-IND-01",
            meter_number="MTR-2026-900501",
            meter_type="electromagnetic",
            diameter_mm=80,
            building_id="BLD-02",
            status="active",
            initial_reading=14500.0,
            current_reading=16840.0,
            last_reading_at=utc_now(),
            battery_level=100.0
        )
        db.add_all([meter1, meter2, meter_industrial])
        db.commit()

        # -----------------------------------------------------------------
        # 5. Sensor Readings & Water Alerts
        # -----------------------------------------------------------------
        now = utc_now()
        readings = []
        for i in range(10):
            t_point = now - timedelta(hours=10 - i)
            readings.append(SensorReading(
                meter_id=meter1.id,
                timestamp=t_point,
                reading_value=round(135.0 + i * 0.78, 2),
                pulse_count=135000 + i * 780,
                flow_rate=round(0.25 + (i % 3) * 0.15, 2),
                pressure=round(3.8 + (i % 2) * 0.1, 2),
                temperature=round(14.5 + (i % 4) * 0.2, 1),
                battery_pct=98.0,
                signal_rssi=-68.0,
                status_flags="normal"
            ))
        db.add_all(readings)

        # Water Alerts
        alert1 = WaterAlert(
            meter_id=meter1.id,
            building_id="BLD-01",
            alert_type="leak_detected",
            severity="warning",
            title_uz="Kichik sizib chiqish aniqlandi (Navoiy Tower A, 101-xonadon)",
            title_ru="Обнаружена небольшая утечка (Navoiy Tower A, кв. 101)",
            description_uz="Tungi soat 02:00 dan 05:00 gacha uzluksiz suv sarfi (0.04 m3/soat) qayd etildi.",
            description_ru="Зафиксирован непрерывный ночной расход воды (0.04 м3/ч) в период с 02:00 до 05:00.",
            is_acknowledged=False,
            is_resolved=False,
            timestamp=now - timedelta(minutes=45)
        )
        db.add(alert1)
        db.commit()

        # -----------------------------------------------------------------
        # 6. Network Infrastructure (Devices, Interfaces, IPs, Connections)
        # -----------------------------------------------------------------
        net_dev1 = NetworkDevice(
            id="NET-CORE-RTR01",
            name="District SCADA Core Industrial Router",
            device_type="router",
            model="Cisco Catalyst Industrial IE-3400",
            serial_number="SN-NET-RTR-001",
            location="Central SCADA Dispatch Server Room",
            status="online",
            cpu_utilization=18.5,
            memory_utilization=32.0
        )
        net_dev2 = NetworkDevice(
            id="NET-SW-B01",
            name="Navoiy Residence Managed Building Switch",
            device_type="switch",
            model="Moxa EDS-510E Industrial Managed Switch",
            serial_number="SN-NET-SW-002",
            location="BLD-01 Electrical Control Room",
            building_id="BLD-01",
            status="online",
            cpu_utilization=12.0,
            memory_utilization=22.5
        )
        db.add_all([net_dev1, net_dev2])
        db.commit()

        # Interfaces
        if_core_eth0 = NetworkInterface(
            id="IF-CORE-ETH0",
            network_device_id=net_dev1.id,
            name="eth0",
            mac_address="52:54:00:10:00:01",
            interface_type="ethernet_10g",
            speed_mbps=10000.0,
            is_admin_up=True,
            is_oper_up=True
        )
        if_core_sfp1 = NetworkInterface(
            id="IF-CORE-SFP1",
            network_device_id=net_dev1.id,
            name="sfp1",
            mac_address="52:54:00:10:00:02",
            interface_type="fiber_sfp",
            speed_mbps=1000.0,
            is_admin_up=True,
            is_oper_up=True
        )
        if_b01_sfp0 = NetworkInterface(
            id="IF-B01-SFP0",
            network_device_id=net_dev2.id,
            name="sfp0",
            mac_address="52:54:00:20:00:01",
            interface_type="fiber_sfp",
            speed_mbps=1000.0,
            is_admin_up=True,
            is_oper_up=True
        )
        if_b01_eth1 = NetworkInterface(
            id="IF-B01-ETH1",
            network_device_id=net_dev2.id,
            name="eth1",
            mac_address="52:54:00:20:00:02",
            interface_type="ethernet_1g",
            speed_mbps=1000.0,
            is_admin_up=True,
            is_oper_up=True
        )
        db.add_all([if_core_eth0, if_core_sfp1, if_b01_sfp0, if_b01_eth1])
        db.commit()

        # IP Addresses
        ip1 = IPAddress(
            interface_id=if_core_eth0.id,
            ip_address="10.0.0.1",
            subnet_mask="255.255.255.0",
            gateway=None,
            is_primary=True
        )
        ip2 = IPAddress(
            interface_id=if_core_sfp1.id,
            ip_address="10.0.1.1",
            subnet_mask="255.255.255.0",
            gateway="10.0.0.1",
            is_primary=True
        )
        ip3 = IPAddress(
            interface_id=if_b01_sfp0.id,
            ip_address="10.0.1.2",
            subnet_mask="255.255.255.0",
            gateway="10.0.1.1",
            is_primary=True
        )
        db.add_all([ip1, ip2, ip3])
        db.commit()

        # Interconnect Connection
        conn1 = NetworkConnection(
            id="CONN-CORE-BLD01",
            name="Core SCADA to Navoiy Tower Single-Mode Fiber Trunk",
            source_interface_id=if_core_sfp1.id,
            target_interface_id=if_b01_sfp0.id,
            connection_type="fiber_single_mode",
            bandwidth_mbps=1000.0,
            latency_ms=1.1,
            packet_loss_pct=0.0,
            status="up"
        )
        db.add(conn1)
        db.commit()

        # -----------------------------------------------------------------
        # 7. Audit Logs
        # -----------------------------------------------------------------
        op_user = db.query(User).filter(User.username == "scada_op1").first()
        audit1 = AuditLog(
            user_id=op_user.id if op_user else None,
            operator="scada_op1",
            action="METER_PROVISIONING",
            entity_type="WaterMeter",
            entity_id=meter1.id,
            ip_address="10.0.0.15",
            details="Registered ultrasonic smart water meter for Apartment 101 with initial reading 124.50 m3.",
            status="success"
        )
        audit2 = AuditLog(
            user_id=op_user.id if op_user else None,
            operator="scada_op1",
            action="DEVELOPMENT_SEED_COMPLETED",
            entity_type="SYSTEM",
            details="Successfully seeded multi-tier urban water network sample data.",
            status="success"
        )
        db.add_all([audit1, audit2])
        db.commit()

        print("✓ Development sample data successfully seeded across all models!")
    finally:
        db.close()

if __name__ == "__main__":
    seed_development_sample_data()
