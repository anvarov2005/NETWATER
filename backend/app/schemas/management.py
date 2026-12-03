from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# ============================================================================
# Building Schemas
# ============================================================================

class BuildingCreate(BaseModel):
    name: str = Field(..., description="Building name (e.g. Navoiy Residence Tower A)")
    address: str = Field(..., description="Physical street address")
    district: str = Field("DMA-1 Center", description="District Metered Area or zone")
    total_floors: int = Field(1, ge=1, le=100, description="Total number of floors")
    total_apartments: Optional[int] = Field(None, ge=0, description="Total planned apartments")
    gps_lat: Optional[float] = Field(None, description="GPS Latitude coordinate")
    gps_lng: Optional[float] = Field(None, description="GPS Longitude coordinate")
    building_id: Optional[str] = Field(None, description="Custom identifier (e.g. BLD-04)")
    auto_create_floors: bool = Field(False, description="Whether to automatically generate floor records")


class BuildingUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    district: Optional[str] = None
    total_floors: Optional[int] = Field(None, ge=1, le=100)
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None


class BuildingResponse(BaseModel):
    id: str
    name: str
    address: str
    district: str
    total_floors: int
    total_apartments: int
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    floors_count: int = 0
    meters_count: int = 0
    created_at: Optional[str] = None


class FloorItem(BaseModel):
    id: int
    floor_number: int
    description: Optional[str] = None
    apartments_count: int = 0


class ApartmentItem(BaseModel):
    id: int
    floor_id: int
    floor_number: Optional[int] = None
    apartment_number: str
    resident_name: Optional[str] = None
    contact_phone: Optional[str] = None
    area_sqm: Optional[float] = None
    subscriber_id: Optional[str] = None
    subscriber_name: Optional[str] = None
    assigned_device_id: Optional[str] = None
    assigned_ip: Optional[str] = None
    meters: List[Dict[str, Any]] = []


class BuildingDetailResponse(BaseModel):
    id: str
    name: str
    address: str
    district: str
    total_floors: int
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    apartments: List[ApartmentItem] = []
    floors: List[FloorItem] = []


# ============================================================================
# Floor Schemas
# ============================================================================

class FloorCreate(BaseModel):
    floor_number: int = Field(..., description="Floor number (e.g. 1, 2, 3...)")
    description: Optional[str] = Field(None, description="Descriptive label (e.g. 1-Qavat / 1st Floor)")


class FloorResponse(BaseModel):
    id: int
    building_id: str
    floor_number: int
    description: Optional[str] = None
    apartments_count: int = 0


# ============================================================================
# Apartment Schemas
# ============================================================================

class ApartmentCreate(BaseModel):
    apartment_number: str = Field(..., description="Apartment number / label (e.g. 101, 204)")
    floor_id: Optional[int] = Field(None, description="Database ID of the floor")
    floor_number: Optional[int] = Field(None, description="Floor number (used if floor_id is omitted)")
    resident_name: Optional[str] = Field(None, description="Primary resident name")
    contact_phone: Optional[str] = Field(None, description="Contact phone number")
    area_sqm: Optional[float] = Field(None, ge=10.0, le=1000.0, description="Apartment area in square meters")


class ApartmentBatchCreate(BaseModel):
    start_apartment: int = Field(1, ge=1, description="First apartment index (e.g. 1 or 101)")
    count_per_floor: int = Field(4, ge=1, le=50, description="Number of apartments per floor")
    floor_ids: Optional[List[int]] = Field(None, description="Specific floors to populate; defaults to all building floors")
    area_sqm: float = Field(75.0, ge=10.0, le=500.0, description="Default apartment area in sqm")


class ApartmentUpdate(BaseModel):
    apartment_number: Optional[str] = None
    floor_id: Optional[int] = None
    resident_name: Optional[str] = None
    contact_phone: Optional[str] = None
    area_sqm: Optional[float] = None


class ApartmentResponse(BaseModel):
    id: int
    building_id: str
    building_name: Optional[str] = None
    floor_id: int
    floor_number: Optional[int] = None
    apartment_number: str
    resident_name: Optional[str] = None
    contact_phone: Optional[str] = None
    area_sqm: Optional[float] = None
    subscriber_id: Optional[str] = None
    subscriber_name: Optional[str] = None
    assigned_device_id: Optional[str] = None
    assigned_ip: Optional[str] = None
    water_meters_count: int = 0


# ============================================================================
# Subscriber Schemas
# ============================================================================

class SubscriberCreate(BaseModel):
    full_name: str = Field(..., description="Subscriber full name (e.g. Anvar Rahimov)")
    phone: str = Field(..., description="Primary contact phone number (+998...)")
    subscriber_id: Optional[str] = Field(None, description="Custom Subscriber ID (e.g. SUB-100101); auto-generated if omitted")
    account_number: Optional[str] = Field(None, description="Custom billing account number (e.g. ACC-UZB-99101); auto-generated if omitted")
    email: Optional[str] = Field(None, description="Email address")
    address: Optional[str] = Field(None, description="Physical address string")
    apartment_id: Optional[int] = Field(None, description="Associated apartment ID")
    status: str = Field("active", description="Account status: active, suspended, terminated")
    balance: float = Field(0.0, description="Account balance in UZS or monetary unit")
    assigned_device_id: Optional[str] = Field(None, description="Assigned virtual network access device ID (e.g. ONU)")
    assigned_ip: Optional[str] = Field(None, description="Assigned static IP address")


class SubscriberUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    apartment_id: Optional[int] = None
    status: Optional[str] = None
    balance: Optional[float] = None
    assigned_device_id: Optional[str] = None
    assigned_ip: Optional[str] = None


class SubscriberAssignIdRequest(BaseModel):
    new_subscriber_id: str = Field(..., description="New unique subscriber ID to assign (e.g. SUB-VIP-001)")


class SubscriberAssignDeviceRequest(BaseModel):
    device_id: str = Field(..., description="Virtual network access device ID (e.g. onu-b1-apt101 or ACC-DEV-01)")
    device_type: str = Field("onu", description="Type of device: 'onu' (GPON ONU/ONT) or 'access_device' (Concentrator/Gateway)")


class SubscriberAssignIpRequest(BaseModel):
    ip_address: Optional[str] = Field(None, description="Specific IPv4 address to assign; if omitted, automatically allocated from pool")
    subnet_cidr: str = Field("10.0.2.0/24", description="Subnet CIDR block")
    gateway_ip: str = Field("10.0.2.1", description="Default gateway IPv4")


class SubscriberResponse(BaseModel):
    id: str
    account_number: str
    full_name: str
    phone: str
    email: Optional[str] = None
    address: Optional[str] = None
    status: str
    balance: float
    apartment_id: Optional[int] = None
    building_id: Optional[str] = None
    building_name: Optional[str] = None
    apartment_number: Optional[str] = None
    assigned_device_id: Optional[str] = None
    assigned_ip: Optional[str] = None
    meters_count: int = 0
    created_at: Optional[str] = None


class SubscriberDetailResponse(BaseModel):
    id: str
    account_number: str
    full_name: str
    phone: str
    email: Optional[str] = None
    address: Optional[str] = None
    status: str
    balance: float
    apartment_id: Optional[int] = None
    apartment_details: Optional[Dict[str, Any]] = None
    assigned_device_id: Optional[str] = None
    assigned_ip: Optional[str] = None
    virtual_access_device: Optional[Dict[str, Any]] = None
    water_meters: List[Dict[str, Any]] = []
    history: List[Dict[str, Any]] = []
    created_at: Optional[str] = None


# ============================================================================
# Apartment History Schemas
# ============================================================================

class ApartmentHistoryCreate(BaseModel):
    event_type: str = Field(..., description="Event type: resident_registered, device_assigned, ip_assigned, inspection, note")
    title: str = Field(..., description="Short summary title")
    description: Optional[str] = Field(None, description="Detailed event description")
    subscriber_id: Optional[str] = Field(None, description="Associated subscriber ID")
    performed_by: str = Field("operator", description="Operator / Actor username or system tag")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional structured parameters")


class ApartmentHistoryItem(BaseModel):
    id: int
    apartment_id: int
    event_type: str
    title: str
    description: Optional[str] = None
    subscriber_id: Optional[str] = None
    subscriber_name: Optional[str] = None
    performed_by: str
    metadata: Dict[str, Any] = {}
    created_at: str


class ApartmentHistoryResponse(BaseModel):
    apartment_id: int
    apartment_number: str
    building_id: str
    building_name: str
    total_events: int
    history: List[ApartmentHistoryItem] = []


# ============================================================================
# Access Topology Connection Schemas
# ============================================================================

class ConnectApartmentTopologyRequest(BaseModel):
    olt_id: Optional[str] = Field("olt-dma1-core", description="Target virtual OLT ID")
    pon_port_id: Optional[str] = Field("olt-dma1-core-pon1", description="Target PON port ID")
    onu_model: str = Field("EchoLife EG8145V5 GPON ONT", description="Virtual ONU hardware model")
    onu_vendor: str = Field("Huawei", description="Hardware vendor")
    onu_serial_number: Optional[str] = Field(None, description="Custom ONU serial number; auto-generated if omitted")
    fiber_distance_km: float = Field(1.8, ge=0.1, le=25.0, description="Simulated ODN fiber distance in km")
    splitter_ratio: str = Field("1:32", description="Optical splitter split ratio (1:8, 1:16, 1:32, 1:64)")
    ip_address: Optional[str] = Field(None, description="Assigned IPv4 address; auto-allocated if omitted")


class ApartmentTopologyResponse(BaseModel):
    apartment_id: int
    apartment_number: str
    building_id: str
    building_name: str
    subscriber_id: Optional[str] = None
    subscriber_name: Optional[str] = None
    connection_status: str
    optical_path: Dict[str, Any]
    virtual_device: Dict[str, Any]
    is_simulated: bool = True
