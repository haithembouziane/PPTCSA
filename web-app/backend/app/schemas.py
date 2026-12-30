from datetime import datetime
from typing import List, Literal, Optional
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


class TriageAnswer(BaseModel):
    symptom: str = Field(..., min_length=1, max_length=160)
    value: Literal["yes", "no"]
    language: Literal["ar", "dz", "fr"]
    text: str = Field(..., min_length=1, max_length=500)


class TriageTurnRequest(BaseModel):
    symptoms: List[str] = Field(default_factory=list)
    answers: List[TriageAnswer] = Field(default_factory=list)
    language: Literal["ar", "dz", "fr"]


class SelfCareSourceOut(BaseModel):
    id: str
    organization: str
    title: str
    url: str
    last_reviewed: str
    sections: List[str]


class SelfCareGuidanceOut(BaseModel):
    id: str
    title: str
    advice: List[str]
    seek_help: List[str]
    sources: List[SelfCareSourceOut]


class TriageTurnResponse(BaseModel):
    status: Literal["question", "complete", "needs_review"]
    language: Literal["ar", "dz", "fr"]
    symptom: Optional[str] = None
    question: Optional[str] = None
    outcome: Optional[Literal["Emergency", "Consultation", "Self-Care"]] = None
    answers: List[TriageAnswer]
    self_care_guidance: List[SelfCareGuidanceOut] = Field(default_factory=list)