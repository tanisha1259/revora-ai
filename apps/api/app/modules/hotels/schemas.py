"""Hotel request and response schemas."""

from __future__ import annotations

import re
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean(value: str, field: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError(f"{field} cannot be blank.")
    return cleaned


def _timezone(value: str) -> str:
    try:
        ZoneInfo(value.strip())
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Use a valid IANA timezone, for example Europe/London.") from exc
    return value.strip()


def _currency(value: str) -> str:
    currency = value.strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("Use a three-letter ISO 4217 currency code, for example EUR.")
    return currency


class HotelCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: UUID
    name: str = Field(min_length=1, max_length=120)
    location: str = Field(min_length=1, max_length=160)
    timezone: str = Field(min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=3)
    room_capacity: int = Field(ge=1, le=10000)
    is_active: bool = True

    @field_validator("name", "location")
    @classmethod
    def clean_text(cls, value: str, info) -> str:
        return _clean(value, info.field_name.replace("_", " ").title())

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return _timezone(value)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        return _currency(value)


class HotelUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    location: str | None = Field(default=None, min_length=1, max_length=160)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    room_capacity: int | None = Field(default=None, ge=1, le=10000)
    is_active: bool | None = None

    @field_validator("name", "location")
    @classmethod
    def clean_text(cls, value: str | None, info) -> str | None:
        return None if value is None else _clean(value, info.field_name.title())

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        return None if value is None else _timezone(value)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str | None) -> str | None:
        return None if value is None else _currency(value)


class HotelSummary(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    location: str
    timezone: str
    currency: str
    room_capacity: int
    is_active: bool
    can_manage: bool
    created_at: datetime
    updated_at: datetime
