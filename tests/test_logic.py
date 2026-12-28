"""Unit and FastAPI contract tests for RailSync (no live MySQL required for logic/docs tests)."""

from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app import auth, logic
from app.main import app


def test_password_hashing_and_verification():
    hashed = auth.hash_password("secret123")
    assert ":" in hashed
    assert auth.verify_password("secret123", hashed) is True
    assert auth.verify_password("wrong", hashed) is False


def test_fare_calculation():
    cls = {
        "class_code": "3A",
        "base_fare_min": 680,
        "rate_per_km": 1.48,
        "reservation_charge": 40,
        "superfast_charge": 45,
        "gst_percent": 5,
    }
    fare = logic.calculate_fare(cls, 1384)
    assert fare["base_fare"] == 2048.0
    assert fare["reservation_charge"] == 40.0
    assert fare["superfast_charge"] == 45.0
    assert fare["total_per_passenger"] == 2240.0


def test_running_days():
    assert logic.does_train_run_on_date("Mon,Wed,Fri", "2026-12-28") is True   # Monday
    assert logic.does_train_run_on_date("Mon,Wed,Fri", "2026-12-29") is False  # Tuesday


def test_seat_pool_and_berth_preference():
    cls = {"class_code": "3A", "coach_prefix": "B", "total_seats": 16, "seats_per_coach": 8}
    pool = logic.build_seat_pool(cls)
    assert len(pool) == 16
    assert pool[0]["coach"] == "B1"
    assert pool[8]["coach"] == "B2"

    occ = set()
    s1 = logic.assign_berth_from_pool(pool, occ, "Side Lower")
    assert s1["berth_type"] == "SL"
    assert f"{s1['coach']}-{s1['seat_number']}" in occ


def test_refund_policy_tiers():
    now = datetime(2026, 12, 29, 10, 0, 0)

    # Confirmed > 48 hrs -> flat ₹180 for 3A
    r1 = logic.calculate_refund(2000, "3A", "CONFIRMED", now + timedelta(hours=72), now)
    assert r1["deduction_amount"] == 180.0
    assert r1["refund_amount"] == 1820.0

    # Confirmed 12-48 hrs -> 25% deduction
    r2 = logic.calculate_refund(2000, "3A", "CONFIRMED", now + timedelta(hours=24), now)
    assert r2["deduction_amount"] == 500.0
    assert r2["refund_amount"] == 1500.0

    # Confirmed 4-12 hrs -> 50% deduction
    r3 = logic.calculate_refund(2000, "3A", "CONFIRMED", now + timedelta(hours=8), now)
    assert r3["deduction_amount"] == 1000.0
    assert r3["refund_amount"] == 1000.0

    # Confirmed < 4 hrs -> non-refundable
    r4 = logic.calculate_refund(2000, "3A", "CONFIRMED", now + timedelta(hours=2), now)
    assert r4["refund_amount"] == 0.0

    # Waitlist >= 30 min -> flat ₹60 clerkage fee
    r5 = logic.calculate_refund(1000, "3A", "WAITLIST", now + timedelta(hours=2), now)
    assert r5["deduction_amount"] == 60.0
    assert r5["refund_amount"] == 940.0

    # Waitlist < 30 min -> non-refundable
    r6 = logic.calculate_refund(1000, "3A", "WAITLIST", now + timedelta(minutes=10), now)
    assert r6["refund_amount"] == 0.0

    # Departed -> non-refundable
    r7 = logic.calculate_refund(1000, "3A", "CONFIRMED", now - timedelta(minutes=5), now)
    assert r7["refund_amount"] == 0.0


def test_derive_booking_status():
    assert logic.derive_booking_status(["CONFIRMED", "CONFIRMED"]) == "CONFIRMED"
    assert logic.derive_booking_status(["CONFIRMED", "CANCELLED"]) == "PARTIAL"
    assert logic.derive_booking_status(["CANCELLED", "CANCELLED"]) == "CANCELLED"
    assert logic.derive_booking_status(["RAC", "WAITLIST"]) == "RAC"
    assert logic.derive_booking_status(["WAITLIST"]) == "WAITLIST"


def test_chart_status_and_exact_seat_pick():
    now = datetime(2026, 12, 29, 10, 0, 0)
    assert logic.get_chart_status(now + timedelta(hours=10), now)["code"] == "PENDING"
    assert logic.get_chart_status(now + timedelta(hours=2), now)["code"] == "PREPARED"
    assert logic.get_chart_status(now - timedelta(hours=1), now)["code"] == "DEPARTED"

    pool = logic.build_seat_pool({"class_code": "3A", "coach_prefix": "B", "total_seats": 16, "seats_per_coach": 8})
    occ = set()
    picked = logic.assign_berth_from_pool(pool, occ, "Lower", exact_coach="B2", exact_seat="4")
    assert picked["coach"] == "B2" and picked["seat_number"] == "4"


def test_fastapi_endpoints_without_db():
    client = TestClient(app)

    # OpenAPI / Swagger docs available
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    assert "/api/trains/search" in paths
    assert "/api/bookings" in paths
    assert "/api/bookings/{pnr}/cancel" in paths
    assert "/api/pnr/{pnr}" in paths
    assert "/api/refunds/estimate" in paths
    assert "/api/admin/trains" in paths

    # Refund calculator HTML page works
    page = client.get("/refund-calculator?class_code=3A&gross_fare=2000&hours_before=36")
    assert page.status_code == 200
    assert "₹1,500" in page.text

    # Refund estimate API works
    est = client.post(
        "/api/refunds/estimate",
        json={"gross_fare": 1200, "class_code": "2A", "ticket_status": "CONFIRMED", "hours_before_departure": 60},
    )
    assert est.status_code == 200
    assert est.json()["estimate"]["deduction_amount"] == 200.0
    assert est.json()["estimate"]["refund_amount"] == 1000.0

    # Static CSS served
    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]
