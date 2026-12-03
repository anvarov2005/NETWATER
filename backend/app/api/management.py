from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.building import Building, Floor, Apartment, ApartmentHistory
from backend.app.models.subscriber import Subscriber
from backend.app.models.water_meter import WaterMeter, AccessDevice
from backend.app.models.reading import SensorReading
from backend.app.models.network_infra import NetworkDevice, NetworkInterface, IPAddress, NetworkConnection
from backend.app.services.management_service import management_service
from backend.app.schemas.management import (
    BuildingCreate,
    BuildingUpdate,
    BuildingResponse,
    BuildingDetailResponse,
    FloorCreate,
    FloorResponse,
    ApartmentCreate,
    ApartmentBatchCreate,
    ApartmentUpdate,
    ApartmentResponse,
    SubscriberCreate,
    SubscriberUpdate,
    SubscriberAssignIdRequest,
    SubscriberAssignDeviceRequest,
    SubscriberAssignIpRequest,
    SubscriberResponse,
    SubscriberDetailResponse,
    ApartmentHistoryCreate,
    ApartmentHistoryResponse,
    ConnectApartmentTopologyRequest,
    ApartmentTopologyResponse
)

router = APIRouter(prefix="/api/management", tags=["Infrastructure & Subscriber Management"])


# ============================================================================
# Buildings Management
# ============================================================================

@router.get("/buildings", response_model=List[BuildingResponse])
def list_buildings(
    district: Optional[str] = Query(None, description="Filter by district metered area"),
    search: Optional[str] = Query(None, description="Search by name, address, or ID"),
    db: Session = Depends(get_db)
):
    """Returns all buildings with floor, apartment, and water meter counts."""
    buildings = management_service.get_buildings(db, district=district, search=search)
    result = []
    for b in buildings:
        result.append(BuildingResponse(
            id=b.id,
            name=b.name,
            address=b.address,
            district=b.district,
            total_floors=b.total_floors or len(b.floors) or 1,
            total_apartments=len(b.apartments),
            gps_lat=b.gps_lat,
            gps_lng=b.gps_lng,
            floors_count=len(b.floors),
            meters_count=len(b.water_meters),
            created_at=b.created_at.isoformat() if b.created_at else None
        ))
    return result


@router.post("/buildings", response_model=BuildingResponse, status_code=status.HTTP_201_CREATED)
def create_building(payload: BuildingCreate, db: Session = Depends(get_db)):
    """Creates a new building and optionally auto-generates floor records."""
    try:
        b = management_service.create_building(
            db=db,
            name=payload.name,
            address=payload.address,
            district=payload.district,
            total_floors=payload.total_floors,
            total_apartments=payload.total_apartments,
            gps_lat=payload.gps_lat,
            gps_lng=payload.gps_lng,
            building_id=payload.building_id,
            auto_create_floors=payload.auto_create_floors
        )
        return BuildingResponse(
            id=b.id,
            name=b.name,
            address=b.address,
            district=b.district,
            total_floors=b.total_floors,
            total_apartments=len(b.apartments),
            gps_lat=b.gps_lat,
            gps_lng=b.gps_lng,
            floors_count=len(b.floors),
            meters_count=len(b.water_meters),
            created_at=b.created_at.isoformat() if b.created_at else None
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/buildings/{building_id}")
def get_building_detail(building_id: str, db: Session = Depends(get_db)):
    """Returns detailed building configuration, floors, apartments, and meters."""
    b = management_service.get_building_by_id(db, building_id)
    if not b:
        raise HTTPException(status_code=404, detail=f"Building '{building_id}' not found.")

    apartments_data = []
    for apt in b.apartments:
        sub = next((s for s in apt.subscribers if s.assigned_device_id), (apt.subscribers[0] if apt.subscribers else None))
        dev_id = (sub.assigned_device_id if sub and sub.assigned_device_id else None) or (apt.optical_onus[0].id if apt.optical_onus else None)
        dev_ip = (sub.assigned_ip if sub and sub.assigned_ip else None) or (apt.optical_onus[0].ip_address if apt.optical_onus else None)
        apartments_data.append({
            "id": apt.id,
            "floor_id": apt.floor_id,
            "floor_number": apt.floor.floor_number if apt.floor else 1,
            "apartment_number": apt.apartment_number,
            "resident_name": apt.resident_name or (sub.full_name if sub else None),
            "contact_phone": apt.contact_phone or (sub.phone if sub else None),
            "area_sqm": apt.area_sqm,
            "subscriber_id": sub.id if sub else None,
            "subscriber_name": sub.full_name if sub else None,
            "assigned_device_id": dev_id,
            "assigned_ip": dev_ip,
            "meters": [{"id": m.id, "type": m.meter_type, "reading": m.current_reading, "status": m.status} for m in apt.water_meters]
        })

    return {
        "id": b.id,
        "name": b.name,
        "address": b.address,
        "district": b.district,
        "total_floors": b.total_floors,
        "total_apartments": len(b.apartments),
        "gps_lat": b.gps_lat,
        "gps_lng": b.gps_lng,
        "apartments": apartments_data,
        "floors": [
            {
                "id": f.id,
                "floor_number": f.floor_number,
                "description": f.description,
                "apartments_count": len(f.apartments)
            }
            for f in b.floors
        ]
    }


@router.put("/buildings/{building_id}", response_model=BuildingResponse)
def update_building(building_id: str, payload: BuildingUpdate, db: Session = Depends(get_db)):
    """Updates building properties."""
    try:
        b = management_service.update_building(db, building_id, payload.model_dump(exclude_unset=True))
        return BuildingResponse(
            id=b.id,
            name=b.name,
            address=b.address,
            district=b.district,
            total_floors=b.total_floors,
            total_apartments=len(b.apartments),
            gps_lat=b.gps_lat,
            gps_lng=b.gps_lng,
            floors_count=len(b.floors),
            meters_count=len(b.water_meters),
            created_at=b.created_at.isoformat() if b.created_at else None
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/buildings/{building_id}")
def delete_building(building_id: str, db: Session = Depends(get_db)):
    """Deletes a building and cascades to floors and apartments."""
    ok = management_service.delete_building(db, building_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Building '{building_id}' not found.")
    return {"success": True, "message": f"Building '{building_id}' deleted."}


# ============================================================================
# Floors Management
# ============================================================================

@router.get("/buildings/{building_id}/floors", response_model=List[FloorResponse])
def get_building_floors(building_id: str, db: Session = Depends(get_db)):
    """Lists all floors in a building."""
    b = management_service.get_building_by_id(db, building_id)
    if not b:
        raise HTTPException(status_code=404, detail=f"Building '{building_id}' not found.")
    floors = management_service.get_floors(db, building_id)
    return [
        FloorResponse(
            id=fl.id,
            building_id=fl.building_id,
            floor_number=fl.floor_number,
            description=fl.description,
            apartments_count=len(fl.apartments)
        )
        for fl in floors
    ]


@router.post("/buildings/{building_id}/floors", response_model=FloorResponse, status_code=status.HTTP_201_CREATED)
def add_floor(building_id: str, payload: FloorCreate, db: Session = Depends(get_db)):
    """Adds a new floor to a building."""
    try:
        fl = management_service.add_floor(
            db=db,
            building_id=building_id,
            floor_number=payload.floor_number,
            description=payload.description
        )
        return FloorResponse(
            id=fl.id,
            building_id=fl.building_id,
            floor_number=fl.floor_number,
            description=fl.description,
            apartments_count=0
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/floors/{floor_id}")
def delete_floor(floor_id: int, db: Session = Depends(get_db)):
    """Deletes a floor."""
    ok = management_service.delete_floor(db, floor_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Floor ID '{floor_id}' not found.")
    return {"success": True, "message": f"Floor ID '{floor_id}' deleted."}


# ============================================================================
# Apartments Management
# ============================================================================

@router.post("/buildings/{building_id}/apartments", response_model=ApartmentResponse, status_code=status.HTTP_201_CREATED)
def create_apartment(building_id: str, payload: ApartmentCreate, db: Session = Depends(get_db)):
    """Adds a single apartment to a building and floor."""
    try:
        apt = management_service.create_apartment(
            db=db,
            building_id=building_id,
            apartment_number=payload.apartment_number,
            floor_id=payload.floor_id,
            floor_number=payload.floor_number,
            resident_name=payload.resident_name,
            contact_phone=payload.contact_phone,
            area_sqm=payload.area_sqm
        )
        sub = apt.subscribers[0] if apt.subscribers else None
        return ApartmentResponse(
            id=apt.id,
            building_id=apt.building_id,
            building_name=apt.building.name if apt.building else None,
            floor_id=apt.floor_id,
            floor_number=apt.floor.floor_number if apt.floor else 1,
            apartment_number=apt.apartment_number,
            resident_name=apt.resident_name,
            contact_phone=apt.contact_phone,
            area_sqm=apt.area_sqm,
            subscriber_id=sub.id if sub else None,
            subscriber_name=sub.full_name if sub else None,
            assigned_device_id=sub.assigned_device_id if sub else None,
            assigned_ip=sub.assigned_ip if sub else None,
            water_meters_count=len(apt.water_meters)
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/buildings/{building_id}/apartments/batch", response_model=List[ApartmentResponse], status_code=status.HTTP_201_CREATED)
def batch_create_apartments(building_id: str, payload: ApartmentBatchCreate, db: Session = Depends(get_db)):
    """Provisions configurable apartments per floor across the building."""
    try:
        apts = management_service.batch_create_apartments(
            db=db,
            building_id=building_id,
            start_apartment=payload.start_apartment,
            count_per_floor=payload.count_per_floor,
            floor_ids=payload.floor_ids,
            area_sqm=payload.area_sqm
        )
        result = []
        for apt in apts:
            result.append(ApartmentResponse(
                id=apt.id,
                building_id=apt.building_id,
                building_name=apt.building.name if apt.building else None,
                floor_id=apt.floor_id,
                floor_number=apt.floor.floor_number if apt.floor else 1,
                apartment_number=apt.apartment_number,
                resident_name=apt.resident_name,
                contact_phone=apt.contact_phone,
                area_sqm=apt.area_sqm,
                subscriber_id=None,
                subscriber_name=None,
                assigned_device_id=None,
                assigned_ip=None,
                water_meters_count=0
            ))
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/apartments/{apartment_id}", response_model=ApartmentResponse)
def get_apartment_detail(apartment_id: int, db: Session = Depends(get_db)):
    """Returns detailed information for a specific apartment."""
    apt = management_service.get_apartment_by_id(db, apartment_id)
    if not apt:
        raise HTTPException(status_code=404, detail=f"Apartment '{apartment_id}' not found.")

    sub = apt.subscribers[0] if apt.subscribers else None
    dev_id = sub.assigned_device_id if sub else (apt.optical_onus[0].id if apt.optical_onus else None)
    dev_ip = sub.assigned_ip if sub else (apt.optical_onus[0].ip_address if apt.optical_onus else None)

    return ApartmentResponse(
        id=apt.id,
        building_id=apt.building_id,
        building_name=apt.building.name if apt.building else None,
        floor_id=apt.floor_id,
        floor_number=apt.floor.floor_number if apt.floor else 1,
        apartment_number=apt.apartment_number,
        resident_name=apt.resident_name or (sub.full_name if sub else None),
        contact_phone=apt.contact_phone or (sub.phone if sub else None),
        area_sqm=apt.area_sqm,
        subscriber_id=sub.id if sub else None,
        subscriber_name=sub.full_name if sub else None,
        assigned_device_id=dev_id,
        assigned_ip=dev_ip,
        water_meters_count=len(apt.water_meters)
    )


@router.put("/apartments/{apartment_id}", response_model=ApartmentResponse)
def update_apartment(apartment_id: int, payload: ApartmentUpdate, db: Session = Depends(get_db)):
    """Updates apartment configuration."""
    try:
        apt = management_service.update_apartment(db, apartment_id, payload.model_dump(exclude_unset=True))
        sub = apt.subscribers[0] if apt.subscribers else None
        return ApartmentResponse(
            id=apt.id,
            building_id=apt.building_id,
            building_name=apt.building.name if apt.building else None,
            floor_id=apt.floor_id,
            floor_number=apt.floor.floor_number if apt.floor else 1,
            apartment_number=apt.apartment_number,
            resident_name=apt.resident_name,
            contact_phone=apt.contact_phone,
            area_sqm=apt.area_sqm,
            subscriber_id=sub.id if sub else None,
            subscriber_name=sub.full_name if sub else None,
            assigned_device_id=sub.assigned_device_id if sub else None,
            assigned_ip=sub.assigned_ip if sub else None,
            water_meters_count=len(apt.water_meters)
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/apartments/{apartment_id}")
def delete_apartment(apartment_id: int, db: Session = Depends(get_db)):
    """Deletes an apartment."""
    ok = management_service.delete_apartment(db, apartment_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Apartment '{apartment_id}' not found.")
    return {"success": True, "message": f"Apartment '{apartment_id}' deleted."}


# ============================================================================
# Subscribers Management
# ============================================================================

@router.get("/subscribers", response_model=List[SubscriberResponse])
def list_subscribers(
    search: Optional[str] = Query(None, description="Search by name, account number, phone, email, or ID"),
    status: Optional[str] = Query(None, description="Filter by status (active, suspended, terminated)"),
    building_id: Optional[str] = Query(None, description="Filter by building ID"),
    district: Optional[str] = Query(None, description="Filter by district"),
    has_device: Optional[bool] = Query(None, description="Filter by device attachment"),
    has_apartment: Optional[bool] = Query(None, description="Filter by apartment association"),
    db: Session = Depends(get_db)
):
    """Searches and filters subscribers with comprehensive filters and apartment mapping."""
    subscribers = management_service.search_and_filter_subscribers(
        db=db,
        search=search,
        status=status,
        building_id=building_id,
        district=district,
        has_device=has_device,
        has_apartment=has_apartment
    )
    result = []
    for s in subscribers:
        apt = s.apartment
        bld = apt.building if apt else None
        result.append(SubscriberResponse(
            id=s.id,
            account_number=s.account_number,
            full_name=s.full_name,
            phone=s.phone,
            email=s.email,
            address=s.address or (f"{bld.name}, Apt {apt.apartment_number}" if apt and bld else "Unassigned"),
            status=s.status,
            balance=s.balance or 0.0,
            apartment_id=s.apartment_id,
            building_id=bld.id if bld else None,
            building_name=bld.name if bld else None,
            apartment_number=apt.apartment_number if apt else None,
            assigned_device_id=s.assigned_device_id or (s.optical_onus[0].id if s.optical_onus else None),
            assigned_ip=s.assigned_ip or (s.optical_onus[0].ip_address if s.optical_onus else None),
            meters_count=len(s.water_meters),
            created_at=s.created_at.isoformat() if s.created_at else None
        ))
    return result


@router.post("/subscribers", response_model=SubscriberResponse, status_code=status.HTTP_201_CREATED)
def register_subscriber(payload: SubscriberCreate, db: Session = Depends(get_db)):
    """Registers a new subscriber, assigns subscriber IDs, and optionally binds device/IP."""
    try:
        sub = management_service.register_subscriber(
            db=db,
            full_name=payload.full_name,
            phone=payload.phone,
            subscriber_id=payload.subscriber_id,
            account_number=payload.account_number,
            email=payload.email,
            address=payload.address,
            apartment_id=payload.apartment_id,
            status=payload.status,
            balance=payload.balance,
            assigned_device_id=payload.assigned_device_id,
            assigned_ip=payload.assigned_ip
        )
        apt = sub.apartment
        bld = apt.building if apt else None
        return SubscriberResponse(
            id=sub.id,
            account_number=sub.account_number,
            full_name=sub.full_name,
            phone=sub.phone,
            email=sub.email,
            address=sub.address,
            status=sub.status,
            balance=sub.balance,
            apartment_id=sub.apartment_id,
            building_id=bld.id if bld else None,
            building_name=bld.name if bld else None,
            apartment_number=apt.apartment_number if apt else None,
            assigned_device_id=sub.assigned_device_id,
            assigned_ip=sub.assigned_ip,
            meters_count=len(sub.water_meters),
            created_at=sub.created_at.isoformat() if sub.created_at else None
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/subscribers/{subscriber_id}", response_model=SubscriberDetailResponse)
def get_subscriber_detail(subscriber_id: str, db: Session = Depends(get_db)):
    """Views individual subscriber 360-degree dossier, devices, meters, and apartment history."""
    try:
        data = management_service.get_subscriber_detail(db, subscriber_id)
        return SubscriberDetailResponse(**data)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/subscribers/{subscriber_id}", response_model=SubscriberResponse)
def update_subscriber(subscriber_id: str, payload: SubscriberUpdate, db: Session = Depends(get_db)):
    """Updates subscriber details."""
    try:
        sub = management_service.update_subscriber(db, subscriber_id, payload.model_dump(exclude_unset=True))
        apt = sub.apartment
        bld = apt.building if apt else None
        return SubscriberResponse(
            id=sub.id,
            account_number=sub.account_number,
            full_name=sub.full_name,
            phone=sub.phone,
            email=sub.email,
            address=sub.address,
            status=sub.status,
            balance=sub.balance,
            apartment_id=sub.apartment_id,
            building_id=bld.id if bld else None,
            building_name=bld.name if bld else None,
            apartment_number=apt.apartment_number if apt else None,
            assigned_device_id=sub.assigned_device_id,
            assigned_ip=sub.assigned_ip,
            meters_count=len(sub.water_meters),
            created_at=sub.created_at.isoformat() if sub.created_at else None
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/subscribers/{subscriber_id}")
def delete_subscriber(subscriber_id: str, db: Session = Depends(get_db)):
    """Deletes a subscriber."""
    ok = management_service.delete_subscriber(db, subscriber_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Subscriber '{subscriber_id}' not found.")
    return {"success": True, "message": f"Subscriber '{subscriber_id}' deleted."}


@router.post("/subscribers/{subscriber_id}/assign-id")
def assign_subscriber_id(subscriber_id: str, payload: SubscriberAssignIdRequest, db: Session = Depends(get_db)):
    """Explicitly assigns or renames a subscriber ID."""
    try:
        sub = management_service.assign_subscriber_id(db, subscriber_id, payload.new_subscriber_id)
        return {
            "success": True,
            "old_subscriber_id": subscriber_id,
            "new_subscriber_id": sub.id,
            "account_number": sub.account_number,
            "full_name": sub.full_name
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/subscribers/{subscriber_id}/assign-device")
def assign_subscriber_device(subscriber_id: str, payload: SubscriberAssignDeviceRequest, db: Session = Depends(get_db)):
    """Assigns a virtual network access device (ONU/Access Device) to a subscriber."""
    try:
        return management_service.assign_virtual_access_device(
            db=db,
            device_id=payload.device_id,
            subscriber_id=subscriber_id,
            device_type=payload.device_type
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/subscribers/{subscriber_id}/assign-ip")
def assign_subscriber_ip(subscriber_id: str, payload: SubscriberAssignIpRequest, db: Session = Depends(get_db)):
    """Assigns an IPv4 address to a subscriber's virtual access device (static or auto-allocated)."""
    try:
        return management_service.assign_ip_address(
            db=db,
            subscriber_id=subscriber_id,
            ip_address=payload.ip_address,
            subnet_cidr=payload.subnet_cidr,
            gateway_ip=payload.gateway_ip
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================================
# Apartment Device, IP, & Access Topology Endpoints
# ============================================================================

@router.post("/apartments/{apartment_id}/assign-device")
def assign_apartment_device(apartment_id: int, payload: SubscriberAssignDeviceRequest, db: Session = Depends(get_db)):
    """Assigns a virtual network access device to an apartment."""
    try:
        return management_service.assign_virtual_access_device(
            db=db,
            device_id=payload.device_id,
            apartment_id=apartment_id,
            device_type=payload.device_type
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/apartments/{apartment_id}/assign-ip")
def assign_apartment_ip(apartment_id: int, payload: SubscriberAssignIpRequest, db: Session = Depends(get_db)):
    """Assigns an IPv4 address to an apartment's virtual access device."""
    try:
        return management_service.assign_ip_address(
            db=db,
            apartment_id=apartment_id,
            ip_address=payload.ip_address,
            subnet_cidr=payload.subnet_cidr,
            gateway_ip=payload.gateway_ip
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/apartments/{apartment_id}/connect-access-topology", response_model=ApartmentTopologyResponse)
def connect_apartment_to_access_topology(
    apartment_id: int,
    payload: ConnectApartmentTopologyRequest,
    db: Session = Depends(get_db)
):
    """Connects an apartment to the virtual optical access network topology."""
    try:
        data = management_service.connect_apartment_to_access_topology(
            db=db,
            apartment_id=apartment_id,
            olt_id=payload.olt_id or "olt-dma1-core",
            pon_port_id=payload.pon_port_id or "olt-dma1-core-pon1",
            onu_model=payload.onu_model,
            onu_vendor=payload.onu_vendor,
            onu_serial_number=payload.onu_serial_number,
            fiber_distance_km=payload.fiber_distance_km,
            splitter_ratio=payload.splitter_ratio,
            ip_address=payload.ip_address
        )
        return ApartmentTopologyResponse(**data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/apartments/{apartment_id}/access-topology")
def get_apartment_access_topology(apartment_id: int, db: Session = Depends(get_db)):
    """Views the complete hierarchical optical and network access topology path for an apartment."""
    try:
        return management_service.get_apartment_access_topology(db, apartment_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ============================================================================
# Apartment History Endpoints
# ============================================================================

@router.get("/apartments/{apartment_id}/history", response_model=ApartmentHistoryResponse)
def get_apartment_history(apartment_id: int, db: Session = Depends(get_db)):
    """Views full chronological event history for an apartment."""
    try:
        data = management_service.get_apartment_history(db, apartment_id)
        return ApartmentHistoryResponse(**data)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/apartments/{apartment_id}/history", status_code=status.HTTP_201_CREATED)
def add_apartment_history_event(
    apartment_id: int,
    payload: ApartmentHistoryCreate,
    db: Session = Depends(get_db)
):
    """Appends an event or inspection note to the apartment history log."""
    try:
        hist = management_service.log_apartment_event(
            db=db,
            apartment_id=apartment_id,
            event_type=payload.event_type,
            title=payload.title,
            description=payload.description,
            subscriber_id=payload.subscriber_id,
            performed_by=payload.performed_by,
            metadata=payload.metadata
        )
        return {
            "success": True,
            "id": hist.id,
            "apartment_id": hist.apartment_id,
            "event_type": hist.event_type,
            "title": hist.title,
            "created_at": hist.created_at.isoformat()
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================================
# Sample Data Seeding Endpoint
# ============================================================================

@router.post("/seed-sample-building")
def seed_five_floor_building(db: Session = Depends(get_db)):
    """Seeds realistic sample data for a five-floor building with 20 apartments."""
    try:
        return management_service.seed_five_floor_building_sample_data(db)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to seed sample building: {e}")


# ============================================================================
# Water Meters & Telemetry Read-only Endpoints
# ============================================================================

@router.get("/water-meters")
def list_water_meters(
    status: Optional[str] = Query(None),
    meter_type: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    """Returns smart water meters with readings, battery, and location."""
    query = db.query(WaterMeter)
    if status:
        query = query.filter(WaterMeter.status == status)
    if meter_type:
        query = query.filter(WaterMeter.meter_type == meter_type)

    meters = query.all()
    result = []
    for m in meters:
        loc = "Unassigned"
        if m.apartment and m.apartment.building:
            loc = f"{m.apartment.building.name}, Apt {m.apartment.apartment_number}"
        elif m.building:
            loc = f"{m.building.name} (Main Feed)"

        result.append({
            "id": m.id,
            "meter_number": m.meter_number,
            "meter_type": m.meter_type,
            "diameter_mm": m.diameter_mm,
            "location": loc,
            "subscriber_name": m.subscriber.full_name if m.subscriber else "Direct Utility",
            "status": m.status,
            "initial_reading": m.initial_reading,
            "current_reading": m.current_reading,
            "battery_level": m.battery_level,
            "last_reading_at": m.last_reading_at.isoformat() if m.last_reading_at else None
        })
    return result


@router.get("/water-meters/{meter_id}/readings")
def get_meter_readings(meter_id: str, limit: int = Query(24, ge=1, le=100), db: Session = Depends(get_db)):
    """Returns time-series telemetry readings for a specific water meter."""
    readings = db.query(SensorReading).filter(
        SensorReading.meter_id == meter_id
    ).order_by(SensorReading.timestamp.desc()).limit(limit).all()

    return [
        {
            "id": r.id,
            "timestamp": r.timestamp.isoformat(),
            "reading_value": r.reading_value,
            "flow_rate": r.flow_rate,
            "pressure": r.pressure,
            "temperature": r.temperature,
            "battery_pct": r.battery_pct,
            "signal_rssi": r.signal_rssi,
            "status_flags": r.status_flags
        }
        for r in reversed(readings)
    ]


@router.get("/network-infra")
def get_network_infrastructure(db: Session = Depends(get_db)):
    """Returns physical and logical network devices, interfaces, IP addresses, and links."""
    devices = db.query(NetworkDevice).all()
    connections = db.query(NetworkConnection).all()

    devices_data = []
    for d in devices:
        interfaces_data = []
        for iface in d.interfaces:
            ips = [ip.ip_address for ip in iface.ip_addresses]
            interfaces_data.append({
                "id": iface.id,
                "name": iface.name,
                "mac_address": iface.mac_address,
                "interface_type": iface.interface_type,
                "speed_mbps": iface.speed_mbps,
                "is_up": iface.is_oper_up,
                "ip_addresses": ips
            })

        devices_data.append({
            "id": d.id,
            "name": d.name,
            "device_type": d.device_type,
            "model": d.model,
            "serial_number": d.serial_number,
            "location": d.location,
            "status": d.status,
            "cpu_utilization": d.cpu_utilization,
            "memory_utilization": d.memory_utilization,
            "interfaces": interfaces_data
        })

    connections_data = []
    for c in connections:
        connections_data.append({
            "id": c.id,
            "name": c.name,
            "source_interface": c.source_interface_id,
            "target_interface": c.target_interface_id,
            "connection_type": c.connection_type,
            "bandwidth_mbps": c.bandwidth_mbps,
            "latency_ms": c.latency_ms,
            "packet_loss_pct": c.packet_loss_pct,
            "status": c.status
        })

    return {
        "devices": devices_data,
        "connections": connections_data
    }
