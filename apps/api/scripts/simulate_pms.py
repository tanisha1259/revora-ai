"""Local PMS simulator for the M8 integration API.

Usage (Git Bash, from apps/api):

    REVORA_INTEGRATION_KEY="rvr_..." \
    python scripts/simulate_pms.py --hotel-id <uuid> \
        --base-url http://127.0.0.1:8001

The key is read from ``REVORA_INTEGRATION_KEY`` or ``--key`` and is never
printed. The script demonstrates create, duplicate, update, stale, and cancel
outcomes against a local API only.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from datetime import UTC, datetime, timedelta

import httpx


def event_payload(
    *,
    event_id: str,
    event_type: str,
    timestamp: datetime,
    external_booking_id: str,
    status: str,
    adr: str,
    room_quantity: int = 2,
) -> dict[str, object]:
    return {
        "event_id": event_id,
        "event_type": event_type,
        "event_timestamp": timestamp.isoformat(),
        "source": "Local PMS simulator",
        "external_booking_id": external_booking_id,
        "booking_date": "2026-06-01",
        "arrival_date": "2026-06-10",
        "departure_date": "2026-06-12",
        "status": status,
        "room_quantity": room_quantity,
        "adr": adr,
        "market_segment": "Leisure",
        "room_type": "Deluxe",
        "channel": "Direct",
    }


def send(client: httpx.Client, url: str, key: str, payload: dict[str, object]) -> None:
    response = client.post(url, headers={"X-Integration-Key": key}, json=payload)
    try:
        body = response.json()
    except ValueError:
        body = {"error": response.text[:200]}
    print(
        f"{payload['event_type']:<18} {payload['event_id'][:8]} -> "
        f"{response.status_code} {body.get('status') or body.get('error', {}).get('code')}"
    )
    message = body.get("message") or body.get("error", {}).get("message")
    if message:
        print(f"  {message}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate PMS booking events")
    parser.add_argument(
        "--base-url", default=os.environ.get("REVORA_API_BASE_URL", "http://127.0.0.1:8001")
    )
    parser.add_argument("--key", default=os.environ.get("REVORA_INTEGRATION_KEY"))
    parser.add_argument("--hotel-id", required=True)
    parser.add_argument("--booking-id", default=f"SIM-{uuid.uuid4().hex[:8].upper()}")
    args = parser.parse_args()

    key = args.key
    if not key:
        print("Set REVORA_INTEGRATION_KEY or pass --key.", file=sys.stderr)
        return 2

    url = f"{args.base_url.rstrip('/')}/integrations/bookings/events"
    now = datetime.now(UTC)
    created_id = str(uuid.uuid4())

    with httpx.Client(timeout=15.0) as client:
        send(
            client,
            url,
            key,
            event_payload(
                event_id=created_id,
                event_type="booking.created",
                timestamp=now,
                external_booking_id=args.booking_id,
                status="confirmed",
                adr="150.00",
            ),
        )
        send(
            client,
            url,
            key,
            event_payload(
                event_id=created_id,
                event_type="booking.created",
                timestamp=now,
                external_booking_id=args.booking_id,
                status="confirmed",
                adr="150.00",
            ),
        )
        send(
            client,
            url,
            key,
            event_payload(
                event_id=str(uuid.uuid4()),
                event_type="booking.updated",
                timestamp=now + timedelta(seconds=1),
                external_booking_id=args.booking_id,
                status="confirmed",
                adr="175.00",
                room_quantity=3,
            ),
        )
        send(
            client,
            url,
            key,
            event_payload(
                event_id=str(uuid.uuid4()),
                event_type="booking.updated",
                timestamp=now - timedelta(hours=1),
                external_booking_id=args.booking_id,
                status="confirmed",
                adr="99.00",
            ),
        )
        send(
            client,
            url,
            key,
            event_payload(
                event_id=str(uuid.uuid4()),
                event_type="booking.cancelled",
                timestamp=now + timedelta(seconds=2),
                external_booking_id=args.booking_id,
                status="cancelled",
                adr="175.00",
            ),
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
