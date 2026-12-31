from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class SessionResponse(BaseModel):
    session_id: str
    created_at: datetime


class ProviderOut(BaseModel):
    id: int
    provider_id: str
    source_id: Optional[str] = None
    osm_url: Optional[str] = None
    provider_name: Optional[str] = None
    name_fr: Optional[str] = None
    name_ar: Optional[str] = None
    name_en: Optional[str] = None
    operator: Optional[str] = None
    provider_type: Optional[str] = None
    specialty: Optional[str] = None
    specialty_status: Optional[str] = None
    phone: Optional[str] = None
    phone_status: Optional[str] = None
    wilaya: Optional[str] = None
    wilaya_code: Optional[str] = None
    commune: Optional[str] = None
    address: Optional[str] = None
    postcode: Optional[str] = None
    opening_hours: Optional[str] = None
    opening_hours_status: Optional[str] = None
    latitude: Optional[str] = None
    longitude: Optional[str] = None
    website: Optional[str] = None
    email: Optional[str] = None
    services: Optional[str] = None
    verification_status: Optional[str] = None
    accepts_appointments: Optional[str] = None
    online_booking: Optional[bool] = None

    class Config:
        from_attributes = True


class ProviderListResponse(BaseModel):
    total: int
    items: List[ProviderOut]


class SimulatedSlotOut(BaseModel):
    date: str
    time: str
    available: bool
    is_simulated: bool = True


class ProviderSlotsResponse(BaseModel):
    provider_id: int
    date: str
    disclaimer: str
    slots: List[SimulatedSlotOut]


class AppointmentRequestCreate(BaseModel):
    session_id: Optional[str] = None
    provider_id: int
    patient_name: str = Field(..., min_length=2, max_length=160)
    patient_phone: str = Field(..., min_length=6, max_length=64)
    requested_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    requested_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    notes: Optional[str] = Field(default=None, max_length=1000)


class AppointmentRequestOut(BaseModel):
    id: str
    session_id: str
    provider_id: int
    provider_name: Optional[str] = None
    provider_phone: Optional[str] = None
    provider_address: Optional[str] = None
    patient_name: str
    patient_phone: str
    requested_date: str
    requested_time: str
    notes: Optional[str] = None
    status: str
    is_simulated: bool
    provider_confirmed: bool
    status_notice: str
    created_at: datetime

    class Config:
        from_attributes = True