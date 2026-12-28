"""Core railway domain logic: fare calculation, segment availability, PNR generation, refunds & promotion."""

from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Optional

from app import queries

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

CLASS_FLAT_CANCEL_FEE = {
    "1A": 240.0,
    "EC": 240.0,
    "2A": 200.0,
    "CC": 200.0,
    "3A": 180.0,
    "SL": 120.0,
    "2S": 60.0,
}

CLERKAGE_FEE = 60.0

SLEEPER_BERTHS = ["LB", "MB", "UB", "LB", "MB", "UB", "SL", "SU"]
AC2_BERTHS = ["LB", "UB", "LB", "UB", "SL", "SU"]
AC1_BERTHS = ["LB", "UB"]
CHAIR_BERTHS = ["WS", "MS", "AS", "AS", "MS", "WS"]

CLASS_DEFAULTS = {
    "1A": {"name": "AC First Class", "prefix": "H", "min": 1400, "rate": 3.00, "res": 60, "sf": 75, "gst": 5, "rac": 0, "seats": 18},
    "2A": {"name": "AC 2 Tier", "prefix": "A", "min": 800, "rate": 1.95, "res": 50, "sf": 45, "gst": 5, "rac": 4, "seats": 24},
    "3A": {"name": "AC 3 Tier", "prefix": "B", "min": 550, "rate": 1.38, "res": 40, "sf": 45, "gst": 5, "rac": 6, "seats": 48},
    "SL": {"name": "Sleeper Class", "prefix": "S", "min": 200, "rate": 0.48, "res": 20, "sf": 30, "gst": 0, "rac": 6, "seats": 64},
    "CC": {"name": "AC Chair Car", "prefix": "C", "min": 450, "rate": 1.65, "res": 40, "sf": 45, "gst": 5, "rac": 4, "seats": 48},
    "EC": {"name": "Executive Chair Car", "prefix": "E", "min": 950, "rate": 2.95, "res": 60, "sf": 75, "gst": 5, "rac": 0, "seats": 20},
}


def to_float(val: Any) -> float:
    if isinstance(val, Decimal):
        return float(val)
    return float(val or 0.0)


def parse_date(date_str: str) -> date:
    return datetime.strptime(date_str, "%Y-%m-%d").date()


def get_day_short(journey_date: date | str) -> str:
    d = parse_date(journey_date) if isinstance(journey_date, str) else journey_date
    return d.strftime("%a")  # Mon..Sun


def does_train_run_on_date(running_days_str: str, journey_date: date | str) -> bool:
    if not running_days_str:
        return True
    day_short = get_day_short(journey_date).lower()
    return day_short in [d.strip().lower() for d in running_days_str.split(",")]


def combine_datetime(base_date: date | str, day_offset: int, time_str: Optional[str]) -> datetime:
    d = parse_date(base_date) if isinstance(base_date, str) else base_date
    target_date = d + timedelta(days=max(0, day_offset))
    t = (time_str or "00:00").strip()
    hh, mm = [int(x) for x in t.split(":")[:2]]
    return datetime(target_date.year, target_date.month, target_date.day, hh, mm, 0)


def compute_duration_minutes(dep_dt: datetime, arr_dt: datetime) -> int:
    return max(0, int(round((arr_dt - dep_dt).total_seconds() / 60)))


def format_duration(minutes: int) -> str:
    hrs, mins = divmod(max(0, minutes), 60)
    return f"{hrs}h {mins:02d}m"


def calculate_fare(class_row: dict[str, Any], distance_km: int) -> dict[str, Any]:
    safe_dist = max(1, int(distance_km))
    base_fare = max(to_float(class_row["base_fare_min"]), float(round(safe_dist * to_float(class_row["rate_per_km"]))))
    res_charge = to_float(class_row["reservation_charge"])
    sf_charge = to_float(class_row["superfast_charge"])
    gst_pct = to_float(class_row["gst_percent"])
    subtotal = base_fare + res_charge + sf_charge
    gst_amt = round(subtotal * (gst_pct / 100.0), 2)
    total = float(round(subtotal + gst_amt))

    return {
        "distance_km": safe_dist,
        "base_fare": base_fare,
        "reservation_charge": res_charge,
        "superfast_charge": sf_charge,
        "gst_percent": gst_pct,
        "gst_amount": gst_amt,
        "total_per_passenger": total,
    }


def get_berth_type(class_code: str, seat_num: int) -> str:
    idx = max(0, seat_num - 1)
    if class_code in ("CC", "EC", "2S"):
        return CHAIR_BERTHS[idx % len(CHAIR_BERTHS)]
    if class_code == "1A":
        return AC1_BERTHS[idx % len(AC1_BERTHS)]
    if class_code == "2A":
        return AC2_BERTHS[idx % len(AC2_BERTHS)]
    return SLEEPER_BERTHS[idx % len(SLEEPER_BERTHS)]


def build_seat_pool(class_row: dict[str, Any]) -> list[dict[str, str]]:
    total = int(class_row["total_seats"])
    per_coach = max(1, int(class_row["seats_per_coach"]))
    prefix = class_row["coach_prefix"]
    cc = class_row["class_code"]
    pool = []
    for i in range(total):
        coach_idx = (i // per_coach) + 1
        seat_num = (i % per_coach) + 1
        pool.append({
            "coach": f"{prefix}{coach_idx}",
            "seat_number": str(seat_num),
            "berth_type": get_berth_type(cc, seat_num),
        })
    return pool


def get_chart_status(departure_datetime: datetime | str, now_dt: Optional[datetime] = None) -> dict[str, Any]:
    now_dt = now_dt or datetime.now()
    if isinstance(departure_datetime, str):
        departure_datetime = datetime.fromisoformat(departure_datetime)
    diff_sec = (departure_datetime - now_dt).total_seconds()
    hours_left = round(diff_sec / 3600.0, 2)
    if diff_sec <= 0:
        return {"code": "DEPARTED", "label": "Train Departed", "badge": "wl", "countdown": "Departed", "hours_left": hours_left}
    total_mins = int(diff_sec // 60)
    days, rem = divmod(total_mins, 1440)
    hrs, mins = divmod(rem, 60)
    countdown = f"{days}d {hrs}h left" if days > 0 else f"{hrs}h {mins}m left"
    if hours_left <= 4:
        return {"code": "PREPARED", "label": "Chart Prepared", "badge": "rac", "countdown": countdown, "hours_left": hours_left}
    return {"code": "PENDING", "label": "Chart Not Prepared", "badge": "confirmed", "countdown": countdown, "hours_left": hours_left}


def assign_berth_from_pool(
    seat_pool: list[dict[str, str]],
    occupied_seats: set[str],
    berth_preference: str,
    exact_coach: Optional[str] = None,
    exact_seat: Optional[str] = None,
) -> Optional[dict[str, str]]:
    if exact_coach and exact_seat:
        target_key = f"{exact_coach}-{exact_seat}"
        if target_key not in occupied_seats:
            for seat in seat_pool:
                if seat["coach"] == exact_coach and seat["seat_number"] == str(exact_seat):
                    occupied_seats.add(target_key)
                    return seat

    pref_map = {
        "Lower": "LB",
        "Middle": "MB",
        "Upper": "UB",
        "Side Lower": "SL",
        "Side Upper": "SU",
        "Window": "WS",
        "Aisle": "AS",
    }
    desired = pref_map.get(berth_preference)
    chosen = None
    if desired:
        for seat in seat_pool:
            key = f"{seat['coach']}-{seat['seat_number']}"
            if seat["berth_type"] == desired and key not in occupied_seats:
                chosen = seat
                break
    if chosen is None:
        for seat in seat_pool:
            key = f"{seat['coach']}-{seat['seat_number']}"
            if key not in occupied_seats:
                chosen = seat
                break
    if chosen:
        occupied_seats.add(f"{chosen['coach']}-{chosen['seat_number']}")
    return chosen


def get_segment_occupancy(
    cur,
    train_id: int,
    journey_date: date | str,
    class_code: str,
    from_stop_order: int,
    to_stop_order: int,
    for_update: bool = False,
) -> dict[str, Any]:
    sql = queries.GET_SEGMENT_OCCUPANCY_FOR_UPDATE if for_update else queries.GET_SEGMENT_OCCUPANCY
    jdate = journey_date.isoformat() if isinstance(journey_date, date) else journey_date
    cur.execute(sql, (train_id, jdate, class_code, to_stop_order, from_stop_order))
    rows = cur.fetchall()

    occupied: set[str] = set()
    rac_used = 0
    wl_used = 0
    max_rac_q = 0
    max_wl_q = 0

    for r in rows:
        if r["status"] == "CONFIRMED":
            if r["coach"] and r["seat_number"]:
                occupied.add(f"{r['coach']}-{r['seat_number']}")
        elif r["status"] == "RAC":
            rac_used += 1
            if r["queue_number"] and r["queue_number"] > max_rac_q:
                max_rac_q = int(r["queue_number"])
        elif r["status"] == "WAITLIST":
            wl_used += 1
            if r["queue_number"] and r["queue_number"] > max_wl_q:
                max_wl_q = int(r["queue_number"])

    return {
        "occupied_seats": occupied,
        "confirmed_used": len(occupied),
        "rac_used": rac_used,
        "wl_used": wl_used,
        "max_rac_q": max_rac_q,
        "max_wl_q": max_wl_q,
    }


def get_availability_summary(
    cur,
    train_id: int,
    journey_date: date | str,
    class_row: dict[str, Any],
    from_stop_order: int,
    to_stop_order: int,
) -> dict[str, Any]:
    occ = get_segment_occupancy(cur, train_id, journey_date, class_row["class_code"], from_stop_order, to_stop_order)
    total = int(class_row["total_seats"])
    rac_limit = int(class_row["rac_limit"])
    wl_limit = int(class_row["wl_limit"])

    available = max(0, total - occ["confirmed_used"])
    rac_rem = max(0, rac_limit - occ["rac_used"])
    wl_rem = max(0, wl_limit - occ["wl_used"])

    if available > 0:
        status_code, status_label, badge_type = "AVL", f"AVAILABLE {available}", "available"
    elif rac_rem > 0:
        status_code, status_label, badge_type = "RAC", f"RAC {occ['rac_used'] + 1}", "rac"
    elif wl_rem > 0:
        status_code, status_label, badge_type = "WL", f"WL {occ['wl_used'] + 1}", "wl"
    else:
        status_code, status_label, badge_type = "REGRET", "NOT AVAILABLE", "full"

    return {
        "class_code": class_row["class_code"],
        "class_name": class_row["class_name"],
        "total_seats": total,
        "booked_confirmed": occ["confirmed_used"],
        "available_seats": available,
        "rac_limit": rac_limit,
        "rac_used": occ["rac_used"],
        "rac_remaining": rac_rem,
        "wl_limit": wl_limit,
        "wl_used": occ["wl_used"],
        "wl_remaining": wl_rem,
        "status_code": status_code,
        "status_label": status_label,
        "badge_type": badge_type,
        "bookable_count": available + rac_rem + wl_rem,
    }


def generate_unique_pnr(cur) -> str:
    prefixes = ["2", "4", "6", "8"]
    for _ in range(25):
        pnr = secrets.choice(prefixes) + str(secrets.randbelow(900_000_000) + 100_000_000)
        cur.execute(queries.CHECK_PNR_EXISTS, (pnr,))
        if not cur.fetchone():
            return pnr
    raise RuntimeError("Could not generate a unique 10-digit PNR.")


def generate_refund_ref() -> str:
    return f"REF-{str(int(datetime.now().timestamp() * 1000))[-6:]}-{secrets.token_hex(3).upper()}"


def generate_payment_ref() -> str:
    return f"PAY-RS-{str(int(datetime.now().timestamp() * 1000))[-6:]}-{secrets.token_hex(3).upper()}"


def calculate_refund(
    gross_fare: float,
    class_code: str,
    ticket_status: str,
    departure_datetime: datetime,
    now_dt: Optional[datetime] = None,
) -> dict[str, Any]:
    now_dt = now_dt or datetime.now()
    fare = max(0.0, to_float(gross_fare))
    if isinstance(departure_datetime, str):
        departure_datetime = datetime.fromisoformat(departure_datetime)

    hours_before = round((departure_datetime - now_dt).total_seconds() / 3600.0, 2)

    if ticket_status == "CANCELLED":
        return {
            "gross_fare": fare,
            "deduction_amount": 0.0,
            "refund_amount": 0.0,
            "refund_percent": 0,
            "hours_before_departure": hours_before,
            "policy_applied": "Already Cancelled",
            "eligible": False,
        }

    if hours_before <= 0:
        return {
            "gross_fare": fare,
            "deduction_amount": fare,
            "refund_amount": 0.0,
            "refund_percent": 0,
            "hours_before_departure": hours_before,
            "policy_applied": "Train has already departed — No refund applicable",
            "eligible": False,
        }

    if ticket_status in ("WAITLIST", "RAC"):
        if hours_before >= 0.5:
            fee = min(fare, CLERKAGE_FEE)
            refund = round(fare - fee, 2)
            return {
                "gross_fare": fare,
                "deduction_amount": fee,
                "refund_amount": refund,
                "refund_percent": round((refund / fare) * 100) if fare > 0 else 0,
                "hours_before_departure": hours_before,
                "policy_applied": f"{ticket_status} cancelled ≥ 30 min before departure (₹{CLERKAGE_FEE:.0f} clerkage fee)",
                "eligible": True,
            }
        return {
            "gross_fare": fare,
            "deduction_amount": fare,
            "refund_amount": 0.0,
            "refund_percent": 0,
            "hours_before_departure": hours_before,
            "policy_applied": f"{ticket_status} cancelled < 30 min before departure — Non-refundable",
            "eligible": False,
        }

    flat_fee = CLASS_FLAT_CANCEL_FEE.get(class_code.upper(), 120.0)

    if hours_before > 48:
        deduction = min(fare, flat_fee)
        refund = round(fare - deduction, 2)
        return {
            "gross_fare": fare,
            "deduction_amount": deduction,
            "refund_amount": refund,
            "refund_percent": round((refund / fare) * 100) if fare > 0 else 0,
            "hours_before_departure": hours_before,
            "policy_applied": f"Confirmed > 48 hrs before departure (Flat ₹{flat_fee:.0f} fee for {class_code})",
            "eligible": True,
        }

    if hours_before > 12:
        deduction = min(fare, max(flat_fee, round(fare * 0.25, 2)))
        refund = round(fare - deduction, 2)
        return {
            "gross_fare": fare,
            "deduction_amount": round(deduction, 2),
            "refund_amount": refund,
            "refund_percent": round((refund / fare) * 100) if fare > 0 else 0,
            "hours_before_departure": hours_before,
            "policy_applied": f"Confirmed 12–48 hrs before departure (25% deduction, min ₹{flat_fee:.0f})",
            "eligible": True,
        }

    if hours_before >= 4:
        deduction = min(fare, max(flat_fee, round(fare * 0.50, 2)))
        refund = round(fare - deduction, 2)
        return {
            "gross_fare": fare,
            "deduction_amount": round(deduction, 2),
            "refund_amount": refund,
            "refund_percent": round((refund / fare) * 100) if fare > 0 else 0,
            "hours_before_departure": hours_before,
            "policy_applied": f"Confirmed 4–12 hrs before departure (50% deduction, min ₹{flat_fee:.0f})",
            "eligible": True,
        }

    return {
        "gross_fare": fare,
        "deduction_amount": fare,
        "refund_amount": 0.0,
        "refund_percent": 0,
        "hours_before_departure": hours_before,
        "policy_applied": "Confirmed < 4 hrs before departure (After chart prep — Non-refundable)",
        "eligible": True,
    }


def derive_booking_status(passenger_statuses: list[str]) -> str:
    active = [s for s in passenger_statuses if s != "CANCELLED"]
    if not active:
        return "CANCELLED"
    has_cancelled = "CANCELLED" in passenger_statuses
    if all(s == "CONFIRMED" for s in active):
        return "PARTIAL" if has_cancelled else "CONFIRMED"
    if any(s == "CONFIRMED" for s in active):
        return "PARTIAL"
    if any(s == "RAC" for s in active):
        return "RAC"
    return "WAITLIST"


def promote_waitlisted_passengers(cur, train_id: int, journey_date: date | str, class_row: dict[str, Any]) -> int:
    """Promote overlapping RAC -> CONFIRMED and WAITLIST -> RAC inside an active MySQL transaction."""
    jdate = journey_date.isoformat() if isinstance(journey_date, date) else journey_date
    seat_pool = build_seat_pool(class_row)
    affected_bookings: set[int] = set()
    promoted = 0

    cur.execute(queries.GET_QUEUED_CANDIDATES, (train_id, jdate, class_row["class_code"], "RAC"))
    for cand in cur.fetchall():
        occ = get_segment_occupancy(cur, train_id, jdate, class_row["class_code"], cand["from_stop_order"], cand["to_stop_order"])
        if occ["confirmed_used"] < int(class_row["total_seats"]):
            seat = assign_berth_from_pool(seat_pool, occ["occupied_seats"], cand["berth_preference"])
            if seat:
                cur.execute(
                    queries.PROMOTE_PASSENGER_TO_CONFIRMED,
                    (seat["coach"], seat["seat_number"], seat["berth_type"], cand["id"]),
                )
                affected_bookings.add(cand["booking_id"])
                promoted += 1

    cur.execute(queries.GET_QUEUED_CANDIDATES, (train_id, jdate, class_row["class_code"], "WAITLIST"))
    for cand in cur.fetchall():
        occ = get_segment_occupancy(cur, train_id, jdate, class_row["class_code"], cand["from_stop_order"], cand["to_stop_order"])
        if occ["rac_used"] < int(class_row["rac_limit"]):
            next_q = occ["max_rac_q"] + 1
            cur.execute(queries.PROMOTE_PASSENGER_TO_RAC, (str(next_q), next_q, cand["id"]))
            affected_bookings.add(cand["booking_id"])
            promoted += 1

    for bid in affected_bookings:
        cur.execute(queries.GET_BOOKING_PASSENGER_STATUSES, (bid,))
        statuses = [r["status"] for r in cur.fetchall()]
        cur.execute(queries.UPDATE_BOOKING_STATUS, (derive_booking_status(statuses), bid))

    return promoted
