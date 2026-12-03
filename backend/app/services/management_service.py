import json
import logging
import random
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.models.base import utc_now
from backend.app.models.building import Building, Floor, Apartment, ApartmentHistory
from backend.app.models.subscriber import Subscriber
from backend.app.models.water_meter import WaterMeter, AccessDevice
from backend.app.models.subscriber_access import OpticalOlt, OpticalPonPort, OpticalOnu
from backend.app.services.subnet_service import (
    validate_ipv4,
    calculate_subnet,
    is_ip_in_subnet,
    ip_to_int,
    int_to_ip
)
from backend.app.services.optical_service import (
    calculate_optical_budget,
    OpticalAccessService
)
from backend.app.services.network_engine import network_simulator

logger = logging.getLogger("netwater.management")


class ManagementService:
    """
    Core business logic for Buildings, Floors, Apartments, Subscribers,
    Virtual Network Access Devices, IP Allocation, and Access Topology Integration.
    """

    # ------------------------------------------------------------------------
    # Schema Migration & Verification
    # ------------------------------------------------------------------------

    @staticmethod
    def ensure_management_schema(db: Session):
        """
        Ensures all tables and required columns exist in SQLite without data loss.
        """
        from backend.app.database import engine, Base
        Base.metadata.create_all(bind=engine)

        # Check for newly added columns in subscribers table
        try:
            res = db.execute(text("PRAGMA table_info(subscribers)")).fetchall()
            existing_cols = {row[1] for row in res}
            if "assigned_device_id" not in existing_cols:
                db.execute(text("ALTER TABLE subscribers ADD COLUMN assigned_device_id VARCHAR(50)"))
                logger.info("Added column assigned_device_id to subscribers table.")
            if "assigned_ip" not in existing_cols:
                db.execute(text("ALTER TABLE subscribers ADD COLUMN assigned_ip VARCHAR(50)"))
                logger.info("Added column assigned_ip to subscribers table.")
            db.commit()
        except Exception as e:
            logger.warning(f"Schema check warning for subscribers: {e}")
            db.rollback()

    # ------------------------------------------------------------------------
    # Building Management
    # ------------------------------------------------------------------------

    @staticmethod
    def create_building(
        db: Session,
        name: str,
        address: str,
        district: str = "DMA-1 Center",
        total_floors: int = 1,
        total_apartments: Optional[int] = None,
        gps_lat: Optional[float] = None,
        gps_lng: Optional[float] = None,
        building_id: Optional[str] = None,
        auto_create_floors: bool = False
    ) -> Building:
        """Creates a new building record and optionally auto-generates floors."""
        if not name or not name.strip():
            raise ValueError("Building name is required.")
        if not address or not address.strip():
            raise ValueError("Building address is required.")

        b_id = building_id.strip() if building_id else f"BLD-{uuid.uuid4().hex[:6].upper()}"
        existing = db.query(Building).filter(Building.id == b_id).first()
        if existing:
            raise ValueError(f"Building with ID '{b_id}' already exists.")

        building = Building(
            id=b_id,
            name=name.strip(),
            address=address.strip(),
            district=district.strip(),
            total_floors=max(1, total_floors),
            total_apartments=total_apartments or 0,
            gps_lat=gps_lat,
            gps_lng=gps_lng
        )
        db.add(building)
        db.commit()

        if auto_create_floors:
            floors = []
            for fn in range(1, total_floors + 1):
                floors.append(Floor(
                    building_id=b_id,
                    floor_number=fn,
                    description=f"{fn}-Qavat / Floor {fn}"
                ))
            db.add_all(floors)
            db.commit()

        db.refresh(building)
        return building

    @staticmethod
    def get_buildings(db: Session, district: Optional[str] = None, search: Optional[str] = None) -> List[Building]:
        """Lists buildings with optional district and search filtering."""
        q = db.query(Building)
        if district:
            q = q.filter(Building.district == district)
        if search:
            s = f"%{search.strip()}%"
            q = q.filter((Building.name.ilike(s)) | (Building.address.ilike(s)) | (Building.id.ilike(s)))
        return q.order_by(Building.created_at.asc()).all()

    @staticmethod
    def get_building_by_id(db: Session, building_id: str) -> Optional[Building]:
        return db.query(Building).filter(Building.id == building_id).first()

    @staticmethod
    def update_building(db: Session, building_id: str, updates: Dict[str, Any]) -> Building:
        b = db.query(Building).filter(Building.id == building_id).first()
        if not b:
            raise ValueError(f"Building '{building_id}' not found.")
        for k, v in updates.items():
            if hasattr(b, k) and v is not None:
                setattr(b, k, v)
        b.updated_at = utc_now()
        db.commit()
        db.refresh(b)
        return b

    @staticmethod
    def delete_building(db: Session, building_id: str) -> bool:
        b = db.query(Building).filter(Building.id == building_id).first()
        if not b:
            return False
        db.delete(b)
        db.commit()
        return True

    # ------------------------------------------------------------------------
    # Floor Management
    # ------------------------------------------------------------------------

    @staticmethod
    def add_floor(db: Session, building_id: str, floor_number: int, description: Optional[str] = None) -> Floor:
        b = db.query(Building).filter(Building.id == building_id).first()
        if not b:
            raise ValueError(f"Building '{building_id}' not found.")

        existing = db.query(Floor).filter(Floor.building_id == building_id, Floor.floor_number == floor_number).first()
        if existing:
            raise ValueError(f"Floor {floor_number} already exists in building '{building_id}'.")

        desc = description or f"{floor_number}-Qavat / Floor {floor_number}"
        fl = Floor(building_id=building_id, floor_number=floor_number, description=desc)
        db.add(fl)
        if floor_number > b.total_floors:
            b.total_floors = floor_number
        db.commit()
        db.refresh(fl)
        return fl

    @staticmethod
    def get_floors(db: Session, building_id: str) -> List[Floor]:
        return db.query(Floor).filter(Floor.building_id == building_id).order_by(Floor.floor_number.asc()).all()

    @staticmethod
    def delete_floor(db: Session, floor_id: int) -> bool:
        fl = db.query(Floor).filter(Floor.id == floor_id).first()
        if not fl:
            return False
        db.delete(fl)
        db.commit()
        return True

    # ------------------------------------------------------------------------
    # Apartment Management
    # ------------------------------------------------------------------------

    @staticmethod
    def create_apartment(
        db: Session,
        building_id: str,
        apartment_number: str,
        floor_id: Optional[int] = None,
        floor_number: Optional[int] = None,
        resident_name: Optional[str] = None,
        contact_phone: Optional[str] = None,
        area_sqm: Optional[float] = None
    ) -> Apartment:
        """Creates a single apartment record with automatic floor resolution and audit history."""
        b = db.query(Building).filter(Building.id == building_id).first()
        if not b:
            raise ValueError(f"Building '{building_id}' not found.")

        target_floor = None
        if floor_id:
            target_floor = db.query(Floor).filter(Floor.id == floor_id, Floor.building_id == building_id).first()
        elif floor_number is not None:
            target_floor = db.query(Floor).filter(Floor.building_id == building_id, Floor.floor_number == floor_number).first()
            if not target_floor:
                target_floor = ManagementService.add_floor(db, building_id, floor_number)
        else:
            # Fallback to first floor
            target_floor = db.query(Floor).filter(Floor.building_id == building_id).order_by(Floor.floor_number.asc()).first()
            if not target_floor:
                target_floor = ManagementService.add_floor(db, building_id, 1)

        if not target_floor:
            raise ValueError(f"Could not determine or create floor for apartment in building '{building_id}'.")

        # Check for duplicate apartment number in the building
        apt_num_clean = str(apartment_number).strip()
        existing = db.query(Apartment).filter(
            Apartment.building_id == building_id,
            Apartment.apartment_number == apt_num_clean
        ).first()
        if existing:
            raise ValueError(f"Apartment '{apt_num_clean}' already exists in building '{building_id}'.")

        apt = Apartment(
            building_id=building_id,
            floor_id=target_floor.id,
            apartment_number=apt_num_clean,
            resident_name=resident_name.strip() if resident_name else None,
            contact_phone=contact_phone.strip() if contact_phone else None,
            area_sqm=area_sqm or 75.0
        )
        db.add(apt)
        b.total_apartments = (b.total_apartments or 0) + 1
        db.commit()
        db.refresh(apt)

        # Log creation history
        ManagementService.log_apartment_event(
            db=db,
            apartment_id=apt.id,
            event_type="apartment_created",
            title=f"Apartment {apt.apartment_number} Commissioned",
            description=f"Apartment {apt.apartment_number} registered on floor {target_floor.floor_number} of {b.name}.",
            performed_by="system",
            metadata={"area_sqm": apt.area_sqm, "building_id": building_id}
        )
        return apt

    @staticmethod
    def batch_create_apartments(
        db: Session,
        building_id: str,
        start_apartment: int = 1,
        count_per_floor: int = 4,
        floor_ids: Optional[List[int]] = None,
        area_sqm: float = 75.0
    ) -> List[Apartment]:
        """Provisions a configurable number of apartments per floor across the building."""
        b = db.query(Building).filter(Building.id == building_id).first()
        if not b:
            raise ValueError(f"Building '{building_id}' not found.")

        q_floors = db.query(Floor).filter(Floor.building_id == building_id)
        if floor_ids:
            q_floors = q_floors.filter(Floor.id.in_(floor_ids))
        floors = q_floors.order_by(Floor.floor_number.asc()).all()

        if not floors:
            raise ValueError(f"No floors found for building '{building_id}'. Please add floors first.")

        created_apts = []
        cur_apt_num = start_apartment

        for fl in floors:
            for apt_idx in range(1, count_per_floor + 1):
                # Standard numbering format: Floor 1 -> 101, 102; Floor 2 -> 201...
                apt_label = f"{fl.floor_number * 100 + apt_idx}" if start_apartment >= 100 else f"{cur_apt_num}"
                cur_apt_num += 1

                existing = db.query(Apartment).filter(
                    Apartment.building_id == building_id,
                    Apartment.apartment_number == apt_label
                ).first()
                if not existing:
                    apt = Apartment(
                        building_id=building_id,
                        floor_id=fl.id,
                        apartment_number=apt_label,
                        area_sqm=area_sqm
                    )
                    db.add(apt)
                    created_apts.append(apt)

        db.commit()
        b.total_apartments = db.query(Apartment).filter(Apartment.building_id == building_id).count()
        db.commit()
        return created_apts

    @staticmethod
    def get_apartment_by_id(db: Session, apartment_id: int) -> Optional[Apartment]:
        return db.query(Apartment).filter(Apartment.id == apartment_id).first()

    @staticmethod
    def update_apartment(db: Session, apartment_id: int, updates: Dict[str, Any]) -> Apartment:
        apt = db.query(Apartment).filter(Apartment.id == apartment_id).first()
        if not apt:
            raise ValueError(f"Apartment '{apartment_id}' not found.")

        old_resident = apt.resident_name
        for k, v in updates.items():
            if hasattr(apt, k) and v is not None:
                setattr(apt, k, v)
        apt.updated_at = utc_now()
        db.commit()
        db.refresh(apt)

        # Log resident change if resident was updated
        if "resident_name" in updates and updates["resident_name"] != old_resident:
            ManagementService.log_apartment_event(
                db=db,
                apartment_id=apt.id,
                event_type="resident_updated",
                title="Resident Profile Updated",
                description=f"Resident changed from '{old_resident or 'Vacant'}' to '{apt.resident_name}'.",
                performed_by="operator",
                metadata={"contact_phone": apt.contact_phone}
            )
        return apt

    @staticmethod
    def delete_apartment(db: Session, apartment_id: int) -> bool:
        apt = db.query(Apartment).filter(Apartment.id == apartment_id).first()
        if not apt:
            return False
        bld_id = apt.building_id
        db.delete(apt)
        db.commit()
        # Update building count
        b = db.query(Building).filter(Building.id == bld_id).first()
        if b:
            b.total_apartments = db.query(Apartment).filter(Apartment.building_id == bld_id).count()
            db.commit()
        return True

    # ------------------------------------------------------------------------
    # Subscriber Registration & ID Assignment
    # ------------------------------------------------------------------------

    @staticmethod
    def register_subscriber(
        db: Session,
        full_name: str,
        phone: str,
        subscriber_id: Optional[str] = None,
        account_number: Optional[str] = None,
        email: Optional[str] = None,
        address: Optional[str] = None,
        apartment_id: Optional[int] = None,
        status: str = "active",
        balance: float = 0.0,
        assigned_device_id: Optional[str] = None,
        assigned_ip: Optional[str] = None
    ) -> Subscriber:
        """
        Registers a new subscriber, assigns subscriber IDs, optionally links apartment,
        assigns virtual access devices, and sets IP address with validation.
        """
        if not full_name or not full_name.strip():
            raise ValueError("Subscriber full name is required.")
        if not phone or not phone.strip():
            raise ValueError("Subscriber phone number is required.")

        # Assign or generate Subscriber ID
        sub_id = subscriber_id.strip() if subscriber_id else f"SUB-{random.randint(100000, 999999)}"
        existing_id = db.query(Subscriber).filter(Subscriber.id == sub_id).first()
        if existing_id:
            raise ValueError(f"Subscriber ID '{sub_id}' already exists.")

        # Assign or generate billing account number
        acc_num = account_number.strip() if account_number else f"ACC-UZB-{random.randint(10000, 99999)}"
        existing_acc = db.query(Subscriber).filter(Subscriber.account_number == acc_num).first()
        if existing_acc:
            raise ValueError(f"Account number '{acc_num}' already exists.")

        # Resolve apartment if specified
        resolved_addr = address
        apt = None
        if apartment_id:
            apt = db.query(Apartment).filter(Apartment.id == apartment_id).first()
            if not apt:
                raise ValueError(f"Apartment ID '{apartment_id}' not found.")
            if not resolved_addr:
                b_name = apt.building.name if apt.building else "Building"
                resolved_addr = f"{b_name}, Apt {apt.apartment_number}"
            # Automatically update apartment resident name if empty
            if not apt.resident_name:
                apt.resident_name = full_name.strip()
                apt.contact_phone = phone.strip()

        # Validate IP if specified
        clean_ip = None
        if assigned_ip and assigned_ip.strip():
            clean_ip = assigned_ip.strip()
            validate_ipv4(clean_ip)

        sub = Subscriber(
            id=sub_id,
            account_number=acc_num,
            full_name=full_name.strip(),
            phone=phone.strip(),
            email=email.strip() if email else None,
            address=resolved_addr.strip() if resolved_addr else None,
            apartment_id=apartment_id,
            status=status if status in ("active", "suspended", "terminated") else "active",
            balance=float(balance),
            assigned_device_id=assigned_device_id.strip() if assigned_device_id else None,
            assigned_ip=clean_ip
        )
        db.add(sub)
        db.commit()
        db.refresh(sub)

        # If apartment is assigned, record history
        if apt:
            ManagementService.log_apartment_event(
                db=db,
                apartment_id=apt.id,
                event_type="resident_registered",
                title=f"Subscriber Registered: {sub.full_name}",
                description=f"Subscriber {sub.full_name} (ID: {sub.id}, Acc: {sub.account_number}) assigned to Apt {apt.apartment_number}.",
                subscriber_id=sub.id,
                performed_by="operator",
                metadata={"account_number": sub.account_number, "phone": sub.phone}
            )

        # If a virtual access device was specified, bind it
        if assigned_device_id:
            ManagementService.assign_virtual_access_device(
                db=db,
                subscriber_id=sub.id,
                apartment_id=apartment_id,
                device_id=assigned_device_id
            )

        return sub

    @staticmethod
    def assign_subscriber_id(db: Session, subscriber_id: str, new_subscriber_id: str) -> Subscriber:
        """Assigns or updates a subscriber ID explicitly."""
        sub = db.query(Subscriber).filter(Subscriber.id == subscriber_id).first()
        if not sub:
            raise ValueError(f"Subscriber '{subscriber_id}' not found.")

        target_new = new_subscriber_id.strip()
        if target_new == subscriber_id:
            return sub

        existing = db.query(Subscriber).filter(Subscriber.id == target_new).first()
        if existing:
            raise ValueError(f"Subscriber ID '{target_new}' is already taken.")

        old_id = sub.id
        sub.id = target_new
        sub.updated_at = utc_now()

        # Update subtending ONUs and meters
        db.query(OpticalOnu).filter(OpticalOnu.subscriber_id == old_id).update({OpticalOnu.subscriber_id: target_new})
        db.query(WaterMeter).filter(WaterMeter.subscriber_id == old_id).update({WaterMeter.subscriber_id: target_new})

        db.commit()
        db.refresh(sub)

        if sub.apartment_id:
            ManagementService.log_apartment_event(
                db=db,
                apartment_id=sub.apartment_id,
                event_type="subscriber_assigned",
                title="Subscriber ID Reassigned",
                description=f"Subscriber ID changed from '{old_id}' to '{target_new}'.",
                subscriber_id=sub.id,
                performed_by="operator"
            )
        return sub

    @staticmethod
    def update_subscriber(db: Session, subscriber_id: str, updates: Dict[str, Any]) -> Subscriber:
        sub = db.query(Subscriber).filter(Subscriber.id == subscriber_id).first()
        if not sub:
            raise ValueError(f"Subscriber '{subscriber_id}' not found.")

        for k, v in updates.items():
            if hasattr(sub, k) and v is not None:
                if k == "assigned_ip" and v:
                    validate_ipv4(v)
                setattr(sub, k, v)

        sub.updated_at = utc_now()
        db.commit()
        db.refresh(sub)
        return sub

    @staticmethod
    def delete_subscriber(db: Session, subscriber_id: str) -> bool:
        sub = db.query(Subscriber).filter(Subscriber.id == subscriber_id).first()
        if not sub:
            return False
        # Unlink attached ONUs and meters
        db.query(OpticalOnu).filter(OpticalOnu.subscriber_id == subscriber_id).update({OpticalOnu.subscriber_id: None})
        db.query(WaterMeter).filter(WaterMeter.subscriber_id == subscriber_id).update({WaterMeter.subscriber_id: None})
        db.delete(sub)
        db.commit()
        return True

    # ------------------------------------------------------------------------
    # Search and Filter Subscribers
    # ------------------------------------------------------------------------

    @staticmethod
    def search_and_filter_subscribers(
        db: Session,
        search: Optional[str] = None,
        status: Optional[str] = None,
        building_id: Optional[str] = None,
        district: Optional[str] = None,
        has_device: Optional[bool] = None,
        has_apartment: Optional[bool] = None
    ) -> List[Subscriber]:
        """
        Searches subscribers with rich filters: text search, status, building,
        district, and device attachment status.
        """
        q = db.query(Subscriber)

        if status:
            q = q.filter(Subscriber.status == status)

        if building_id or district or has_apartment is not None:
            q = q.outerjoin(Apartment, Subscriber.apartment_id == Apartment.id)
            if building_id:
                q = q.filter(Apartment.building_id == building_id)
            if district:
                q = q.outerjoin(Building, Apartment.building_id == Building.id).filter(Building.district == district)
            if has_apartment is True:
                q = q.filter(Subscriber.apartment_id.isnot(None))
            elif has_apartment is False:
                q = q.filter(Subscriber.apartment_id.is_(None))

        if has_device is True:
            q = q.filter(Subscriber.assigned_device_id.isnot(None))
        elif has_device is False:
            q = q.filter(Subscriber.assigned_device_id.is_(None))

        if search and search.strip():
            s = f"%{search.strip()}%"
            q = q.filter(
                (Subscriber.full_name.ilike(s)) |
                (Subscriber.account_number.ilike(s)) |
                (Subscriber.id.ilike(s)) |
                (Subscriber.phone.ilike(s)) |
                (Subscriber.email.ilike(s))
            )

        return q.order_by(Subscriber.created_at.asc()).all()

    @staticmethod
    def get_subscriber_detail(db: Session, subscriber_id: str) -> Dict[str, Any]:
        """Compiles a comprehensive 360-degree dossier for an individual subscriber."""
        sub = db.query(Subscriber).filter(Subscriber.id == subscriber_id).first()
        if not sub:
            raise ValueError(f"Subscriber '{subscriber_id}' not found.")

        # Apartment information
        apt_data = None
        building_data = None
        history_data = []
        if sub.apartment:
            apt = sub.apartment
            bld = apt.building
            fl = apt.floor
            apt_data = {
                "apartment_id": apt.id,
                "apartment_number": apt.apartment_number,
                "area_sqm": apt.area_sqm,
                "floor_number": fl.floor_number if fl else 1,
                "floor_description": fl.description if fl else None,
                "building_id": bld.id if bld else None,
                "building_name": bld.name if bld else None,
                "district": bld.district if bld else None,
                "address": bld.address if bld else None
            }
            # Retrieve recent apartment history
            for h in apt.history[:10]:
                history_data.append({
                    "id": h.id,
                    "event_type": h.event_type,
                    "title": h.title,
                    "description": h.description,
                    "performed_by": h.performed_by,
                    "created_at": h.created_at.isoformat() if h.created_at else None
                })

        # Assigned virtual network access device (ONU or Concentrator)
        device_data = None
        onu = None
        if sub.assigned_device_id:
            onu = db.query(OpticalOnu).filter(OpticalOnu.id == sub.assigned_device_id).first()
        elif sub.optical_onus:
            onu = sub.optical_onus[0]

        if onu:
            budget = calculate_optical_budget(
                tx_power_dbm=4.5,
                distance_km=onu.fiber_distance_km or 2.0,
                splitter_ratio=onu.splitter_ratio or "1:32"
            )
            device_data = {
                "device_id": onu.id,
                "device_type": "optical_onu",
                "serial_number": onu.serial_number,
                "model": onu.model,
                "vendor": onu.vendor,
                "status": onu.status,
                "ip_address": onu.ip_address,
                "mac_address": onu.mac_address,
                "rx_optical_power_dbm": onu.rx_optical_power_dbm,
                "signal_health": budget["signal_health"],
                "signal_health_label": budget["signal_health_label"],
                "splitter_ratio": onu.splitter_ratio,
                "fiber_distance_km": onu.fiber_distance_km,
                "olt_id": onu.olt_id,
                "pon_port_id": onu.pon_port_id,
                "ethernet_ports": onu.get_ethernet_ports(),
                "wifi_config": onu.get_wifi_config(),
                "is_simulated": True
            }

        # Water meters
        meters_data = []
        for m in sub.water_meters:
            meters_data.append({
                "id": m.id,
                "meter_number": m.meter_number,
                "meter_type": m.meter_type,
                "diameter_mm": m.diameter_mm,
                "status": m.status,
                "initial_reading": m.initial_reading,
                "current_reading": m.current_reading,
                "battery_level": m.battery_level,
                "last_reading_at": m.last_reading_at.isoformat() if m.last_reading_at else None
            })

        return {
            "id": sub.id,
            "account_number": sub.account_number,
            "full_name": sub.full_name,
            "phone": sub.phone,
            "email": sub.email,
            "address": sub.address,
            "status": sub.status,
            "balance": sub.balance,
            "apartment_id": sub.apartment_id,
            "apartment_details": apt_data,
            "assigned_device_id": sub.assigned_device_id,
            "assigned_ip": sub.assigned_ip,
            "virtual_access_device": device_data,
            "water_meters": meters_data,
            "history": history_data,
            "created_at": sub.created_at.isoformat() if sub.created_at else None
        }

    # ------------------------------------------------------------------------
    # Virtual Network Access Device & IP Assignment
    # ------------------------------------------------------------------------

    @staticmethod
    def assign_virtual_access_device(
        db: Session,
        device_id: str,
        subscriber_id: Optional[str] = None,
        apartment_id: Optional[int] = None,
        device_type: str = "onu"
    ) -> Dict[str, Any]:
        """
        Binds a virtual network access device (GPON ONU or Concentrator)
        to a subscriber and/or apartment.
        """
        sub = None
        if subscriber_id:
            sub = db.query(Subscriber).filter(Subscriber.id == subscriber_id).first()
            if not sub:
                raise ValueError(f"Subscriber '{subscriber_id}' not found.")

        apt = None
        if apartment_id:
            apt = db.query(Apartment).filter(Apartment.id == apartment_id).first()
        elif sub and sub.apartment_id:
            apt = db.query(Apartment).filter(Apartment.id == sub.apartment_id).first()

        dev_name = device_id
        dev_ip = None

        if device_type == "onu":
            onu = db.query(OpticalOnu).filter(OpticalOnu.id == device_id).first()
            if not onu:
                raise ValueError(f"Optical ONU '{device_id}' not found.")

            onu.subscriber_id = sub.id if sub else onu.subscriber_id
            if apt:
                onu.apartment_id = apt.id
                onu.building_id = apt.building_id
            dev_name = onu.name
            dev_ip = onu.ip_address

            if sub:
                sub.assigned_device_id = onu.id
                if not sub.assigned_ip and dev_ip:
                    sub.assigned_ip = dev_ip

            db.commit()
            db.refresh(onu)
        else:
            acc = db.query(AccessDevice).filter(AccessDevice.id == device_id).first()
            if not acc:
                raise ValueError(f"Access Device '{device_id}' not found.")
            if apt:
                acc.building_id = apt.building_id
            dev_name = acc.name
            dev_ip = acc.ip_address

            if sub:
                sub.assigned_device_id = acc.id
                if not sub.assigned_ip and dev_ip:
                    sub.assigned_ip = dev_ip
            db.commit()

        # Log apartment history event
        if apt:
            ManagementService.log_apartment_event(
                db=db,
                apartment_id=apt.id,
                event_type="device_assigned",
                title="Virtual Access Device Assigned",
                description=f"Device '{dev_name}' (ID: {device_id}) bound to Apartment {apt.apartment_number}.",
                subscriber_id=sub.id if sub else None,
                performed_by="operator",
                metadata={"device_id": device_id, "device_type": device_type, "ip_address": dev_ip}
            )

        return {
            "success": True,
            "device_id": device_id,
            "device_name": dev_name,
            "device_type": device_type,
            "subscriber_id": sub.id if sub else None,
            "apartment_id": apt.id if apt else None,
            "ip_address": dev_ip,
            "is_simulated": True
        }

    @staticmethod
    def assign_ip_address(
        db: Session,
        subscriber_id: Optional[str] = None,
        apartment_id: Optional[int] = None,
        ip_address: Optional[str] = None,
        subnet_cidr: str = "10.0.2.0/24",
        gateway_ip: str = "10.0.2.1"
    ) -> Dict[str, Any]:
        """
        Assigns a valid IPv4 address to a subscriber / apartment's virtual access device.
        If ip_address is omitted, automatically allocates next available host from subnet.
        """
        sub = None
        if subscriber_id:
            sub = db.query(Subscriber).filter(Subscriber.id == subscriber_id).first()
            if not sub:
                raise ValueError(f"Subscriber '{subscriber_id}' not found.")

        apt = None
        if apartment_id:
            apt = db.query(Apartment).filter(Apartment.id == apartment_id).first()
        elif sub and sub.apartment_id:
            apt = db.query(Apartment).filter(Apartment.id == sub.apartment_id).first()

        # Allocate or validate IP
        allocated_ip = ip_address
        sub_info = calculate_subnet(subnet_cidr)

        if allocated_ip:
            allocated_ip = allocated_ip.strip()
            validate_ipv4(allocated_ip)
            if not is_ip_in_subnet(allocated_ip, subnet_cidr):
                raise ValueError(f"IP address '{allocated_ip}' is outside subnet '{subnet_cidr}'.")
            if allocated_ip in (sub_info["network_address"], sub_info["broadcast_address"], gateway_ip):
                raise ValueError(f"IP address '{allocated_ip}' is reserved (network/broadcast/gateway).")
        else:
            # Auto-allocate from pool
            used_ips = {s.assigned_ip for s in db.query(Subscriber).filter(Subscriber.assigned_ip.isnot(None)).all()}
            used_ips.update({o.ip_address for o in db.query(OpticalOnu).filter(OpticalOnu.ip_address.isnot(None)).all()})
            used_ips.add(gateway_ip)

            start_int = ip_to_int(sub_info["first_usable_ip"])
            end_int = ip_to_int(sub_info["last_usable_ip"])
            for cand_int in range(start_int + 10, end_int + 1):  # offset 10 to reserve gateway/infra
                cand_ip = int_to_ip(cand_int)
                if cand_ip not in used_ips:
                    allocated_ip = cand_ip
                    break

            if not allocated_ip:
                raise ValueError(f"Subnet pool '{subnet_cidr}' has no available IP addresses.")

        # Apply to subscriber
        if sub:
            sub.assigned_ip = allocated_ip

        # Apply to assigned ONU
        onu = None
        if sub and sub.assigned_device_id:
            onu = db.query(OpticalOnu).filter(OpticalOnu.id == sub.assigned_device_id).first()
        elif apt and apt.optical_onus:
            onu = apt.optical_onus[0]

        if onu:
            onu.ip_address = allocated_ip
            # Sync with network simulator node if present
            if onu.id in network_simulator.nodes:
                network_simulator.nodes[onu.id]["ip_address"] = allocated_ip

        db.commit()

        # Log apartment event
        if apt:
            ManagementService.log_apartment_event(
                db=db,
                apartment_id=apt.id,
                event_type="ip_assigned",
                title="IPv4 Address Configured",
                description=f"Assigned IPv4 address {allocated_ip} (GW: {gateway_ip}, Subnet: {subnet_cidr}).",
                subscriber_id=sub.id if sub else None,
                performed_by="operator",
                metadata={"ip_address": allocated_ip, "subnet_cidr": subnet_cidr, "gateway_ip": gateway_ip}
            )

        return {
            "success": True,
            "ip_address": allocated_ip,
            "subnet_mask": sub_info["subnet_mask"],
            "subnet_cidr": subnet_cidr,
            "gateway_ip": gateway_ip,
            "subscriber_id": sub.id if sub else None,
            "apartment_id": apt.id if apt else None,
            "device_id": onu.id if onu else (sub.assigned_device_id if sub else None),
            "is_simulated": True
        }

    # ------------------------------------------------------------------------
    # Connect Apartment to Virtual Access Topology
    # ------------------------------------------------------------------------

    @staticmethod
    def connect_apartment_to_access_topology(
        db: Session,
        apartment_id: int,
        olt_id: str = "olt-dma1-core",
        pon_port_id: str = "olt-dma1-core-pon1",
        onu_model: str = "EchoLife EG8145V5 GPON ONT",
        onu_vendor: str = "Huawei",
        onu_serial_number: Optional[str] = None,
        fiber_distance_km: float = 1.8,
        splitter_ratio: str = "1:32",
        ip_address: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Integrates an apartment into the virtual optical access topology by
        provisioning/linking a GPON ONU, configuring passive optical path budget,
        assigning IP address, and synchronizing with the Network Simulator.
        """
        apt = db.query(Apartment).filter(Apartment.id == apartment_id).first()
        if not apt:
            raise ValueError(f"Apartment '{apartment_id}' not found.")

        bld = apt.building
        fl = apt.floor
        sub = apt.subscribers[0] if apt.subscribers else None

        # Check or provision ONU
        onu_id = f"onu-bld{bld.id.lower()}-apt{apt.apartment_number}"
        onu = db.query(OpticalOnu).filter(OpticalOnu.id == onu_id).first()

        clean_serial = onu_serial_number.strip() if onu_serial_number else f"HWTC-7F41A{apt.apartment_number.zfill(4)}"
        clean_ip = ip_address.strip() if ip_address else f"10.0.2.{100 + (apt.id % 120)}"

        # Compute optical budget
        port = db.query(OpticalPonPort).filter(OpticalPonPort.id == pon_port_id).first()
        tx_pow = port.tx_optical_power_dbm if port else 4.5
        budget = calculate_optical_budget(
            tx_power_dbm=tx_pow,
            distance_km=fiber_distance_km,
            splitter_ratio=splitter_ratio
        )

        if not onu:
            onu = OpticalOnu(
                id=onu_id,
                serial_number=clean_serial,
                loid=f"loid-apt{apt.apartment_number}",
                name=f"ONT-{bld.name[:12]}-Apt{apt.apartment_number}",
                model=onu_model,
                vendor=onu_vendor,
                onu_type="ftth_residential",
                olt_id=olt_id,
                pon_port_id=pon_port_id,
                subscriber_id=sub.id if sub else None,
                building_id=bld.id,
                apartment_id=apt.id,
                fiber_distance_km=fiber_distance_km,
                splitter_ratio=splitter_ratio,
                rx_optical_power_dbm=budget["rx_optical_power_dbm"],
                tx_optical_power_dbm=2.2,
                optical_loss_db=budget["total_optical_loss_db"],
                added_attenuation_db=0.0,
                status="online",
                ip_address=clean_ip,
                mac_address=f"52:54:00:88:{hex(apt.id % 256)[2:].zfill(2)}:{hex((apt.id * 3) % 256)[2:].zfill(2)}",
                is_simulated=True
            )
            # Default Ethernet ports & Wi-Fi
            onu.set_ethernet_ports([
                {"port": "GE1", "status": "up", "speed_mbps": 1000, "vlan_id": 40, "connected_device": "Resident PC"},
                {"port": "GE2", "status": "up", "speed_mbps": 1000, "vlan_id": 40, "connected_device": "Smart TV"},
                {"port": "GE3", "status": "down", "speed_mbps": 100, "vlan_id": 10, "connected_device": "Unconnected"},
                {"port": "GE4", "status": "down", "speed_mbps": 100, "vlan_id": 1, "connected_device": "Unconnected"}
            ])
            onu.set_wifi_config({
                "enabled": True,
                "ssid": f"NETWATER-Fiber-Apt{apt.apartment_number}",
                "standards": "802.11ax (Wi-Fi 6) & 802.11ac",
                "bands": "2.4 GHz / 5.0 GHz Dual-Band Concurrent",
                "channel_2g": 6,
                "channel_5g": 36,
                "channel_width": "80 MHz",
                "security": "WPA3-Personal / WPA2-PSK",
                "tx_power_percent": 100,
                "connected_clients_count": random.randint(2, 6)
            })
            db.add(onu)
        else:
            onu.olt_id = olt_id
            onu.pon_port_id = pon_port_id
            onu.fiber_distance_km = fiber_distance_km
            onu.splitter_ratio = splitter_ratio
            onu.rx_optical_power_dbm = budget["rx_optical_power_dbm"]
            onu.optical_loss_db = budget["total_optical_loss_db"]
            onu.ip_address = clean_ip
            onu.status = "online"
            if sub:
                onu.subscriber_id = sub.id

        db.commit()
        db.refresh(onu)

        # Update subscriber references
        if sub:
            sub.assigned_device_id = onu.id
            sub.assigned_ip = onu.ip_address
            db.commit()

        # Synchronize with Network Simulator topology
        network_simulator.nodes[onu.id] = {
            "id": onu.id,
            "name": onu.name,
            "node_type": "onu",
            "ip_address": onu.ip_address,
            "subnet_mask": "255.255.255.0",
            "gateway_ip": "10.0.2.1",
            "mac_address": onu.mac_address,
            "protocol": "GPON-ODN",
            "status": "online",
            "rx_optical_power_dbm": onu.rx_optical_power_dbm,
            "signal_health": budget["signal_health"],
            "cpu_load": 12.0,
            "memory_load": 22.0,
            "pos_x": 220,
            "pos_y": 380,
            "is_simulated": True
        }
        network_simulator._init_node_ports(onu.id)
        fiber_link_id = f"odn-{olt_id}-{onu.id}"
        network_simulator.links[fiber_link_id] = {
            "id": fiber_link_id,
            "source_node_id": olt_id,
            "target_node_id": onu.id,
            "source_port_id": "eth1",
            "target_port_id": "eth0",
            "link_type": "passive_optical_fiber",
            "bandwidth_kbps": 1244000.0,
            "status": "healthy",
            "distance_km": onu.fiber_distance_km,
            "splitter_ratio": onu.splitter_ratio,
            "rx_optical_power_dbm": onu.rx_optical_power_dbm,
            "latency_ms": round(1.5 + (onu.fiber_distance_km or 1.0) * 0.005, 2),
            "packet_loss_pct": 0.0,
            "jitter_ms": 0.2,
            "is_simulated": True
        }
        network_simulator._recompute_reachability()

        # Log event in ApartmentHistory
        ManagementService.log_apartment_event(
            db=db,
            apartment_id=apt.id,
            event_type="topology_connected",
            title="Connected to Virtual Access Topology",
            description=f"Apartment {apt.apartment_number} connected via GPON ONU {onu.serial_number} to {olt_id} ({budget['signal_health_label']}).",
            subscriber_id=sub.id if sub else None,
            performed_by="system",
            metadata={
                "device_id": onu.id,
                "olt_id": olt_id,
                "pon_port_id": pon_port_id,
                "rx_optical_power_dbm": onu.rx_optical_power_dbm,
                "ip_address": onu.ip_address
            }
        )

        return {
            "apartment_id": apt.id,
            "apartment_number": apt.apartment_number,
            "building_id": bld.id,
            "building_name": bld.name,
            "subscriber_id": sub.id if sub else None,
            "subscriber_name": sub.full_name if sub else None,
            "connection_status": "connected",
            "optical_path": {
                "olt_id": olt_id,
                "pon_port_id": pon_port_id,
                "splitter_ratio": splitter_ratio,
                "distance_km": fiber_distance_km,
                "rx_optical_power_dbm": budget["rx_optical_power_dbm"],
                "optical_loss_db": budget["total_optical_loss_db"],
                "signal_health": budget["signal_health"],
                "signal_health_label": budget["signal_health_label"]
            },
            "virtual_device": {
                "id": onu.id,
                "serial_number": onu.serial_number,
                "model": onu.model,
                "vendor": onu.vendor,
                "ip_address": onu.ip_address,
                "mac_address": onu.mac_address,
                "status": onu.status
            },
            "is_simulated": True
        }

    @staticmethod
    def get_apartment_access_topology(db: Session, apartment_id: int) -> Dict[str, Any]:
        """Traces the complete hierarchical optical and network access topology for an apartment."""
        apt = db.query(Apartment).filter(Apartment.id == apartment_id).first()
        if not apt:
            raise ValueError(f"Apartment '{apartment_id}' not found.")

        bld = apt.building
        fl = apt.floor
        sub = apt.subscribers[0] if apt.subscribers else None
        onu = apt.optical_onus[0] if apt.optical_onus else None

        if not onu:
            return {
                "apartment_id": apt.id,
                "apartment_number": apt.apartment_number,
                "building_id": bld.id,
                "building_name": bld.name,
                "connection_status": "disconnected",
                "message": "No virtual optical access device attached to this apartment.",
                "is_simulated": True
            }

        port = db.query(OpticalPonPort).filter(OpticalPonPort.id == onu.pon_port_id).first()
        olt = db.query(OpticalOlt).filter(OpticalOlt.id == onu.olt_id).first()
        budget = calculate_optical_budget(
            tx_power_dbm=port.tx_optical_power_dbm if port else 4.5,
            distance_km=onu.fiber_distance_km or 2.0,
            splitter_ratio=onu.splitter_ratio or "1:32",
            added_attenuation_db=onu.added_attenuation_db or 0.0
        )

        return {
            "apartment_id": apt.id,
            "apartment_number": apt.apartment_number,
            "building_id": bld.id,
            "building_name": bld.name,
            "floor_number": fl.floor_number if fl else 1,
            "subscriber_id": sub.id if sub else None,
            "subscriber_name": sub.full_name if sub else None,
            "connection_status": "connected" if onu.status == "online" else "faulted",
            "optical_path": {
                "olt_id": olt.id if olt else onu.olt_id,
                "olt_name": olt.name if olt else "Core OLT",
                "olt_ip": olt.management_ip if olt else "10.0.1.20",
                "pon_port_id": port.id if port else onu.pon_port_id,
                "pon_port_number": port.port_number if port else "PON 1/1",
                "splitter_ratio": onu.splitter_ratio,
                "fiber_distance_km": onu.fiber_distance_km,
                "rx_optical_power_dbm": onu.rx_optical_power_dbm,
                "optical_loss_db": onu.optical_loss_db,
                "signal_health": budget["signal_health"],
                "signal_health_label": budget["signal_health_label"],
                "signal_health_color": budget["signal_health_color"]
            },
            "virtual_device": {
                "id": onu.id,
                "serial_number": onu.serial_number,
                "model": onu.model,
                "ip_address": onu.ip_address,
                "mac_address": onu.mac_address,
                "status": onu.status,
                "ethernet_ports": onu.get_ethernet_ports(),
                "wifi_config": onu.get_wifi_config()
            },
            "is_simulated": True
        }

    # ------------------------------------------------------------------------
    # Apartment History Logging & Query
    # ------------------------------------------------------------------------

    @staticmethod
    def log_apartment_event(
        db: Session,
        apartment_id: int,
        event_type: str,
        title: str,
        description: Optional[str] = None,
        subscriber_id: Optional[str] = None,
        performed_by: str = "system",
        metadata: Optional[Dict[str, Any]] = None
    ) -> ApartmentHistory:
        """Appends an immutable audit and lifecycle event to the apartment history log."""
        hist = ApartmentHistory(
            apartment_id=apartment_id,
            event_type=event_type,
            title=title.strip(),
            description=description.strip() if description else None,
            subscriber_id=subscriber_id,
            performed_by=performed_by,
            metadata_json=json.dumps(metadata or {})
        )
        db.add(hist)
        db.commit()
        db.refresh(hist)
        return hist

    @staticmethod
    def get_apartment_history(db: Session, apartment_id: int) -> Dict[str, Any]:
        """Returns the full chronological lifecycle event history for an apartment."""
        apt = db.query(Apartment).filter(Apartment.id == apartment_id).first()
        if not apt:
            raise ValueError(f"Apartment '{apartment_id}' not found.")

        events = db.query(ApartmentHistory).filter(
            ApartmentHistory.apartment_id == apartment_id
        ).order_by(ApartmentHistory.created_at.desc()).all()

        history_items = []
        for e in events:
            sub_name = e.subscriber.full_name if e.subscriber else None
            history_items.append({
                "id": e.id,
                "apartment_id": e.apartment_id,
                "event_type": e.event_type,
                "title": e.title,
                "description": e.description,
                "subscriber_id": e.subscriber_id,
                "subscriber_name": sub_name,
                "performed_by": e.performed_by,
                "metadata": e.get_metadata(),
                "created_at": e.created_at.isoformat() if e.created_at else None
            })

        return {
            "apartment_id": apt.id,
            "apartment_number": apt.apartment_number,
            "building_id": apt.building_id,
            "building_name": apt.building.name if apt.building else "Building",
            "total_events": len(history_items),
            "history": history_items
        }

    # ------------------------------------------------------------------------
    # Sample Data Generator: 5-Floor Building with 20 Apartments
    # ------------------------------------------------------------------------

    @staticmethod
    def seed_five_floor_building_sample_data(db: Session) -> Dict[str, Any]:
        """
        Creates or updates a complete realistic 5-floor building with 20 apartments,
        20 subscribers, assigned virtual GPON ONUs, IP addresses, water meters,
        and populated apartment event history stored in SQLite.
        """
        logger.info("Provisioning realistic sample data for 5-floor building with 20 apartments...")
        ManagementService.ensure_management_schema(db)

        # 1. Building BLD-01 (Navoiy Residence Tower A)
        bld = db.query(Building).filter(Building.id == "BLD-01").first()
        if not bld:
            bld = Building(
                id="BLD-01",
                name="Navoiy Residence Tower A",
                address="Alisher Navoiy ko'chasi, 45-uy",
                district="DMA-1 Center",
                total_floors=5,
                total_apartments=20,
                gps_lat=41.311081,
                gps_lng=69.240562
            )
            db.add(bld)
            db.commit()
            db.refresh(bld)
        else:
            bld.total_floors = 5
            bld.total_apartments = 20
            db.commit()

        # 2. Ensure 5 Floors exist
        floor_map: Dict[int, Floor] = {}
        for fn in range(1, 6):
            fl = db.query(Floor).filter(Floor.building_id == "BLD-01", Floor.floor_number == fn).first()
            if not fl:
                fl = Floor(
                    building_id="BLD-01",
                    floor_number=fn,
                    description=f"{fn}-Qavat / Residential Floor {fn}"
                )
                db.add(fl)
                db.commit()
                db.refresh(fl)
            floor_map[fn] = fl

        # 3. Canonical 20-Apartment Master Specification (4 apartments per floor)
        # Realistic resident demographics, areas, phone numbers
        residents_spec = [
            # Floor 1
            {"fn": 1, "apt": "101", "name": "Anvar Rahimov", "phone": "+998901234510", "area": 76.5, "acc": "ACC-UZB-99101", "sub": "SUB-100101", "ip": "10.0.2.101", "onu": "onu-b1-apt101", "dist": 1.4, "split": "1:32"},
            {"fn": 1, "apt": "102", "name": "Sardor Umarov", "phone": "+998901234511", "area": 64.0, "acc": "ACC-UZB-99102", "sub": "SUB-100102", "ip": "10.0.2.102", "onu": "onu-b1-apt102", "dist": 1.5, "split": "1:32"},
            {"fn": 1, "apt": "103", "name": "Nodira Karimova", "phone": "+998901234513", "area": 82.0, "acc": "ACC-UZB-99103", "sub": "SUB-100103", "ip": "10.0.2.103", "onu": "onu-b1-apt103", "dist": 1.5, "split": "1:32"},
            {"fn": 1, "apt": "104", "name": "Javohir Alimov", "phone": "+998901234514", "area": 54.0, "acc": "ACC-UZB-99104", "sub": "SUB-100104", "ip": "10.0.2.104", "onu": "onu-b1-apt104", "dist": 1.6, "split": "1:32"},
            # Floor 2
            {"fn": 2, "apt": "201", "name": "Nilufar Karimova", "phone": "+998901234512", "area": 92.0, "acc": "ACC-UZB-99201", "sub": "SUB-100201", "ip": "10.0.2.105", "onu": "onu-b1-apt201", "dist": 1.6, "split": "1:32"},
            {"fn": 2, "apt": "202", "name": "Bobur Mirzayev", "phone": "+998901234515", "area": 74.0, "acc": "ACC-UZB-99202", "sub": "SUB-100202", "ip": "10.0.2.106", "onu": "onu-b1-apt202", "dist": 1.7, "split": "1:32"},
            {"fn": 2, "apt": "203", "name": "Malika Yusupova", "phone": "+998901234516", "area": 88.5, "acc": "ACC-UZB-99203", "sub": "SUB-100203", "ip": "10.0.2.107", "onu": "onu-b1-apt203", "dist": 1.7, "split": "1:32"},
            {"fn": 2, "apt": "204", "name": "Temur Mahmudov", "phone": "+998901234517", "area": 62.0, "acc": "ACC-UZB-99204", "sub": "SUB-100204", "ip": "10.0.2.108", "onu": "onu-b1-apt204", "dist": 1.8, "split": "1:32"},
            # Floor 3
            {"fn": 3, "apt": "301", "name": "Gulnora Ergasheva", "phone": "+998901234518", "area": 76.5, "acc": "ACC-UZB-99301", "sub": "SUB-100301", "ip": "10.0.2.109", "onu": "onu-b1-apt301", "dist": 1.8, "split": "1:32"},
            {"fn": 3, "apt": "302", "name": "Otabek Saidov", "phone": "+998901234519", "area": 64.0, "acc": "ACC-UZB-99302", "sub": "SUB-100302", "ip": "10.0.2.110", "onu": "onu-b1-apt302", "dist": 1.9, "split": "1:32"},
            {"fn": 3, "apt": "303", "name": "Dildora Tursunova", "phone": "+998901234520", "area": 85.0, "acc": "ACC-UZB-99303", "sub": "SUB-100303", "ip": "10.0.2.111", "onu": "onu-b1-apt303", "dist": 1.9, "split": "1:32"},
            {"fn": 3, "apt": "304", "name": "Shaxzod Bekmurodov", "phone": "+998901234521", "area": 58.0, "acc": "ACC-UZB-99304", "sub": "SUB-100304", "ip": "10.0.2.112", "onu": "onu-b1-apt304", "dist": 2.0, "split": "1:32"},
            # Floor 4
            {"fn": 4, "apt": "401", "name": "Ziyoda Xudoyberdiyeva", "phone": "+998901234522", "area": 92.0, "acc": "ACC-UZB-99401", "sub": "SUB-100401", "ip": "10.0.2.113", "onu": "onu-b1-apt401", "dist": 2.0, "split": "1:32"},
            {"fn": 4, "apt": "402", "name": "Farxod Qodirov", "phone": "+998901234523", "area": 74.0, "acc": "ACC-UZB-99402", "sub": "SUB-100402", "ip": "10.0.2.114", "onu": "onu-b1-apt402", "dist": 2.1, "split": "1:32"},
            {"fn": 4, "apt": "403", "name": "Kamola Rustamova", "phone": "+998901234524", "area": 80.0, "acc": "ACC-UZB-99403", "sub": "SUB-100403", "ip": "10.0.2.115", "onu": "onu-b1-apt403", "dist": 2.1, "split": "1:32"},
            {"fn": 4, "apt": "404", "name": "Bekzod Shukurov", "phone": "+998901234525", "area": 66.0, "acc": "ACC-UZB-99404", "sub": "SUB-100404", "ip": "10.0.2.116", "onu": "onu-b1-apt404", "dist": 2.2, "split": "1:32"},
            # Floor 5 (Penthouses & High-Floor Suites)
            {"fn": 5, "apt": "501", "name": "Akmal Fayziyev", "phone": "+998901234526", "area": 118.0, "acc": "ACC-UZB-99501", "sub": "SUB-100501", "ip": "10.0.2.117", "onu": "onu-b1-apt501", "dist": 2.2, "split": "1:16"},
            {"fn": 5, "apt": "502", "name": "Sevara Abdullayeva", "phone": "+998901234527", "area": 112.0, "acc": "ACC-UZB-99502", "sub": "SUB-100502", "ip": "10.0.2.118", "onu": "onu-b1-apt502", "dist": 2.3, "split": "1:16"},
            {"fn": 5, "apt": "503", "name": "Ulug'bek Norov", "phone": "+998901234528", "area": 95.0, "acc": "ACC-UZB-99503", "sub": "SUB-100503", "ip": "10.0.2.119", "onu": "onu-b1-apt503", "dist": 2.3, "split": "1:16"},
            {"fn": 5, "apt": "504", "name": "Madina Jalilova", "phone": "+998901234529", "area": 70.0, "acc": "ACC-UZB-99504", "sub": "SUB-100504", "ip": "10.0.2.120", "onu": "onu-b1-apt504", "dist": 2.4, "split": "1:16"}
        ]

        total_seeded_apartments = 0
        total_seeded_subscribers = 0
        total_seeded_devices = 0

        for spec in residents_spec:
            fl = floor_map[spec["fn"]]

            # 3a. Apartment
            apt = db.query(Apartment).filter(
                Apartment.building_id == "BLD-01",
                Apartment.apartment_number == spec["apt"]
            ).first()

            if not apt:
                apt = Apartment(
                    building_id="BLD-01",
                    floor_id=fl.id,
                    apartment_number=spec["apt"],
                    resident_name=spec["name"],
                    contact_phone=spec["phone"],
                    area_sqm=spec["area"]
                )
                db.add(apt)
                db.commit()
                db.refresh(apt)
                total_seeded_apartments += 1
            else:
                apt.resident_name = spec["name"]
                apt.contact_phone = spec["phone"]
                apt.area_sqm = spec["area"]
                apt.floor_id = fl.id
                db.commit()

            # 3b. Subscriber
            sub = db.query(Subscriber).filter(Subscriber.id == spec["sub"]).first()
            clean_email_prefix = spec["name"].lower().replace(" ", ".").replace("'", "")
            if not sub:
                sub = Subscriber(
                    id=spec["sub"],
                    account_number=spec["acc"],
                    full_name=spec["name"],
                    phone=spec["phone"],
                    email=f"{clean_email_prefix}@netwater.uz",
                    address=f"Navoiy Residence Tower A, Apt {spec['apt']}",
                    apartment_id=apt.id,
                    status="active",
                    balance=round(random.uniform(50000.0, 350000.0), 2),
                    assigned_device_id=spec["onu"],
                    assigned_ip=spec["ip"]
                )
                db.add(sub)
                db.commit()
                db.refresh(sub)
                total_seeded_subscribers += 1
            else:
                sub.apartment_id = apt.id
                sub.assigned_device_id = spec["onu"]
                sub.assigned_ip = spec["ip"]
                db.commit()

            # Ensure no legacy test subscribers are pointing to this apartment
            db.query(Subscriber).filter(Subscriber.apartment_id == apt.id, Subscriber.id != spec["sub"]).update({Subscriber.apartment_id: None})
            db.commit()

            # 3c. Virtual GPON ONU Access Device
            onu = db.query(OpticalOnu).filter(OpticalOnu.id == spec["onu"]).first()
            budget = calculate_optical_budget(
                tx_power_dbm=4.8,
                distance_km=spec["dist"],
                splitter_ratio=spec["split"]
            )

            if not onu:
                onu = OpticalOnu(
                    id=spec["onu"],
                    serial_number=f"HWTC-7F41A{spec['apt'].zfill(4)}",
                    loid=f"loid-uzb-{spec['apt']}",
                    name=f"ONT-Navoiy-Apt{spec['apt']}",
                    model="EchoLife EG8145V5 GPON ONT",
                    vendor="Huawei",
                    onu_type="ftth_residential",
                    olt_id="olt-dma1-core",
                    pon_port_id="olt-dma1-core-pon1" if spec["fn"] <= 3 else "olt-dma1-core-pon2",
                    subscriber_id=sub.id,
                    building_id="BLD-01",
                    apartment_id=apt.id,
                    fiber_distance_km=spec["dist"],
                    splitter_ratio=spec["split"],
                    rx_optical_power_dbm=budget["rx_optical_power_dbm"],
                    tx_optical_power_dbm=2.2,
                    optical_loss_db=budget["total_optical_loss_db"],
                    added_attenuation_db=0.0,
                    status="online",
                    ip_address=spec["ip"],
                    mac_address=f"52:54:00:88:{hex(spec['fn'])[2:].zfill(2)}:{hex(int(spec['apt']) % 256)[2:].zfill(2)}",
                    is_simulated=True
                )
                onu.set_ethernet_ports([
                    {"port": "GE1", "status": "up", "speed_mbps": 1000, "vlan_id": 40, "connected_device": "Resident PC"},
                    {"port": "GE2", "status": "up", "speed_mbps": 1000, "vlan_id": 40, "connected_device": "Smart TV / Streaming Box"},
                    {"port": "GE3", "status": "down", "speed_mbps": 100, "vlan_id": 10, "connected_device": "Unconnected"},
                    {"port": "GE4", "status": "down", "speed_mbps": 100, "vlan_id": 1, "connected_device": "Unconnected"}
                ])
                onu.set_wifi_config({
                    "enabled": True,
                    "ssid": f"NETWATER-Fiber-{spec['apt']}",
                    "standards": "802.11ax (Wi-Fi 6) & 802.11ac",
                    "bands": "2.4 GHz / 5.0 GHz Dual-Band Concurrent",
                    "channel_2g": 6,
                    "channel_5g": 36,
                    "channel_width": "80 MHz",
                    "security": "WPA3-Personal / WPA2-PSK",
                    "tx_power_percent": 100,
                    "connected_clients_count": random.randint(2, 5)
                })
                db.add(onu)
                db.commit()
                db.refresh(onu)
                total_seeded_devices += 1
            else:
                onu.subscriber_id = sub.id
                onu.apartment_id = apt.id
                onu.building_id = "BLD-01"
                onu.ip_address = spec["ip"]
                onu.status = "online"
                db.commit()

            # 3d. Water Meter for the apartment
            wm_id = f"WM-B1-APT{spec['apt']}"
            meter = db.query(WaterMeter).filter(WaterMeter.id == wm_id).first()
            if not meter:
                meter = WaterMeter(
                    id=wm_id,
                    meter_number=f"UZB-WM-45{spec['apt']}",
                    meter_type="cold_water",
                    diameter_mm=15,
                    building_id="BLD-01",
                    apartment_id=apt.id,
                    subscriber_id=sub.id,
                    status="active",
                    initial_reading=12.4,
                    current_reading=round(random.uniform(34.0, 185.0), 2),
                    battery_level=random.randint(85, 99),
                    last_reading_at=utc_now()
                )
                db.add(meter)
                db.commit()

            # 3e. Apartment History Log Entries
            hist_count = db.query(ApartmentHistory).filter(ApartmentHistory.apartment_id == apt.id).count()
            if hist_count == 0:
                ManagementService.log_apartment_event(
                    db=db,
                    apartment_id=apt.id,
                    event_type="apartment_created",
                    title=f"Apartment {spec['apt']} Commissioned",
                    description=f"Apartment {spec['apt']} ({spec['area']} sqm) commissioned on Floor {spec['fn']}.",
                    performed_by="architect",
                    metadata={"area_sqm": spec["area"]}
                )
                ManagementService.log_apartment_event(
                    db=db,
                    apartment_id=apt.id,
                    event_type="resident_registered",
                    title=f"Resident Registered: {spec['name']}",
                    description=f"Primary resident {spec['name']} (Subscriber ID: {spec['sub']}, Acc: {spec['acc']}) registered.",
                    subscriber_id=sub.id,
                    performed_by="reception_desk",
                    metadata={"phone": spec["phone"], "account_number": spec["acc"]}
                )
                ManagementService.log_apartment_event(
                    db=db,
                    apartment_id=apt.id,
                    event_type="device_assigned",
                    title="Virtual GPON ONU Installed",
                    description=f"Installed virtual ONT {onu.model} ({onu.serial_number}) on GPON port.",
                    subscriber_id=sub.id,
                    performed_by="telecom_engineer",
                    metadata={"device_id": onu.id, "serial_number": onu.serial_number}
                )
                ManagementService.log_apartment_event(
                    db=db,
                    apartment_id=apt.id,
                    event_type="ip_assigned",
                    title="Static IP Address Assigned",
                    description=f"Assigned IP address {spec['ip']} (VLAN 20, Gateway 10.0.2.1).",
                    subscriber_id=sub.id,
                    performed_by="network_admin",
                    metadata={"ip_address": spec["ip"], "vlan": 20}
                )
                ManagementService.log_apartment_event(
                    db=db,
                    apartment_id=apt.id,
                    event_type="topology_connected",
                    title="Connected to Virtual Access Topology",
                    description=f"Connected to OLT {onu.olt_id} ({spec['split']} split, {spec['dist']} km, Rx: {onu.rx_optical_power_dbm} dBm).",
                    subscriber_id=sub.id,
                    performed_by="system",
                    metadata={"olt_id": onu.olt_id, "pon_port_id": onu.pon_port_id, "rx_power": onu.rx_optical_power_dbm}
                )

        bld.total_apartments = len(residents_spec)
        db.commit()

        # Synchronize devices into Network Simulator
        network_simulator.sync_optical_devices_to_nodes(db=db)

        return {
            "success": True,
            "building_id": "BLD-01",
            "building_name": "Navoiy Residence Tower A",
            "total_floors": 5,
            "total_apartments": len(residents_spec),
            "new_apartments_created": total_seeded_apartments,
            "new_subscribers_created": total_seeded_subscribers,
            "new_devices_created": total_seeded_devices,
            "message": "Realistic sample data for 5-floor building with 20 apartments successfully provisioned.",
            "is_simulated": True
        }


management_service = ManagementService()
