"""Optional hybrid live Indian Railways PNR lookup via RapidAPI (read-only fallback)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

from app import config


def is_live_api_configured() -> bool:
    return bool(config.LIVE_RAIL_API_KEY and config.LIVE_RAIL_API_HOST and config.LIVE_RAIL_PNR_URL)


def fetch_live_pnr(pnr: str) -> Optional[dict[str, Any]]:
    """Query configured external Indian Railways PNR API if LIVE_RAIL_API_KEY is set."""
    if not is_live_api_configured():
        return None

    url = f"{config.LIVE_RAIL_PNR_URL}?{urllib.parse.urlencode({'pnrNumber': pnr})}"
    req = urllib.request.Request(
        url,
        headers={
            "x-rapidapi-key": config.LIVE_RAIL_API_KEY,
            "x-rapidapi-host": config.LIVE_RAIL_API_HOST,
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        return {"source": "live_error", "error": str(exc), "pnr": pnr}

    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not data:
        return {"source": "live_not_found", "pnr": pnr, "message": payload.get("message") if isinstance(payload, dict) else "PNR not found in live API."}

    passengers = []
    for p in data.get("PassengerStatus") or []:
        passengers.append({
            "number": p.get("Number"),
            "booking_status": p.get("BookingStatus") or p.get("BookingStatusNew") or "N/A",
            "current_status": p.get("CurrentStatus") or p.get("CurrentStatusNew") or "N/A",
            "coach": p.get("CurrentCoachId") or p.get("Coach") or "",
            "berth": p.get("CurrentBerthNo") or "",
        })

    return {
        "source": "live_irctc",
        "pnr": pnr,
        "train_number": data.get("TrainNo", ""),
        "train_name": data.get("TrainName", ""),
        "from_station": data.get("From", ""),
        "to_station": data.get("To", ""),
        "date_of_journey": data.get("Doj", ""),
        "class_code": data.get("Class", ""),
        "chart_prepared": bool(data.get("ChartPrepared")),
        "departure_time": data.get("DepartureTime", ""),
        "arrival_time": data.get("ArrivalTime", ""),
        "duration": data.get("Duration", ""),
        "passengers": passengers,
    }
