"""FastAPI REST API router (/api/*) with Pydantic validation and Swagger docs (/docs)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, EmailStr, Field

from app import auth, db, external, logic, notifications, queries, services, ticket_media

router = APIRouter(prefix="/api", tags=["RailSync API"])


# ---------------- PYDANTIC SCHEMAS ----------------
class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(default="", max_length=25)
    password: str = Field(min_length=6, max_length=100)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class PassengerInput(BaseModel):
    passenger_name: str = Field(min_length=2, max_length=120)
    age: int = Field(ge=1, le=120)
    gender: Literal["Male", "Female", "Other"]
    berth_preference: str = "No Preference"
    preferred_coach: Optional[str] = None
    preferred_seat: Optional[str] = None


class BookingRequest(BaseModel):
    train_id: int
    from_station_code: str
    to_station_code: str
    journey_date: str
    class_code: str
    contact_email: Optional[EmailStr] = None
    contact_phone: str = ""
    passengers: list[PassengerInput] = Field(min_length=1, max_length=6)


class CancelRequest(BaseModel):
    passenger_ids: Optional[list[int]] = None
    reason: str = "User Requested Cancellation"


class RefundEstimateRequest(BaseModel):
    gross_fare: float = Field(gt=0)
    class_code: str = "3A"
    ticket_status: Literal["CONFIRMED", "RAC", "WAITLIST"] = "CONFIRMED"
    hours_before_departure: float


class StationInput(BaseModel):
    code: str = Field(min_length=2, max_length=10)
    name: str = Field(min_length=2, max_length=120)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)


class StopInput(BaseModel):
    station_code: str
    arrival_time: Optional[str] = None
    departure_time: Optional[str] = None
    day_number: int = Field(default=1, ge=1, le=7)
    distance_km: int = Field(default=0, ge=0)
    platform: str = "1"
    halt_minutes: int = Field(default=0, ge=0)


class ClassInput(BaseModel):
    class_code: str
    total_seats: int = Field(default=24, ge=1, le=500)
    seats_per_coach: int = Field(default=24, ge=1, le=100)
    rac_limit: int = Field(default=4, ge=0, le=50)
    wl_limit: int = Field(default=15, ge=0, le=100)


class TrainCreateRequest(BaseModel):
    train_number: str = Field(pattern=r"^\d{4,6}$")
    name: str = Field(min_length=3, max_length=140)
    train_type: Literal["Rajdhani", "Shatabdi", "Vande Bharat", "Superfast", "Express"] = "Superfast"
    running_days: str = "Mon,Tue,Wed,Thu,Fri,Sat,Sun"
    classes: list[ClassInput] = Field(min_length=1)
    stops: list[StopInput] = Field(min_length=2)


class TrainUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=3, max_length=140)
    train_type: Optional[Literal["Rajdhani", "Shatabdi", "Vande Bharat", "Superfast", "Express"]] = None
    running_days: Optional[str] = None
    is_active: Optional[bool] = None


class ScheduleUpdateRequest(BaseModel):
    stops: list[StopInput] = Field(min_length=2)


# ---------------- AUTH HELPERS ----------------
def _require_user(cur, request: Request) -> dict:
    user = auth.get_current_user(cur, request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


def _require_admin(cur, request: Request) -> dict:
    user = _require_user(cur, request)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return user


# ---------------- HEALTH ----------------
@router.get("/health")
def health_check():
    try:
        with db.get_cursor() as cur:
            cur.execute("SELECT 1 AS ok")
            cur.fetchone()
        return {"status": "ok", "database": "mysql", "service": "RailSync"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"MySQL unavailable: {exc}")


# ---------------- AUTH ----------------
@router.post("/auth/register", status_code=201)
def api_register(payload: RegisterRequest, response: Response):
    with db.get_cursor(commit=True) as cur:
        cur.execute(queries.GET_USER_BY_EMAIL, (payload.email,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Email is already registered.")
        cur.execute(
            queries.INSERT_USER,
            (payload.full_name.strip(), payload.email.lower(), payload.phone.strip(), auth.hash_password(payload.password), "user"),
        )
        user_id = cur.lastrowid
        token, _ = auth.create_session(cur, user_id)
        cur.execute(queries.GET_USER_BY_ID, (user_id,))
        user = cur.fetchone()
    auth.set_session_cookie(response, token)
    return {"user": user, "token": token}


@router.post("/auth/login")
def api_login(payload: LoginRequest, response: Response):
    with db.get_cursor(commit=True) as cur:
        cur.execute(queries.GET_USER_BY_EMAIL, (payload.email,))
        row = cur.fetchone()
        if not row or not auth.verify_password(payload.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        token, _ = auth.create_session(cur, row["id"])
        user = {k: row[k] for k in ("id", "full_name", "email", "phone", "role", "created_at")}
    auth.set_session_cookie(response, token)
    return {"user": user, "token": token}


@router.post("/auth/logout")
def api_logout(request: Request, response: Response):
    token = auth.extract_token(request)
    with db.get_cursor(commit=True) as cur:
        auth.delete_session(cur, token)
    auth.clear_session_cookie(response)
    return {"success": True}


@router.get("/auth/me")
def api_me(request: Request):
    with db.get_cursor() as cur:
        return {"user": auth.get_current_user(cur, request)}


# ---------------- STATIONS & SEARCH ----------------
@router.get("/stations")
def api_stations(q: str = Query(default="")):
    with db.get_cursor() as cur:
        if q.strip():
            like = f"%{q.strip().lower()}%"
            cur.execute(queries.SEARCH_STATIONS, (like, like, like, like))
        else:
            cur.execute(queries.LIST_STATIONS)
        return {"stations": cur.fetchall()}


@router.get("/trains/search")
def api_search_trains(from_station: str = Query(alias="from"), to_station: str = Query(alias="to"), date: str = Query()):
    try:
        logic.parse_date(date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid journey date format (use YYYY-MM-DD).")

    with db.get_cursor() as cur:
        from_code = services.resolve_station_code(cur, from_station)
        to_code = services.resolve_station_code(cur, to_station)
        if not from_code:
            raise HTTPException(status_code=404, detail=f"Origin station not found for '{from_station}'.")
        if not to_code:
            raise HTTPException(status_code=404, detail=f"Destination station not found for '{to_station}'.")
        if from_code.upper() == to_code.upper():
            raise HTTPException(status_code=400, detail="Origin and destination stations cannot be the same.")
        try:
            return services.search_trains(cur, from_code.upper(), to_code.upper(), date)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))


@router.get("/trains/{train_id}/schedule")
def api_train_schedule(train_id: int):
    with db.get_cursor() as cur:
        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Train not found.")
        return {"train": services.get_train_details(cur, row)}


@router.get("/trains/{train_id}/availability")
def api_train_availability(
    train_id: int,
    from_station: str = Query(alias="from"),
    to_station: str = Query(alias="to"),
    date: str = Query(),
    class_code: Optional[str] = Query(default=None),
):
    with db.get_cursor() as cur:
        try:
            return services.get_availability_calendar(
                cur, train_id, from_station.strip().upper(), to_station.strip().upper(), date, class_code
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))


@router.get("/trains/{train_id}/seatmap")
def api_train_seatmap(
    train_id: int,
    from_station: str = Query(alias="from"),
    to_station: str = Query(alias="to"),
    date: str = Query(),
    class_code: str = Query(),
    coach: Optional[str] = Query(default=None),
):
    with db.get_cursor() as cur:
        try:
            return services.get_coach_seat_map(
                cur, train_id, from_station.strip().upper(), to_station.strip().upper(), date, class_code.upper(), coach
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))


# ---------------- PNR & REFUNDS ----------------
@router.get("/pnr/{pnr}")
def api_pnr_lookup(pnr: str):
    if not pnr.isdigit() or not (6 <= len(pnr) <= 14):
        raise HTTPException(status_code=400, detail="PNR must be 6–14 digits.")
    with db.get_cursor() as cur:
        cur.execute(queries.GET_BOOKING_BY_PNR, (pnr,))
        booking = cur.fetchone()
        if booking:
            hydrated = services.get_full_booking(cur, booking)
            return {
                "source": "railsync_mysql",
                "chart_status": logic.get_chart_status(hydrated["departure_datetime"]),
                "booking": hydrated,
            }
    # Optional hybrid fallback to live Indian Railways PNR API if configured in .env
    if len(pnr) == 10 and external.is_live_api_configured():
        live = external.fetch_live_pnr(pnr)
        if live and live.get("source") == "live_irctc":
            return {"source": "live_irctc", "live_pnr": live}
    raise HTTPException(status_code=404, detail=f"No reservation found for PNR {pnr}.")


@router.get("/live/train/{train_no}")
def api_live_train_status(train_no: str, start_day: int = Query(default=1, ge=0, le=4)):
    if not train_no.isdigit() or not (4 <= len(train_no) <= 6):
        raise HTTPException(status_code=400, detail="Train number must be 4–6 digits.")
    res = external.fetch_live_train_status(train_no, start_day)
    if res.get("source") == "unconfigured":
        raise HTTPException(status_code=503, detail=res["error"])
    if res.get("source") != "live_irctc":
        raise HTTPException(status_code=404, detail=res.get("error", "Live status unavailable."))
    return res


@router.get("/pnr/{pnr}/qr.svg")
def api_pnr_qr(pnr: str):
    with db.get_cursor() as cur:
        cur.execute(queries.GET_BOOKING_BY_PNR, (pnr,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Booking not found.")
        svg = ticket_media.generate_qr_svg(services.get_full_booking(cur, row))
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/pnr/{pnr}/pdf")
def api_pnr_pdf(pnr: str):
    with db.get_cursor() as cur:
        cur.execute(queries.GET_BOOKING_BY_PNR, (pnr,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Booking not found.")
        hydrated = services.get_full_booking(cur, row)
        pdf_bytes = ticket_media.generate_ticket_pdf(hydrated, logic.get_chart_status(hydrated["departure_datetime"]))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="RailSync-ERS-{pnr}.pdf"'},
    )


@router.post("/refunds/estimate")
def api_refund_estimate(payload: RefundEstimateRequest):
    now = datetime.now()
    fake_dep = now + timedelta(hours=payload.hours_before_departure)
    return {
        "estimate": logic.calculate_refund(
            gross_fare=payload.gross_fare,
            class_code=payload.class_code.upper(),
            ticket_status=payload.ticket_status,
            departure_datetime=fake_dep,
            now_dt=now,
        )
    }


# ---------------- BOOKINGS & CANCELLATION ----------------
@router.get("/bookings")
def api_my_bookings(request: Request):
    with db.get_cursor() as cur:
        user = _require_user(cur, request)
        cur.execute(queries.LIST_USER_BOOKINGS, (user["id"],))
        return {"bookings": [services.get_full_booking(cur, r) for r in cur.fetchall()]}


@router.post("/bookings", status_code=201)
def api_create_booking(payload: BookingRequest, request: Request):
    with db.get_cursor(commit=True) as cur:
        user = _require_user(cur, request)
        try:
            booking = services.create_booking_tx(
                cur,
                user=user,
                train_id=payload.train_id,
                from_code=payload.from_station_code,
                to_code=payload.to_station_code,
                journey_date_str=payload.journey_date,
                class_code=payload.class_code,
                contact_email=payload.contact_email or user["email"],
                contact_phone=payload.contact_phone or user["phone"],
                passengers=[p.model_dump() for p in payload.passengers],
            )
            email_sent = notifications.send_booking_confirmation(booking)
            return {"booking": booking, "email_sent": email_sent}
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))


@router.post("/bookings/{pnr}/cancel")
def api_cancel_booking(pnr: str, payload: CancelRequest, request: Request):
    with db.get_cursor(commit=True) as cur:
        user = _require_user(cur, request)
        try:
            res = services.cancel_booking_tx(cur, user, pnr, payload.passenger_ids, payload.reason)
            res["email_sent"] = notifications.send_cancellation_receipt(res["booking"], res["total_refund"], res["total_deduction"])
            return res
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))


# ---------------- ADMIN ----------------
@router.get("/admin/stats")
def api_admin_stats(request: Request):
    with db.get_cursor() as cur:
        _require_admin(cur, request)
        cur.execute(queries.ADMIN_STATS_TRAINS)
        t = cur.fetchone()
        cur.execute(queries.ADMIN_STATS_STATIONS)
        st = cur.fetchone()
        cur.execute(queries.ADMIN_STATS_USERS)
        u = cur.fetchone()
        cur.execute(queries.ADMIN_STATS_BOOKINGS)
        b = cur.fetchone()
        gross = logic.to_float(b["gross_revenue"])
        refunds = logic.to_float(b["total_refunds"])
        return {
            "stats": {
                "total_trains": int(t["total_trains"]),
                "active_trains": int(t["active_trains"]),
                "total_stations": int(st["total_stations"]),
                "total_users": int(u["total_users"]),
                "total_bookings": int(b["total_bookings"]),
                "confirmed_bookings": int(b["confirmed_bookings"]),
                "cancelled_bookings": int(b["cancelled_bookings"]),
                "queued_bookings": int(b["queued_bookings"]),
                "gross_revenue": gross,
                "total_refunds": refunds,
                "net_revenue": round(gross - refunds, 2),
            }
        }


@router.get("/admin/trains")
def api_admin_trains(request: Request):
    with db.get_cursor() as cur:
        _require_admin(cur, request)
        cur.execute(queries.LIST_ALL_TRAINS)
        return {"trains": [services.get_train_details(cur, r) for r in cur.fetchall()]}


@router.post("/admin/trains", status_code=201)
def api_admin_create_train(payload: TrainCreateRequest, request: Request):
    with db.get_cursor(commit=True) as cur:
        _require_admin(cur, request)
        cur.execute(queries.GET_TRAIN_BY_NUMBER, (payload.train_number,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail=f"Train {payload.train_number} already exists.")

        cur.execute(queries.INSERT_TRAIN, (payload.train_number, payload.name.strip(), payload.train_type, payload.running_days))
        train_id = cur.lastrowid

        for idx, s in enumerate(payload.stops, start=1):
            code = s.station_code.upper()
            cur.execute(queries.GET_STATION_BY_CODE, (code,))
            if not cur.fetchone():
                raise HTTPException(status_code=400, detail=f"Station {code} does not exist.")
            cur.execute(
                queries.INSERT_TRAIN_STOP,
                (
                    train_id, code, idx,
                    None if idx == 1 else (s.arrival_time or "00:00"),
                    None if idx == len(payload.stops) else (s.departure_time or "00:00"),
                    s.day_number, s.distance_km, s.platform, s.halt_minutes,
                ),
            )

        for c in payload.classes:
            cc = c.class_code.upper()
            d = logic.CLASS_DEFAULTS.get(cc, logic.CLASS_DEFAULTS["SL"])
            per_coach = max(1, min(c.total_seats, c.seats_per_coach))
            coaches = max(1, (c.total_seats + per_coach - 1) // per_coach)
            cur.execute(
                queries.INSERT_TRAIN_CLASS,
                (train_id, cc, d["name"], d["prefix"], coaches, per_coach, c.total_seats, c.rac_limit, c.wl_limit, d["min"], d["rate"], d["res"], d["sf"], d["gst"]),
            )

        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        return {"train": services.get_train_details(cur, cur.fetchone())}


@router.put("/admin/trains/{train_id}")
def api_admin_update_train(train_id: int, payload: TrainUpdateRequest, request: Request):
    with db.get_cursor(commit=True) as cur:
        _require_admin(cur, request)
        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        existing = cur.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Train not found.")
        cur.execute(
            queries.UPDATE_TRAIN,
            (
                payload.name or existing["name"],
                payload.train_type or existing["train_type"],
                payload.running_days or existing["running_days"],
                int(payload.is_active) if payload.is_active is not None else int(existing["is_active"]),
                train_id,
            ),
        )
        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        return {"train": services.get_train_details(cur, cur.fetchone())}


@router.delete("/admin/trains/{train_id}")
def api_admin_delete_train(train_id: int, request: Request):
    with db.get_cursor(commit=True) as cur:
        _require_admin(cur, request)
        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Train not found.")
        cur.execute(queries.COUNT_TRAIN_ACTIVE_BOOKINGS, (train_id,))
        active = int(cur.fetchone()["c"])
        if active > 0:
            raise HTTPException(status_code=409, detail=f"Train has {active} active booking(s). Deactivate it instead.")
        cur.execute(queries.COUNT_TRAIN_ALL_BOOKINGS, (train_id,))
        if int(cur.fetchone()["c"]) > 0:
            cur.execute(queries.DEACTIVATE_TRAIN, (train_id,))
            return {"success": True, "deactivated": True}
        cur.execute(queries.DELETE_TRAIN, (train_id,))
        return {"success": True, "deleted": True}


@router.put("/admin/trains/{train_id}/schedule")
def api_admin_update_schedule(train_id: int, payload: ScheduleUpdateRequest, request: Request):
    with db.get_cursor(commit=True) as cur:
        _require_admin(cur, request)
        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        existing = cur.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Train not found.")

        seen = set()
        prev_dist = -1
        for i, s in enumerate(payload.stops, start=1):
            code = s.station_code.upper()
            cur.execute(queries.GET_STATION_BY_CODE, (code,))
            if not cur.fetchone():
                raise HTTPException(status_code=400, detail=f"Stop {i}: Station {code} does not exist.")
            if code in seen:
                raise HTTPException(status_code=400, detail=f"Duplicate station {code} in schedule.")
            if s.distance_km < prev_dist:
                raise HTTPException(status_code=400, detail=f"Stop {i} ({code}): Distance must be non-decreasing.")
            seen.add(code)
            prev_dist = s.distance_km

        cur.execute(queries.DELETE_TRAIN_SCHEDULES, (train_id,))
        for idx, s in enumerate(payload.stops, start=1):
            cur.execute(
                queries.INSERT_TRAIN_STOP,
                (
                    train_id, s.station_code.upper(), idx,
                    None if idx == 1 else (s.arrival_time or "00:00"),
                    None if idx == len(payload.stops) else (s.departure_time or "00:00"),
                    s.day_number, s.distance_km, s.platform, s.halt_minutes,
                ),
            )
        return {"train": services.get_train_details(cur, existing)}


@router.post("/admin/stations", status_code=201)
def api_admin_add_station(payload: StationInput, request: Request):
    with db.get_cursor(commit=True) as cur:
        _require_admin(cur, request)
        code = payload.code.strip().upper()
        cur.execute(queries.GET_STATION_BY_CODE, (code,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail=f"Station {code} already exists.")
        cur.execute(queries.INSERT_STATION, (code, payload.name.strip(), payload.city.strip(), payload.state.strip()))
        return {"station": {"code": code, "name": payload.name.strip(), "city": payload.city.strip(), "state": payload.state.strip()}}


@router.delete("/admin/stations/{code}")
def api_admin_delete_station(code: str, request: Request):
    with db.get_cursor(commit=True) as cur:
        _require_admin(cur, request)
        cur.execute(queries.COUNT_STATION_USAGE, (code,))
        used = int(cur.fetchone()["usage_count"])
        if used > 0:
            raise HTTPException(status_code=409, detail=f"Station {code.upper()} is used in {used} schedule(s).")
        cur.execute(queries.DELETE_STATION, (code,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Station not found.")
        return {"success": True}


@router.get("/admin/bookings")
def api_admin_bookings(request: Request, q: str = "", status: str = ""):
    with db.get_cursor() as cur:
        _require_admin(cur, request)
        clean_q = q.strip()
        like = f"%{clean_q.lower()}%"
        cur.execute(queries.LIST_ALL_BOOKINGS_ADMIN, (clean_q, f"%{clean_q}%", f"%{clean_q}%", like, status.upper(), status.upper()))
        return {"bookings": [services.get_full_booking(cur, r) for r in cur.fetchall()]}


@router.get("/admin/refunds")
def api_admin_refunds(request: Request):
    with db.get_cursor() as cur:
        _require_admin(cur, request)
        cur.execute(queries.LIST_ALL_REFUNDS_ADMIN)
        return {"refunds": cur.fetchall()}
