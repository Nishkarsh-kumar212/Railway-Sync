"""Shared service helpers that hydrate full booking/train views using explicit SQL queries."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Optional

from app import logic, queries


def _serialize_dt(val: Any) -> Any:
    if isinstance(val, datetime):
        return val.isoformat(timespec="seconds")
    if isinstance(val, date):
        return val.isoformat()
    return val


def get_segment_stops(cur, train_id: int, from_code: str, to_code: str) -> Optional[tuple[dict, dict]]:
    cur.execute(queries.GET_SEGMENT_STOP, (train_id, from_code))
    from_stop = cur.fetchone()
    cur.execute(queries.GET_SEGMENT_STOP, (train_id, to_code))
    to_stop = cur.fetchone()
    if not from_stop or not to_stop or int(from_stop["stop_order"]) >= int(to_stop["stop_order"]):
        return None
    return from_stop, to_stop


def get_train_details(cur, train_row: dict[str, Any]) -> dict[str, Any]:
    cur.execute(queries.GET_TRAIN_STOPS, (train_row["id"],))
    stops = cur.fetchall()
    cur.execute(queries.GET_TRAIN_CLASSES, (train_row["id"],))
    classes = [
        {
            **c,
            "base_fare_min": logic.to_float(c["base_fare_min"]),
            "rate_per_km": logic.to_float(c["rate_per_km"]),
            "reservation_charge": logic.to_float(c["reservation_charge"]),
            "superfast_charge": logic.to_float(c["superfast_charge"]),
            "gst_percent": logic.to_float(c["gst_percent"]),
        }
        for c in cur.fetchall()
    ]
    return {
        "id": train_row["id"],
        "train_number": train_row["train_number"],
        "name": train_row["name"],
        "train_type": train_row["train_type"],
        "running_days": train_row["running_days"],
        "is_active": bool(train_row["is_active"]),
        "created_at": _serialize_dt(train_row.get("created_at")),
        "stops": stops,
        "classes": classes,
    }


def get_full_booking(cur, booking_row: dict[str, Any]) -> dict[str, Any]:
    cur.execute(queries.GET_TRAIN_BY_ID, (booking_row["train_id"],))
    train = cur.fetchone()

    cur.execute(queries.GET_STATION_BY_CODE, (booking_row["from_station_code"],))
    from_station = cur.fetchone()
    cur.execute(queries.GET_STATION_BY_CODE, (booking_row["to_station_code"],))
    to_station = cur.fetchone()

    cur.execute(queries.GET_SEGMENT_STOP, (booking_row["train_id"], booking_row["from_station_code"]))
    from_stop = cur.fetchone()
    cur.execute(queries.GET_SEGMENT_STOP, (booking_row["train_id"], booking_row["to_station_code"]))
    to_stop = cur.fetchone()

    cur.execute(queries.GET_TRAIN_CLASS_BY_CODE, (booking_row["train_id"], booking_row["class_code"]))
    class_info = cur.fetchone()

    cur.execute(queries.GET_BOOKING_PASSENGERS, (booking_row["id"],))
    passengers = [
        {
            **p,
            "fare": logic.to_float(p["fare"]),
            "refund_amount": logic.to_float(p["refund_amount"]),
            "cancelled_at": _serialize_dt(p.get("cancelled_at")),
        }
        for p in cur.fetchall()
    ]

    cur.execute(queries.GET_BOOKING_REFUNDS, (booking_row["id"],))
    refunds = [
        {
            **r,
            "gross_fare": logic.to_float(r["gross_fare"]),
            "deduction_amount": logic.to_float(r["deduction_amount"]),
            "refund_amount": logic.to_float(r["refund_amount"]),
            "hours_before_departure": logic.to_float(r["hours_before_departure"]),
            "created_at": _serialize_dt(r.get("created_at")),
        }
        for r in cur.fetchall()
    ]

    cur.execute(queries.GET_USER_BY_ID, (booking_row["user_id"],))
    user = cur.fetchone()

    dep_dt = booking_row["departure_datetime"]
    arr_dt = booking_row["arrival_datetime"]
    if isinstance(dep_dt, str):
        dep_dt = datetime.fromisoformat(dep_dt)
    if isinstance(arr_dt, str):
        arr_dt = datetime.fromisoformat(arr_dt)
    dur_min = logic.compute_duration_minutes(dep_dt, arr_dt)

    return {
        "id": booking_row["id"],
        "pnr": booking_row["pnr"],
        "user_id": booking_row["user_id"],
        "user_name": user["full_name"] if user else "Passenger",
        "train_id": booking_row["train_id"],
        "train": {
            "id": train["id"],
            "train_number": train["train_number"],
            "name": train["name"],
            "train_type": train["train_type"],
        } if train else None,
        "from_station_code": booking_row["from_station_code"],
        "to_station_code": booking_row["to_station_code"],
        "from_station": from_station,
        "to_station": to_station,
        "from_stop": from_stop,
        "to_stop": to_stop,
        "journey_date": _serialize_dt(booking_row["journey_date"]),
        "departure_datetime": _serialize_dt(dep_dt),
        "arrival_datetime": _serialize_dt(arr_dt),
        "distance_km": int(booking_row["distance_km"]),
        "duration_minutes": dur_min,
        "duration_formatted": logic.format_duration(dur_min),
        "class_code": booking_row["class_code"],
        "class_name": class_info["class_name"] if class_info else booking_row["class_code"],
        "contact_email": booking_row["contact_email"],
        "contact_phone": booking_row["contact_phone"],
        "base_fare_total": logic.to_float(booking_row["base_fare_total"]),
        "charges_total": logic.to_float(booking_row["charges_total"]),
        "gst_total": logic.to_float(booking_row["gst_total"]),
        "total_fare": logic.to_float(booking_row["total_fare"]),
        "refunded_amount": logic.to_float(booking_row["refunded_amount"]),
        "status": booking_row["status"],
        "payment_ref": booking_row["payment_ref"],
        "booked_at": _serialize_dt(booking_row.get("booked_at")),
        "passengers": passengers,
        "refunds": refunds,
    }


def resolve_station_code(cur, raw_value: str) -> Optional[str]:
    """Resolve user input (code, 'CODE — Name (City)', station name, or city) to a station code."""
    text = (raw_value or "").strip()
    if not text:
        return None
    # Handle datalist format: "NDLS — New Delhi (New Delhi)"
    candidate = text.split("—", 1)[0].split("-", 1)[0].strip().upper()
    cur.execute(queries.GET_STATION_BY_CODE, (candidate,))
    row = cur.fetchone()
    if row:
        return row["code"]
    # Exact full input as code
    cur.execute(queries.GET_STATION_BY_CODE, (text.upper(),))
    row = cur.fetchone()
    if row:
        return row["code"]
    # Partial match on station name, city, or state
    like = f"%{text.lower()}%"
    cur.execute(queries.SEARCH_STATIONS, (like, like, like, like))
    matches = cur.fetchall()
    if matches:
        return matches[0]["code"]
    return None


def search_trains(cur, from_code: str, to_code: str, journey_date_str: str) -> dict[str, Any]:
    cur.execute(queries.GET_STATION_BY_CODE, (from_code,))
    from_station = cur.fetchone()
    cur.execute(queries.GET_STATION_BY_CODE, (to_code,))
    to_station = cur.fetchone()
    if not from_station or not to_station:
        raise ValueError("One or both selected stations do not exist.")

    jdate = logic.parse_date(journey_date_str)
    cur.execute(queries.SEARCH_TRAINS_BETWEEN_STATIONS, (from_code, to_code))
    matches = cur.fetchall()

    results = []
    for m in matches:
        runs = logic.does_train_run_on_date(m["running_days"], jdate)
        dist = max(1, int(m["to_dist"]) - int(m["from_dist"]))
        day_offset = max(0, int(m["to_day"]) - int(m["from_day"]))
        dep_dt = logic.combine_datetime(jdate, 0, m["dep_time"])
        arr_dt = logic.combine_datetime(jdate, day_offset, m["arr_time"])
        dur_min = logic.compute_duration_minutes(dep_dt, arr_dt)

        cur.execute(queries.GET_TRAIN_CLASSES, (m["id"],))
        classes = []
        for c in cur.fetchall():
            avail = logic.get_availability_summary(cur, m["id"], jdate, c, m["from_order"], m["to_order"])
            fare = logic.calculate_fare(c, dist)
            classes.append({**avail, "fare": fare})

        results.append({
            "train_id": m["id"],
            "train_number": m["train_number"],
            "name": m["name"],
            "train_type": m["train_type"],
            "running_days": m["running_days"],
            "runs_on_date": runs,
            "journey_date": jdate.isoformat(),
            "from_station": from_station,
            "to_station": to_station,
            "from_stop_order": int(m["from_order"]),
            "to_stop_order": int(m["to_order"]),
            "departure_time": m["dep_time"],
            "arrival_time": m["arr_time"],
            "day_offset": day_offset,
            "duration_minutes": dur_min,
            "duration_formatted": logic.format_duration(dur_min),
            "distance_km": dist,
            "intermediate_stops": max(0, int(m["to_order"]) - int(m["from_order"]) - 1),
            "from_platform": m["from_platform"],
            "to_platform": m["to_platform"],
            "classes": classes,
        })

    return {
        "query": {
            "from": from_station,
            "to": to_station,
            "date": jdate.isoformat(),
            "day": logic.get_day_short(jdate),
        },
        "count": len(results),
        "trains": results,
    }


def get_availability_calendar(
    cur,
    train_id: int,
    from_code: str,
    to_code: str,
    start_date_str: str,
    class_code: Optional[str] = None,
    days: int = 6,
) -> dict[str, Any]:
    cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
    train = cur.fetchone()
    if not train:
        raise LookupError("Train not found.")

    seg = get_segment_stops(cur, train_id, from_code, to_code)
    if not seg:
        raise ValueError("Invalid station pair for this train.")
    from_stop, to_stop = seg
    dist = max(1, int(to_stop["distance_km"]) - int(from_stop["distance_km"]))

    if class_code:
        cur.execute(queries.GET_TRAIN_CLASS_BY_CODE, (train_id, class_code))
        row = cur.fetchone()
        class_rows = [row] if row else []
    else:
        cur.execute(queries.GET_TRAIN_CLASSES, (train_id,))
        class_rows = cur.fetchall()

    if not class_rows:
        raise LookupError("Travel class not found on this train.")

    start_date = logic.parse_date(start_date_str)
    calendar = []
    for i in range(days):
        d = start_date + timedelta(days=i)
        runs = logic.does_train_run_on_date(train["running_days"], d)
        day_classes = []
        for c in class_rows:
            avail = logic.get_availability_summary(cur, train_id, d, c, int(from_stop["stop_order"]), int(to_stop["stop_order"]))
            fare = logic.calculate_fare(c, dist)
            day_classes.append({**avail, "fare": fare})
        calendar.append({
            "date": d.isoformat(),
            "day": logic.get_day_short(d),
            "runs_on_date": runs,
            "classes": day_classes,
        })

    return {
        "train": get_train_details(cur, train),
        "from_stop": from_stop,
        "to_stop": to_stop,
        "distance_km": dist,
        "calendar": calendar,
    }


def get_coach_seat_map(
    cur,
    train_id: int,
    from_code: str,
    to_code: str,
    journey_date_str: str,
    class_code: str,
    selected_coach: Optional[str] = None,
) -> dict[str, Any]:
    cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
    train = cur.fetchone()
    if not train:
        raise LookupError("Train not found.")
    seg = get_segment_stops(cur, train_id, from_code, to_code)
    if not seg:
        raise ValueError("Invalid station pair for this train.")
    from_stop, to_stop = seg
    cur.execute(queries.GET_TRAIN_CLASS_BY_CODE, (train_id, class_code))
    class_row = cur.fetchone()
    if not class_row:
        raise LookupError("Travel class not found on this train.")

    jdate = logic.parse_date(journey_date_str)
    occ = logic.get_segment_occupancy(cur, train_id, jdate, class_row["class_code"], int(from_stop["stop_order"]), int(to_stop["stop_order"]))
    pool = logic.build_seat_pool(class_row)

    coaches: dict[str, list[dict[str, Any]]] = {}
    for seat in pool:
        key = f"{seat['coach']}-{seat['seat_number']}"
        entry = {
            **seat,
            "is_booked": key in occ["occupied_seats"],
        }
        coaches.setdefault(seat["coach"], []).append(entry)

    coach_names = list(coaches.keys())
    active_coach = selected_coach if selected_coach in coaches else (coach_names[0] if coach_names else "")
    seats_in_coach = coaches.get(active_coach, [])
    dist = max(1, int(to_stop["distance_km"]) - int(from_stop["distance_km"]))

    return {
        "train": train,
        "from_stop": from_stop,
        "to_stop": to_stop,
        "journey_date": jdate.isoformat(),
        "class_row": class_row,
        "fare": logic.calculate_fare(class_row, dist),
        "coaches": coach_names,
        "active_coach": active_coach,
        "seats": seats_in_coach,
        "available_in_coach": sum(1 for s in seats_in_coach if not s["is_booked"]),
        "total_in_coach": len(seats_in_coach),
    }


def create_booking_tx(
    cur,
    user: dict[str, Any],
    train_id: int,
    from_code: str,
    to_code: str,
    journey_date_str: str,
    class_code: str,
    contact_email: str,
    contact_phone: str,
    passengers: list[dict[str, Any]],
) -> dict[str, Any]:
    """Execute atomic booking inside an open MySQL transaction (with FOR UPDATE locking)."""
    if not (1 <= len(passengers) <= 6):
        raise ValueError("You can book between 1 and 6 passengers per ticket.")

    cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
    train = cur.fetchone()
    if not train or not train["is_active"]:
        raise LookupError("Train not found or inactive.")

    jdate = logic.parse_date(journey_date_str)
    if not logic.does_train_run_on_date(train["running_days"], jdate):
        raise ValueError(f"Train {train['train_number']} does not operate on {logic.get_day_short(jdate)} ({jdate}).")

    seg = get_segment_stops(cur, train_id, from_code, to_code)
    if not seg:
        raise ValueError("Invalid station pair for this train.")
    from_stop, to_stop = seg

    cur.execute(queries.GET_TRAIN_CLASS_BY_CODE, (train_id, class_code))
    class_row = cur.fetchone()
    if not class_row:
        raise LookupError("Travel class not found on this train.")

    dist = max(1, int(to_stop["distance_km"]) - int(from_stop["distance_km"]))
    day_offset = max(0, int(to_stop["day_number"]) - int(from_stop["day_number"]))
    dep_dt = logic.combine_datetime(jdate, 0, from_stop["departure_time"])
    arr_dt = logic.combine_datetime(jdate, day_offset, to_stop["arrival_time"])

    if dep_dt <= datetime.now():
        raise ValueError("Cannot book a train that has already departed.")

    fare_info = logic.calculate_fare(class_row, dist)
    count = len(passengers)
    base_total = round(fare_info["base_fare"] * count, 2)
    charges_total = round((fare_info["reservation_charge"] + fare_info["superfast_charge"]) * count, 2)
    gst_total = round(fare_info["gst_amount"] * count, 2)
    grand_total = fare_info["total_per_passenger"] * count

    # Lock overlapping segment rows
    occ = logic.get_segment_occupancy(
        cur, train_id, jdate, class_row["class_code"],
        int(from_stop["stop_order"]), int(to_stop["stop_order"]),
        for_update=True,
    )
    total_cap = int(class_row["total_seats"]) + int(class_row["rac_limit"]) + int(class_row["wl_limit"])
    used_cap = occ["confirmed_used"] + occ["rac_used"] + occ["wl_used"]
    if used_cap + count > total_cap:
        raise RuntimeError(f"Insufficient availability. Only {max(0, total_cap - used_cap)} slot(s) remaining.")

    seat_pool = logic.build_seat_pool(class_row)
    pnr = logic.generate_unique_pnr(cur)
    pay_ref = logic.generate_payment_ref()

    assigned = []
    rac_used = occ["rac_used"]
    max_rac_q = occ["max_rac_q"]
    wl_used = occ["wl_used"]
    max_wl_q = occ["max_wl_q"]

    for p in passengers:
        pref = str(p.get("berth_preference") or "No Preference")
        exact_coach = p.get("preferred_coach") or None
        exact_seat = p.get("preferred_seat") or None
        if len(occ["occupied_seats"]) < int(class_row["total_seats"]):
            seat = logic.assign_berth_from_pool(seat_pool, occ["occupied_seats"], pref, exact_coach, exact_seat)
            status, coach, seat_num, btype, qnum = "CONFIRMED", seat["coach"], seat["seat_number"], seat["berth_type"], None
        elif rac_used < int(class_row["rac_limit"]):
            rac_used += 1
            max_rac_q += 1
            status, coach, seat_num, btype, qnum = "RAC", "RAC", str(max_rac_q), "SL", max_rac_q
        else:
            wl_used += 1
            max_wl_q += 1
            status, coach, seat_num, btype, qnum = "WAITLIST", "WL", str(max_wl_q), "WL", max_wl_q

        assigned.append({
            "passenger_name": str(p["passenger_name"]).strip(),
            "age": int(p["age"]),
            "gender": str(p["gender"]),
            "berth_preference": pref,
            "seat_number": seat_num,
            "coach": coach,
            "berth_type": btype,
            "status": status,
            "queue_number": qnum,
            "fare": fare_info["total_per_passenger"],
        })

    booking_status = logic.derive_booking_status([a["status"] for a in assigned])
    cur.execute(
        queries.INSERT_BOOKING,
        (
            pnr, user["id"], train_id, from_code.upper(), to_code.upper(),
            int(from_stop["stop_order"]), int(to_stop["stop_order"]), jdate.isoformat(),
            dep_dt, arr_dt, dist, class_row["class_code"],
            contact_email, contact_phone,
            base_total, charges_total, gst_total, grand_total,
            booking_status, pay_ref,
        ),
    )
    booking_id = cur.lastrowid

    for a in assigned:
        cur.execute(
            queries.INSERT_BOOKING_PASSENGER,
            (
                booking_id, a["passenger_name"], a["age"], a["gender"], a["berth_preference"],
                a["seat_number"], a["coach"], a["berth_type"], a["status"], a["queue_number"], a["fare"],
            ),
        )

    cur.execute(queries.GET_BOOKING_BY_ID, (booking_id,))
    return get_full_booking(cur, cur.fetchone())


def cancel_booking_tx(
    cur,
    user: dict[str, Any],
    pnr: str,
    passenger_ids: Optional[list[int]] = None,
    reason: str = "User Requested Cancellation",
) -> dict[str, Any]:
    """Atomically cancel selected passengers, calculate/record refunds, and promote RAC/WL passengers."""
    cur.execute(queries.GET_BOOKING_BY_PNR_FOR_UPDATE, (pnr,))
    booking = cur.fetchone()
    if not booking:
        raise LookupError(f"Booking {pnr} not found.")
    if booking["user_id"] != user["id"] and user["role"] != "admin":
        raise PermissionError("You do not have permission to cancel this booking.")

    cur.execute(queries.GET_BOOKING_PASSENGERS, (booking["id"],))
    all_pax = cur.fetchall()
    selected_set = set(passenger_ids) if passenger_ids else set()
    targets = [
        p for p in all_pax
        if p["status"] != "CANCELLED" and (not selected_set or int(p["id"]) in selected_set)
    ]
    if not targets:
        raise ValueError("No active passengers selected for cancellation.")

    now = datetime.now()
    total_refund = 0.0
    total_deduction = 0.0
    refund_records = []

    for p in targets:
        calc = logic.calculate_refund(
            gross_fare=p["fare"],
            class_code=booking["class_code"],
            ticket_status=p["status"],
            departure_datetime=booking["departure_datetime"],
            now_dt=now,
        )
        ref_ref = logic.generate_refund_ref()
        cur.execute(
            queries.INSERT_REFUND,
            (
                ref_ref, booking["id"], p["id"], booking["pnr"],
                calc["gross_fare"], calc["deduction_amount"], calc["refund_amount"],
                calc["hours_before_departure"], calc["policy_applied"], reason[:200],
            ),
        )
        cur.execute(queries.CANCEL_PASSENGER, (calc["refund_amount"], now, p["id"]))
        total_refund += calc["refund_amount"]
        total_deduction += calc["deduction_amount"]
        refund_records.append({"refund_ref": ref_ref, "passenger_name": p["passenger_name"], **calc})

    cur.execute(queries.GET_BOOKING_PASSENGER_STATUSES, (booking["id"],))
    new_status = logic.derive_booking_status([r["status"] for r in cur.fetchall()])
    new_refund_total = round(logic.to_float(booking["refunded_amount"]) + total_refund, 2)
    cur.execute(queries.UPDATE_BOOKING_AFTER_CANCEL, (new_status, new_refund_total, booking["id"]))

    cur.execute(queries.GET_TRAIN_CLASS_BY_CODE, (booking["train_id"], booking["class_code"]))
    class_row = cur.fetchone()
    promoted = logic.promote_waitlisted_passengers(cur, booking["train_id"], booking["journey_date"], class_row) if class_row else 0

    cur.execute(queries.GET_BOOKING_BY_ID, (booking["id"],))
    return {
        "total_refund": round(total_refund, 2),
        "total_deduction": round(total_deduction, 2),
        "refunds": refund_records,
        "promoted_count": promoted,
        "booking": get_full_booking(cur, cur.fetchone()),
    }
