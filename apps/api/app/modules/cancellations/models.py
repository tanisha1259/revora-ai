"""Cancellation model runs and stored risk predictions."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CancellationModelRun(Base):
    """One trained cancellation model version with evaluation and risk scores."""

    __tablename__ = "cancellation_model_runs"
    __table_args__ = (
        UniqueConstraint("hotel_id", "version", name="uq_cancellation_model_runs_hotel_version"),
        CheckConstraint("version > 0", name="cancellation_version_positive"),
        CheckConstraint(
            "model_name IN ('lightgbm', 'logistic_regression')",
            name="cancellation_model_allowed",
        ),
        Index("ix_cancellation_model_runs_hotel_version", "hotel_id", "version"),
        Index("ix_cancellation_model_runs_organization_id", "organization_id"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_cancellation_model_runs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_cancellation_model_runs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    trained_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_cancellation_model_runs_trained_by_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    model_name: Mapped[str] = mapped_column(String(32), nullable=False)
    training_cutoff: Mapped[date] = mapped_column(Date, nullable=False)
    feature_schema: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    metrics: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    predictions: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    data_labels: Mapped[list[str]] = mapped_column(ARRAY(String(32)), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
