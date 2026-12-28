"""Server-rendered HTML + CSS page routes powered by FastAPI + Jinja2 Templates."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app import auth, config, db, external, logic, notifications, queries, services, ticket_media

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(config.TEMPLATES_DIR))

templates.env.globals["DAY_NAMES"] = logic.DAY_NAMES
templates.env.globals["ALL_BERTHS"] = ["No Preference", "Lower", "Middle", "Upper", "Side Lower", "Side Upper", "Window", "Aisle"]


def _fmt_inr(value) -> str:
    try:
        n = float(value or 0)
    except (TypeError, ValueError):
        n = 0.0
    if n == int(n):
        return f"₹{int(n):,}"
    return f"₹{n:,.2f}"


templates.env.filters["inr"] = _fmt_inr


def _ctx(request: Request, user: Optional[dict], active: str, **extra) -> dict:
    return {
        "request": request,
        "user": user,
        "active": active,
        "flash_ok": request.query_params.get("ok"),
        "flash_err": request.query_params.get("err"),
        "today_iso": date.today().isoformat(),
        "default_date": (date.today() + timedelta(days=3)).isoformat(),
        **extra,
    }


def _redirect(url: str, ok: Optional[str] = None, err: Optional[str] = None, status_code: int = 303) -> RedirectResponse:
    sep = "&" if "?" in url else "?"
    if ok:
        url = f"{url}{sep}ok={quote_plus(ok)}"
    elif err:
        url = f"{url}{sep}err={quote_plus(err)}"
    return RedirectResponse(url=url, status_code=status_code)


def _db_unavailable_page(request: Request, exc: Exception) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="db_setup.html",
        context={
            "request": request,
            "user": None,
            "active": "search",
            "error_msg": str(exc),
            "mysql_host": config.MYSQL_HOST,
            "mysql_port": config.MYSQL_PORT,
            "mysql_user": config.MYSQL_USER,
            "mysql_database": config.MYSQL_DATABASE,
        },
        status_code=503,
    )


# ---------------- HOME & TRAIN SEARCH ----------------
@router.get("/", response_class=HTMLResponse)
def page_home(
    request: Request,
    from_code: str = Query(default="NDLS", alias="from"),
    to_code: str = Query(default="MMCT", alias="to"),
    journey_date: Optional[str] = Query(default=None, alias="date"),
    sort: str = Query(default="departure"),
    train_type: str = Query(default="ALL"),
):
    jdate = journey_date or (date.today() + timedelta(days=3)).isoformat()
    try:
        with db.get_cursor() as cur:
            user = auth.get_current_user(cur, request)
            cur.execute(queries.LIST_STATIONS)
            stations = cur.fetchall()

            results = None
            search_err = None
            resolved_from = services.resolve_station_code(cur, from_code) if from_code else None
            resolved_to = services.resolve_station_code(cur, to_code) if to_code else None

            if from_code and not resolved_from:
                search_err = f"Could not find origin station matching '{from_code}'."
            elif to_code and not resolved_to:
                search_err = f"Could not find destination station matching '{to_code}'."
            elif resolved_from and resolved_to and resolved_from.upper() == resolved_to.upper():
                search_err = "Origin and destination stations cannot be the same."
            elif resolved_from and resolved_to:
                try:
                    results = services.search_trains(cur, resolved_from.upper(), resolved_to.upper(), jdate)
                    trains = results["trains"]
                    if train_type != "ALL":
                        trains = [t for t in trains if t["train_type"] == train_type]
                    if sort == "duration":
                        trains = sorted(trains, key=lambda t: t["duration_minutes"])
                    elif sort == "fare":
                        trains = sorted(trains, key=lambda t: min((c["fare"]["total_per_passenger"] for c in t["classes"]), default=0))
                    results["all_types"] = sorted({t["train_type"] for t in results["trains"]})
                    results["filtered_trains"] = trains
                except ValueError as exc:
                    search_err = str(exc)

            display_from = (resolved_from or from_code).upper()
            display_to = (resolved_to or to_code).upper()
            from_station_label = next((f"{s['code']} — {s['name']} ({s['city']})" for s in stations if s["code"] == display_from), from_code)
            to_station_label = next((f"{s['code']} — {s['name']} ({s['city']})" for s in stations if s["code"] == display_to), to_code)

            return templates.TemplateResponse(
                request=request,
                name="search.html",
                context=_ctx(
                    request, user, "search",
                    stations=stations,
                    from_code=display_from,
                    to_code=display_to,
                    from_station_label=from_station_label,
                    to_station_label=to_station_label,
                    journey_date=jdate,
                    sort=sort,
                    train_type=train_type,
                    results=results,
                    search_err=search_err,
                ),
            )
    except Exception as exc:
        return _db_unavailable_page(request, exc)


# ---------------- AVAILABILITY & SCHEDULE ----------------
@router.get("/availability/{train_id}", response_class=HTMLResponse)
def page_availability(
    request: Request,
    train_id: int,
    from_code: str = Query(alias="from"),
    to_code: str = Query(alias="to"),
    journey_date: str = Query(alias="date"),
    class_code: Optional[str] = Query(default=None),
):
    try:
        with db.get_cursor() as cur:
            user = auth.get_current_user(cur, request)
            data = services.get_availability_calendar(cur, train_id, from_code.upper(), to_code.upper(), journey_date, class_code, days=6)
            return templates.TemplateResponse(
                request=request,
                name="availability.html",
                context=_ctx(request, user, "search", data=data, selected_class=class_code, from_code=from_code.upper(), to_code=to_code.upper(), journey_date=journey_date),
            )
    except Exception as exc:
        return _redirect("/", err=str(exc))


# ---------------- COACH SEAT MAP ----------------
@router.get("/seatmap/{train_id}", response_class=HTMLResponse)
def page_seatmap(
    request: Request,
    train_id: int,
    from_code: str = Query(alias="from"),
    to_code: str = Query(alias="to"),
    journey_date: str = Query(alias="date"),
    class_code: str = Query(alias="class_code"),
    coach: Optional[str] = Query(default=None),
):
    try:
        with db.get_cursor() as cur:
            user = auth.get_current_user(cur, request)
            smap = services.get_coach_seat_map(cur, train_id, from_code.upper(), to_code.upper(), journey_date, class_code.upper(), coach)
            return templates.TemplateResponse(
                request=request,
                name="seatmap.html",
                context=_ctx(request, user, "search", smap=smap, from_code=from_code.upper(), to_code=to_code.upper(), journey_date=journey_date),
            )
    except Exception as exc:
        return _redirect("/", err=str(exc))


# ---------------- AUTH PAGES ----------------
@router.get("/login", response_class=HTMLResponse)
def page_login(request: Request, next_url: str = Query(default="/", alias="next")):
    try:
        with db.get_cursor() as cur:
            user = auth.get_current_user(cur, request)
        return templates.TemplateResponse(request=request, name="auth.html", context=_ctx(request, user, "login", mode="login", next_url=next_url))
    except Exception as exc:
        return _db_unavailable_page(request, exc)


@router.post("/login")
def post_login(request: Request, email: str = Form(...), password: str = Form(...), next_url: str = Form(default="/")):
    with db.get_cursor(commit=True) as cur:
        cur.execute(queries.GET_USER_BY_EMAIL, (email.strip(),))
        row = cur.fetchone()
        if not row or not auth.verify_password(password, row["password_hash"]):
            return _redirect(f"/login?next={quote_plus(next_url)}", err="Invalid email or password.")
        token, _ = auth.create_session(cur, row["id"])
    safe_next = next_url if next_url.startswith("/") else "/"
    resp = _redirect(safe_next, ok=f"Welcome back, {row['full_name']}!")
    auth.set_session_cookie(resp, token)
    return resp


@router.get("/register", response_class=HTMLResponse)
def page_register(request: Request):
    try:
        with db.get_cursor() as cur:
            user = auth.get_current_user(cur, request)
        return templates.TemplateResponse(request=request, name="auth.html", context=_ctx(request, user, "register", mode="register", next_url="/"))
    except Exception as exc:
        return _db_unavailable_page(request, exc)


@router.post("/register")
def post_register(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(default=""),
    password: str = Form(...),
):
    if len(full_name.strip()) < 2:
        return _redirect("/register", err="Full name must be at least 2 characters.")
    if len(password) < 6:
        return _redirect("/register", err="Password must be at least 6 characters.")
    with db.get_cursor(commit=True) as cur:
        cur.execute(queries.GET_USER_BY_EMAIL, (email.strip(),))
        if cur.fetchone():
            return _redirect("/register", err="An account with this email already exists.")
        cur.execute(
            queries.INSERT_USER,
            (full_name.strip(), email.strip().lower(), phone.strip(), auth.hash_password(password), "user"),
        )
        token, _ = auth.create_session(cur, cur.lastrowid)
    resp = _redirect("/", ok=f"Account created! Welcome, {full_name.strip()}.")
    auth.set_session_cookie(resp, token)
    return resp


@router.post("/logout")
def post_logout(request: Request):
    token = auth.extract_token(request)
    with db.get_cursor(commit=True) as cur:
        auth.delete_session(cur, token)
    resp = _redirect("/", ok="Signed out successfully.")
    auth.clear_session_cookie(resp)
    return resp


# ---------------- BOOKING ----------------
@router.get("/book", response_class=HTMLResponse)
def page_book(
    request: Request,
    train_id: int = Query(),
    from_code: str = Query(alias="from"),
    to_code: str = Query(alias="to"),
    journey_date: str = Query(alias="date"),
    class_code: str = Query(alias="class_code"),
    pax_count: int = Query(default=1, ge=1, le=6),
    preferred_coach: str = Query(default=""),
    preferred_seat: str = Query(default=""),
):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user:
            next_u = f"/book?train_id={train_id}&from={from_code}&to={to_code}&date={journey_date}&class_code={class_code}&pax_count={pax_count}"
            return _redirect(f"/login?next={quote_plus(next_u)}", err="Please sign in to book a railway ticket.")

        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        train = cur.fetchone()
        seg = services.get_segment_stops(cur, train_id, from_code.upper(), to_code.upper()) if train else None
        if not train or not seg:
            return _redirect("/", err="Invalid train or route segment.")
        from_stop, to_stop = seg
        cur.execute(queries.GET_TRAIN_CLASS_BY_CODE, (train_id, class_code.upper()))
        class_row = cur.fetchone()
        if not class_row:
            return _redirect("/", err="Selected travel class not found.")

        dist = max(1, int(to_stop["distance_km"]) - int(from_stop["distance_km"]))
        fare = logic.calculate_fare(class_row, dist)
        avail = logic.get_availability_summary(cur, train_id, journey_date, class_row, int(from_stop["stop_order"]), int(to_stop["stop_order"]))

        return templates.TemplateResponse(
            request=request,
            name="book.html",
            context=_ctx(
                request, user, "search",
                train=train, from_stop=from_stop, to_stop=to_stop,
                class_row=class_row, fare=fare, avail=avail,
                journey_date=journey_date, pax_count=pax_count,
                grand_total=fare["total_per_passenger"] * pax_count,
                preferred_coach=preferred_coach,
                preferred_seat=preferred_seat,
            ),
        )


@router.post("/book")
async def post_book(request: Request):
    form = await request.form()
    train_id = int(form.get("train_id", 0))
    from_code = str(form.get("from_station_code", "")).upper()
    to_code = str(form.get("to_station_code", "")).upper()
    journey_date = str(form.get("journey_date", ""))
    class_code = str(form.get("class_code", "")).upper()
    contact_email = str(form.get("contact_email", "")).strip()
    contact_phone = str(form.get("contact_phone", "")).strip()
    pax_count = int(form.get("pax_count", 1))

    passengers = []
    for i in range(1, pax_count + 1):
        name = str(form.get(f"pax_name_{i}", "")).strip()
        if not name:
            continue
        passengers.append({
            "passenger_name": name,
            "age": int(form.get(f"pax_age_{i}", 25)),
            "gender": str(form.get(f"pax_gender_{i}", "Male")),
            "berth_preference": str(form.get(f"pax_berth_{i}", "No Preference")),
            "preferred_coach": str(form.get(f"pax_coach_{i}", "")) or None,
            "preferred_seat": str(form.get(f"pax_seat_{i}", "")) or None,
        })

    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user:
            return _redirect("/login", err="Please sign in first.")
        try:
            booking = services.create_booking_tx(
                cur, user, train_id, from_code, to_code, journey_date,
                class_code, contact_email or user["email"], contact_phone or user["phone"], passengers,
            )
            sent = notifications.send_booking_confirmation(booking)
            note = " E-ticket sent to your email." if sent else ""
            return _redirect(f"/pnr?pnr={booking['pnr']}", ok=f"Ticket confirmed! Your 10-digit PNR is {booking['pnr']}.{note}")
        except Exception as exc:
            return _redirect(
                f"/book?train_id={train_id}&from={from_code}&to={to_code}&date={journey_date}&class_code={class_code}&pax_count={pax_count}",
                err=str(exc),
            )


# ---------------- PNR STATUS ----------------
@router.get("/pnr", response_class=HTMLResponse)
def page_pnr(request: Request, pnr: str = Query(default="")):
    try:
        with db.get_cursor() as cur:
            user = auth.get_current_user(cur, request)
            booking = None
            chart_info = None
            live_pnr = None
            pnr_err = None
            clean = pnr.strip()
            if clean:
                if not clean.isdigit() or not (6 <= len(clean) <= 14):
                    pnr_err = "Please enter a valid 10-digit PNR number."
                else:
                    cur.execute(queries.GET_BOOKING_BY_PNR, (clean,))
                    row = cur.fetchone()
                    if row:
                        booking = services.get_full_booking(cur, row)
                        chart_info = logic.get_chart_status(booking["departure_datetime"])
                    elif len(clean) == 10 and external.is_live_api_configured():
                        res = external.fetch_live_pnr(clean)
                        if res and res.get("source") == "live_irctc":
                            live_pnr = res
                        else:
                            pnr_err = (res or {}).get("message") or (res or {}).get("error") or f"No reservation found for PNR {clean}."
                    else:
                        pnr_err = f"No RailSync reservation found for PNR {clean}."
            return templates.TemplateResponse(
                request=request,
                name="pnr.html",
                context=_ctx(
                    request, user, "pnr",
                    pnr_query=clean,
                    booking=booking,
                    chart_info=chart_info,
                    live_pnr=live_pnr,
                    live_api_enabled=external.is_live_api_configured(),
                    pnr_err=pnr_err,
                ),
            )
    except Exception as exc:
        return _db_unavailable_page(request, exc)


@router.get("/live-status", response_class=HTMLResponse)
def page_live_status(request: Request, train_no: str = Query(default=""), start_day: int = Query(default=1, ge=0, le=4)):
    user = None
    try:
        with db.get_cursor() as cur:
            user = auth.get_current_user(cur, request)
    except Exception:
        pass
    clean = train_no.strip()
    live_data = None
    live_err = None
    if clean:
        if not clean.isdigit() or not (4 <= len(clean) <= 6):
            live_err = "Please enter a valid 4–6 digit Indian Railways train number (e.g., 12952)."
        else:
            res = external.fetch_live_train_status(clean, start_day)
            if res.get("source") == "live_irctc":
                live_data = res
            else:
                live_err = res.get("error", "Could not fetch live running status.")
    return templates.TemplateResponse(
        request=request,
        name="live_status.html",
        context=_ctx(
            request, user, "live",
            train_no=clean,
            start_day=start_day,
            live_data=live_data,
            live_err=live_err,
            live_api_enabled=external.is_live_api_configured(),
        ),
    )


@router.get("/pnr/{pnr}/qr.svg")
def page_pnr_qr(pnr: str):
    with db.get_cursor() as cur:
        cur.execute(queries.GET_BOOKING_BY_PNR, (pnr,))
        row = cur.fetchone()
        if not row:
            return Response(status_code=404)
        svg = ticket_media.generate_qr_svg(services.get_full_booking(cur, row))
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/pnr/{pnr}/pdf")
def page_pnr_pdf(pnr: str):
    with db.get_cursor() as cur:
        cur.execute(queries.GET_BOOKING_BY_PNR, (pnr,))
        row = cur.fetchone()
        if not row:
            return _redirect("/pnr", err=f"PNR {pnr} not found.")
        hydrated = services.get_full_booking(cur, row)
        pdf_bytes = ticket_media.generate_ticket_pdf(hydrated, logic.get_chart_status(hydrated["departure_datetime"]))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="RailSync-ERS-{pnr}.pdf"'},
    )


# ---------------- MY BOOKINGS & CANCELLATION ----------------
@router.get("/bookings", response_class=HTMLResponse)
def page_bookings(request: Request, status: str = Query(default="ALL")):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user:
            return templates.TemplateResponse(request=request, name="bookings.html", context=_ctx(request, None, "bookings", bookings=[], status_filter=status))
        cur.execute(queries.LIST_USER_BOOKINGS, (user["id"],))
        all_bookings = [services.get_full_booking(cur, r) for r in cur.fetchall()]
        if status == "QUEUED":
            filtered = [b for b in all_bookings if b["status"] in ("RAC", "WAITLIST")]
        elif status != "ALL":
            filtered = [b for b in all_bookings if b["status"] == status]
        else:
            filtered = all_bookings
        return templates.TemplateResponse(request=request, name="bookings.html", context=_ctx(request, user, "bookings", bookings=filtered, status_filter=status))


@router.get("/bookings/{pnr}/cancel", response_class=HTMLResponse)
def page_cancel_preview(request: Request, pnr: str):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user:
            return _redirect("/login?next=" + quote_plus(f"/bookings/{pnr}/cancel"), err="Please sign in to cancel tickets.")
        cur.execute(queries.GET_BOOKING_BY_PNR, (pnr,))
        row = cur.fetchone()
        if not row:
            return _redirect("/bookings", err="Booking not found.")
        if row["user_id"] != user["id"] and user["role"] != "admin":
            return _redirect("/bookings", err="You do not have permission to cancel this booking.")
        booking = services.get_full_booking(cur, row)
        now = datetime.now()
        previews = []
        for p in booking["passengers"]:
            if p["status"] == "CANCELLED":
                continue
            calc = logic.calculate_refund(p["fare"], booking["class_code"], p["status"], booking["departure_datetime"], now)
            previews.append({"pax": p, "calc": calc})
        total_refund = round(sum(x["calc"]["refund_amount"] for x in previews), 2)
        total_deduction = round(sum(x["calc"]["deduction_amount"] for x in previews), 2)
        return templates.TemplateResponse(
            request=request, name="cancel.html",
            context=_ctx(request, user, "bookings", booking=booking, previews=previews, total_refund=total_refund, total_deduction=total_deduction),
        )


@router.post("/bookings/{pnr}/cancel")
async def post_cancel(request: Request, pnr: str):
    form = await request.form()
    pax_ids = [int(x) for x in form.getlist("passenger_ids") if str(x).isdigit()]
    reason = str(form.get("reason", "Change of travel plans"))
    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user:
            return _redirect("/login", err="Please sign in first.")
        try:
            res = services.cancel_booking_tx(cur, user, pnr, pax_ids, reason)
            notifications.send_cancellation_receipt(res["booking"], res["total_refund"], res["total_deduction"])
            extra = f" ({res['promoted_count']} RAC/WL passenger(s) auto-promoted!)" if res["promoted_count"] > 0 else ""
            return _redirect(f"/pnr?pnr={pnr}", ok=f"Cancelled! Automatic refund of ₹{res['total_refund']:.2f} processed.{extra}")
        except Exception as exc:
            return _redirect(f"/bookings/{pnr}/cancel", err=str(exc))


# ---------------- REFUND CALCULATOR ----------------
@router.get("/refund-calculator", response_class=HTMLResponse)
def page_refund_calc(
    request: Request,
    class_code: str = Query(default="3A"),
    ticket_status: str = Query(default="CONFIRMED"),
    gross_fare: float = Query(default=2240.0),
    hours_before: float = Query(default=36.0),
):
    now = datetime.now()
    estimate = logic.calculate_refund(gross_fare, class_code.upper(), ticket_status.upper(), now + timedelta(hours=hours_before), now)
    user = None
    try:
        with db.get_cursor() as cur:
            user = auth.get_current_user(cur, request)
    except Exception:
        pass
    return templates.TemplateResponse(
        request=request, name="refund_calc.html",
        context=_ctx(request, user, "refunds", class_code=class_code.upper(), ticket_status=ticket_status.upper(), gross_fare=gross_fare, hours_before=hours_before, estimate=estimate),
    )


# ---------------- ADMIN PANEL ----------------
def _admin_stats(cur) -> dict:
    cur.execute(queries.ADMIN_STATS_TRAINS)
    t = cur.fetchone()
    cur.execute(queries.ADMIN_STATS_STATIONS)
    st = cur.fetchone()
    cur.execute(queries.ADMIN_STATS_BOOKINGS)
    b = cur.fetchone()
    gross = logic.to_float(b["gross_revenue"])
    ref = logic.to_float(b["total_refunds"])
    return {
        "total_trains": int(t["total_trains"]),
        "active_trains": int(t["active_trains"]),
        "total_stations": int(st["total_stations"]),
        "total_bookings": int(b["total_bookings"]),
        "confirmed_bookings": int(b["confirmed_bookings"]),
        "gross_revenue": gross,
        "total_refunds": ref,
        "net_revenue": round(gross - ref, 2),
    }


@router.get("/admin", response_class=HTMLResponse)
def page_admin(request: Request):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login?next=/admin", err="Admin login required (admin@railsync.in / admin123).")
        stats = _admin_stats(cur)
        cur.execute(queries.LIST_ALL_TRAINS)
        trains = [services.get_train_details(cur, r) for r in cur.fetchall()]
        return templates.TemplateResponse(request=request, name="admin_dashboard.html", context=_ctx(request, user, "admin", stats=stats, trains=trains, admin_tab="trains"))


@router.get("/admin/trains/new", response_class=HTMLResponse)
def page_admin_new_train(request: Request):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login?next=/admin", err="Admin login required.")
        cur.execute(queries.LIST_STATIONS)
        stations = cur.fetchall()
        return templates.TemplateResponse(request=request, name="admin_train_form.html", context=_ctx(request, user, "admin", train=None, stations=stations))


@router.post("/admin/trains/new")
async def post_admin_new_train(request: Request):
    form = await request.form()
    train_number = str(form.get("train_number", "")).strip()
    name = str(form.get("name", "")).strip()
    train_type = str(form.get("train_type", "Superfast"))
    days = ",".join(form.getlist("running_days")) or "Mon,Tue,Wed,Thu,Fri,Sat,Sun"
    from_code = str(form.get("from_station", "NDLS")).upper()
    to_code = str(form.get("to_station", "JP")).upper()
    dep_time = str(form.get("dep_time", "08:00"))
    arr_time = str(form.get("arr_time", "14:00"))
    dist_km = int(form.get("distance_km", 300))
    arr_day = int(form.get("arr_day", 1))
    selected_classes = form.getlist("classes") or ["3A", "SL"]

    if from_code == to_code:
        return _redirect("/admin/trains/new", err="Origin and destination must differ.")

    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login", err="Admin required.")
        cur.execute(queries.GET_TRAIN_BY_NUMBER, (train_number,))
        if cur.fetchone():
            return _redirect("/admin/trains/new", err=f"Train {train_number} already exists.")
        cur.execute(queries.INSERT_TRAIN, (train_number, name, train_type, days))
        tid = cur.lastrowid
        cur.execute(queries.INSERT_TRAIN_STOP, (tid, from_code, 1, None, dep_time, 1, 0, "1", 0))
        cur.execute(queries.INSERT_TRAIN_STOP, (tid, to_code, 2, arr_time, None, arr_day, dist_km, "1", 0))
        for cc in selected_classes:
            d = logic.CLASS_DEFAULTS.get(cc, logic.CLASS_DEFAULTS["SL"])
            seats = d["seats"]
            cur.execute(queries.INSERT_TRAIN_CLASS, (tid, cc, d["name"], d["prefix"], max(1, seats // 24), min(24, seats), seats, d["rac"], 15, d["min"], d["rate"], d["res"], d["sf"], d["gst"]))
    return _redirect(f"/admin/trains/{tid}/schedule", ok=f"Train {train_number} created! Add intermediate stops below.")


@router.get("/admin/trains/{train_id}/edit", response_class=HTMLResponse)
def page_admin_edit_train(request: Request, train_id: int):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login?next=/admin", err="Admin required.")
        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        row = cur.fetchone()
        if not row:
            return _redirect("/admin", err="Train not found.")
        return templates.TemplateResponse(request=request, name="admin_train_form.html", context=_ctx(request, user, "admin", train=services.get_train_details(cur, row), stations=[]))


@router.post("/admin/trains/{train_id}/edit")
async def post_admin_edit_train(request: Request, train_id: int):
    form = await request.form()
    name = str(form.get("name", "")).strip()
    train_type = str(form.get("train_type", "Superfast"))
    days = ",".join(form.getlist("running_days")) or "Mon,Tue,Wed,Thu,Fri,Sat,Sun"
    is_active = 1 if form.get("is_active") == "1" else 0
    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login", err="Admin required.")
        cur.execute(queries.UPDATE_TRAIN, (name, train_type, days, is_active, train_id))
        for key, val in form.items():
            if key.startswith("seats_"):
                cc = key.replace("seats_", "")
                total = max(1, int(val))
                per_coach = min(total, 24)
                coaches = max(1, (total + per_coach - 1) // per_coach)
                cur.execute(queries.UPDATE_TRAIN_CLASS_CAPACITY, (total, coaches, per_coach, train_id, cc))
    return _redirect("/admin", ok="Train details updated.")


@router.post("/admin/trains/{train_id}/delete")
def post_admin_delete_train(request: Request, train_id: int):
    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login", err="Admin required.")
        cur.execute(queries.COUNT_TRAIN_ACTIVE_BOOKINGS, (train_id,))
        if int(cur.fetchone()["c"]) > 0:
            cur.execute(queries.DEACTIVATE_TRAIN, (train_id,))
            return _redirect("/admin", ok="Train has active bookings, so it was deactivated.")
        cur.execute(queries.DELETE_TRAIN, (train_id,))
    return _redirect("/admin", ok="Train deleted.")


@router.get("/admin/trains/{train_id}/schedule", response_class=HTMLResponse)
def page_admin_schedule(request: Request, train_id: int):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login?next=/admin", err="Admin required.")
        cur.execute(queries.GET_TRAIN_BY_ID, (train_id,))
        row = cur.fetchone()
        if not row:
            return _redirect("/admin", err="Train not found.")
        cur.execute(queries.LIST_STATIONS)
        stations = cur.fetchall()
        return templates.TemplateResponse(request=request, name="admin_schedule.html", context=_ctx(request, user, "admin", train=services.get_train_details(cur, row), stations=stations))


@router.post("/admin/trains/{train_id}/schedule/add")
def post_admin_add_stop(
    request: Request,
    train_id: int,
    station_code: str = Form(...),
    arrival_time: str = Form(default="12:00"),
    departure_time: str = Form(default="12:05"),
    day_number: int = Form(default=1),
    distance_km: int = Form(...),
    platform: str = Form(default="1"),
):
    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login", err="Admin required.")
        cur.execute(queries.GET_TRAIN_STOPS, (train_id,))
        stops = cur.fetchall()
        code = station_code.upper()
        if any(s["station_code"].upper() == code for s in stops):
            return _redirect(f"/admin/trains/{train_id}/schedule", err=f"Station {code} is already in this schedule.")
        new_stop = {
            "station_code": code,
            "arrival_time": arrival_time,
            "departure_time": departure_time,
            "day_number": day_number,
            "distance_km": distance_km,
            "platform": platform,
            "halt_minutes": 5,
        }
        merged = sorted([*stops, new_stop], key=lambda s: int(s["distance_km"]))
        cur.execute(queries.DELETE_TRAIN_SCHEDULES, (train_id,))
        for idx, s in enumerate(merged, start=1):
            cur.execute(
                queries.INSERT_TRAIN_STOP,
                (
                    train_id, s["station_code"], idx,
                    None if idx == 1 else (s["arrival_time"] or "00:00"),
                    None if idx == len(merged) else (s["departure_time"] or "00:00"),
                    int(s["day_number"]), int(s["distance_km"]), str(s["platform"] or "1"), int(s.get("halt_minutes") or 0),
                ),
            )
    return _redirect(f"/admin/trains/{train_id}/schedule", ok=f"Added stop {code} and reordered by distance.")


@router.post("/admin/trains/{train_id}/schedule/remove/{station_code}")
def post_admin_remove_stop(request: Request, train_id: int, station_code: str):
    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login", err="Admin required.")
        cur.execute(queries.GET_TRAIN_STOPS, (train_id,))
        stops = [s for s in cur.fetchall() if s["station_code"].upper() != station_code.upper()]
        if len(stops) < 2:
            return _redirect(f"/admin/trains/{train_id}/schedule", err="A train schedule must keep at least 2 stations.")
        cur.execute(queries.DELETE_TRAIN_SCHEDULES, (train_id,))
        for idx, s in enumerate(stops, start=1):
            cur.execute(
                queries.INSERT_TRAIN_STOP,
                (
                    train_id, s["station_code"], idx,
                    None if idx == 1 else (s["arrival_time"] or "00:00"),
                    None if idx == len(stops) else (s["departure_time"] or "00:00"),
                    int(s["day_number"]), int(s["distance_km"]), str(s["platform"] or "1"), int(s.get("halt_minutes") or 0),
                ),
            )
    return _redirect(f"/admin/trains/{train_id}/schedule", ok=f"Removed stop {station_code.upper()}.")


@router.get("/admin/stations", response_class=HTMLResponse)
def page_admin_stations(request: Request):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login?next=/admin/stations", err="Admin required.")
        stats = _admin_stats(cur)
        cur.execute(queries.LIST_STATIONS)
        stations = cur.fetchall()
        return templates.TemplateResponse(request=request, name="admin_stations.html", context=_ctx(request, user, "admin", stats=stats, stations=stations, admin_tab="stations"))


@router.post("/admin/stations")
def post_admin_station(request: Request, code: str = Form(...), name: str = Form(...), city: str = Form(...), state: str = Form(...)):
    c = code.strip().upper()
    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login", err="Admin required.")
        cur.execute(queries.GET_STATION_BY_CODE, (c,))
        if cur.fetchone():
            return _redirect("/admin/stations", err=f"Station {c} already exists.")
        cur.execute(queries.INSERT_STATION, (c, name.strip(), city.strip(), state.strip()))
    return _redirect("/admin/stations", ok=f"Added station {c}.")


@router.post("/admin/stations/{code}/delete")
def post_admin_del_station(request: Request, code: str):
    with db.get_cursor(commit=True) as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login", err="Admin required.")
        cur.execute(queries.COUNT_STATION_USAGE, (code,))
        if int(cur.fetchone()["usage_count"]) > 0:
            return _redirect("/admin/stations", err=f"Cannot delete {code.upper()}: used in active train schedules.")
        cur.execute(queries.DELETE_STATION, (code,))
    return _redirect("/admin/stations", ok=f"Deleted station {code.upper()}.")


@router.get("/admin/bookings", response_class=HTMLResponse)
def page_admin_bookings(request: Request, q: str = "", status: str = ""):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login?next=/admin/bookings", err="Admin required.")
        stats = _admin_stats(cur)
        clean_q = q.strip()
        like = f"%{clean_q.lower()}%"
        cur.execute(queries.LIST_ALL_BOOKINGS_ADMIN, (clean_q, f"%{clean_q}%", f"%{clean_q}%", like, status.upper(), status.upper()))
        bookings = [services.get_full_booking(cur, r) for r in cur.fetchall()]
        return templates.TemplateResponse(request=request, name="admin_bookings.html", context=_ctx(request, user, "admin", stats=stats, bookings=bookings, q=q, status=status, admin_tab="bookings"))


@router.get("/admin/refunds", response_class=HTMLResponse)
def page_admin_refunds(request: Request):
    with db.get_cursor() as cur:
        user = auth.get_current_user(cur, request)
        if not user or user["role"] != "admin":
            return _redirect("/login?next=/admin/refunds", err="Admin required.")
        stats = _admin_stats(cur)
        cur.execute(queries.LIST_ALL_REFUNDS_ADMIN)
        refunds = cur.fetchall()
        return templates.TemplateResponse(request=request, name="admin_refunds.html", context=_ctx(request, user, "admin", stats=stats, refunds=refunds, admin_tab="refunds"))
