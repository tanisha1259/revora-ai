from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Organization name cannot be blank.")
        return name


class OrganizationSummary(BaseModel):
    id: UUID
    name: str
    role: str
    created_at: datetime


class MembershipSummary(BaseModel):
    profile_id: UUID
    full_name: str | None
    role: str
    created_at: datetime


class ProfileSummary(BaseModel):
    id: UUID
    full_name: str | None
    avatar_url: str | None


class UserSummary(BaseModel):
    id: UUID
    email: str | None
    full_name: str | None


class MeResponse(BaseModel):
    user: UserSummary
    profile: ProfileSummary
    organizations: list[OrganizationSummary]
