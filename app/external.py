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


def _clean_station_list(raw_list: Any) -> list[dict[str, Any]]:
    cleaned = []
    for item in raw_list or []:
        if not isinstance(item, dict) or not item.get("station_code"):
            continue
        cleaned.append({
            "station_code": item.get("station_code", ""),
            "station_name": item.get("station_name", ""),
            "distance_from_source": item.get("distance_from_source") or 0,
            "sta": item.get("sta") or "—",
            "std": item.get("std") or "—",
            "eta": item.get("eta") or "—",
            "etd": item.get("etd") or "—",
            "arrival_delay": int(item.get("arrival_delay") or 0),
            "platform_number": item.get("platform_number") or "—",
            "halt": item.get("halt") or 0,
            "a_day": item.get("a_day") or 0,
        })
    return cleaned


def fetch_live_train_status(train_no: str, start_day: int = 1) -> dict[str, Any]:
    """Fetch real-time Indian Railways running status (current station, delay, ETA, stops)."""
    if not is_live_api_configured():
        return {"source": "unconfigured", "error": "LIVE_RAIL_API_KEY is not configured."}

    params = urllib.parse.urlencode({"trainNo": train_no.strip(), "startDay": max(0, min(4, int(start_day)))})
    url = f"{config.LIVE_RAIL_STATUS_URL}?{params}"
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
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        return {"source": "live_error", "error": f"Live API error: {exc}"}

    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not data.get("train_number"):
        return {
            "source": "live_not_found",
            "error": (payload.get("message") if isinstance(payload, dict) else None) or f"No live status found for train {train_no}.",
        }

    dist = int(data.get("distance_from_source") or 0)
    total_dist = max(1, int(data.get("total_distance") or 1))
    progress_pct = max(0, min(100, round((dist / total_dist) * 100)))

    return {
        "source": "live_irctc",
        "train_number": data.get("train_number", train_no),
        "train_name": data.get("train_name", ""),
        "from_code": data.get("source", ""),
        "from_name": data.get("source_stn_name", ""),
        "to_code": data.get("destination", ""),
        "to_name": data.get("dest_stn_name", ""),
        "train_start_date": data.get("train_start_date", ""),
        "current_station_code": data.get("current_station_code", ""),
        "current_station_name": str(data.get("current_station_name", "")).rstrip("~"),
        "delay_minutes": int(data.get("delay") or 0),
        "status_as_of": data.get("status_as_of", ""),
        "platform_number": data.get("platform_number") or "—",
        "eta": data.get("eta") or "—",
        "etd": data.get("etd") or "—",
        "distance_from_source": dist,
        "total_distance": int(data.get("total_distance") or 0),
        "progress_pct": progress_pct,
        "avg_speed": data.get("avg_speed") or 0,
        "pantry_available": bool(data.get("pantry_available")),
        "previous_stations": _clean_station_list(data.get("previous_stations")),
        "upcoming_stations": _clean_station_list(data.get("upcoming_stations")),
    }
