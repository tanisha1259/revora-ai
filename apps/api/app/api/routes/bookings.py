"""Booking ingestion and history API routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Query, Response, UploadFile, status

from app.api.deps import CurrentUser, TenantDb
from app.core.errors import AppError
from app.modules.bookings import service
from app.modules.bookings.csv_import import MAX_UPLOAD_BYTES, template_csv
from app.modules.bookings.schemas import (
    BookingImportHistoryItem,
    BookingImportSummary,
    BookingPreviewSummary,
    BookingRow,
    SyntheticReplaceRequest,
    SyntheticReplaceSummary,
)
from app.modules.bookings.synthetic import SAMPLE_FILENAME, generate_sample_csv
from app.modules.hotels import service as hotel_service

router = APIRouter(prefix="/hotels/{hotel_id}/bookings", tags=["bookings"])
template_router = APIRouter(prefix="/bookings", tags=["bookings"])


async def _read_upload(file: UploadFile) -> bytes:
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise AppError(
            f"Uploads are limited to {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
            code="upload_too_large",
            status_code=413,
        )
    return content


@router.get("", response_model=list[BookingRow], summary="Recent bookings")
def list_bookings(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[BookingRow]:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.list_bookings(session, hotel, user.id, limit, offset)


@router.post(
    "/preview",
    response_model=BookingPreviewSummary,
    summary="Validate and preview a booking CSV",
)
async def preview_bookings(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    file: Annotated[UploadFile, File()],
) -> BookingPreviewSummary:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.preview_bookings(
        session, hotel, user.id, await _read_upload(file), file.filename or "bookings.csv"
    )


@router.post(
    "/import",
    response_model=BookingImportSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Import a booking CSV",
)
async def import_bookings(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    file: Annotated[UploadFile, File()],
) -> BookingImportSummary:
    hotel = hotel_service.get_hotel(session, hotel_id)
    summary = service.import_bookings(
        session,
        hotel,
        user.id,
        await _read_upload(file),
        file.filename or "bookings.csv",
        source="csv_upload",
        data_label="uploaded",
    )
    session.commit()
    return summary


@router.get(
    "/imports",
    response_model=list[BookingImportHistoryItem],
    summary="Booking import history",
)
def list_imports(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[BookingImportHistoryItem]:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.list_imports(session, hotel, user.id, limit)


@router.get("/sample.csv", summary="Download the synthetic sample dataset")
def download_sample(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> Response:
    hotel = hotel_service.get_hotel(session, hotel_id)
    hotel_service.require_member(session, hotel.organization_id, user.id)
    return Response(
        content=generate_sample_csv(currency=hotel.currency, room_capacity=hotel.room_capacity),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{SAMPLE_FILENAME}"'},
    )


@router.post(
    "/sample",
    response_model=BookingImportSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Import the synthetic sample dataset",
)
def import_sample(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> BookingImportSummary:
    hotel = hotel_service.get_hotel(session, hotel_id)
    summary = service.import_bookings(
        session,
        hotel,
        user.id,
        generate_sample_csv(currency=hotel.currency, room_capacity=hotel.room_capacity),
        SAMPLE_FILENAME,
        source="synthetic_sample",
        data_label="synthetic",
    )
    session.commit()
    return summary


@router.post(
    "/synthetic/replace",
    response_model=SyntheticReplaceSummary,
    summary="Replace only the synthetic sample data for a hotel",
)
def replace_synthetic_sample(
    hotel_id: uuid.UUID,
    payload: SyntheticReplaceRequest,
    user: CurrentUser,
    session: TenantDb,
) -> SyntheticReplaceSummary:
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.replace_synthetic_sample(session, hotel, user.id, payload.confirm)
    session.commit()
    return result


@template_router.get("/template.csv", summary="Download the canonical CSV template")
def download_template() -> Response:
    return Response(
        content=template_csv(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="revora-bookings-template.csv"'},
    )
