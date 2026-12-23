from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SensorReading(BaseModel):
    device_id: str = Field(min_length=1, max_length=80)
    sequence: int | None = Field(default=None, ge=0)
    timestamp: datetime | None = Field(default_factory=utc_now)
    heart_rate_bpm: float | None = Field(default=None, ge=20, le=250)
    spo2_percent: float | None = Field(default=None, ge=50, le=100)
    acceleration_m_s2: dict[str, float] | None = None
    gyroscope_deg_s: dict[str, float] | None = None
    valid: dict[str, bool] = Field(default_factory=dict)
    sensor_status: dict[str, str] = Field(default_factory=dict)
    pulse_sensor: dict[str, Any] | None = None
    uptime_ms: int | None = Field(default=None, ge=0)


class GPSUpdate(BaseModel):
    device_id: str = Field(min_length=1, max_length=80)
    timestamp: datetime | None = Field(default_factory=utc_now)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    fix_valid: bool = False
    satellites: int | None = Field(default=None, ge=0, le=100)
    hdop: float | None = Field(default=None, ge=0, le=99)

    @field_validator("longitude")
    @classmethod
    def longitude_requires_latitude(cls, value, info):
        if value is not None and info.data.get("latitude") is None:
            raise ValueError("longitude requires latitude")
        return value


class MovementEvent(BaseModel):
    device_id: str = Field(min_length=1, max_length=80)
    event_id: str = Field(min_length=1, max_length=100)
    timestamp: datetime = Field(default_factory=utc_now)
    event_type: Literal["possible_fall", "unusual_movement", "button_press", "device_warning"]
    details: dict[str, Any] = Field(default_factory=dict)


class SafeZone(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius_meters: float = Field(gt=0, le=100_000)
    hysteresis_meters: float = Field(default=15, ge=0, le=2_000)


class PatientProfile(BaseModel):
    display_name: str = ""
    familiar_places: list[str] = Field(default_factory=list)
    caregiver_name: str = ""
    caregiver_phone: str = ""
    guidance_notes: str = ""


class AcknowledgeAlert(BaseModel):
    acknowledged_by: str = Field(min_length=1, max_length=100)


class DeviceStatus(BaseModel):
    device_id: str
    component: str
    connected: bool
    details: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=utc_now)
