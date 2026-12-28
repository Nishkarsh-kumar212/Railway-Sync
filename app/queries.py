"""Explicit parameterized MySQL SQL queries used across RailSync."""

# ---------------- USERS & SESSIONS ----------------
GET_USER_BY_EMAIL = """
    SELECT id, full_name, email, phone, password_hash, role, created_at
    FROM users
    WHERE LOWER(email) = LOWER(%s)
"""

GET_USER_BY_ID = """
    SELECT id, full_name, email, phone, role, created_at
    FROM users
    WHERE id = %s
"""

INSERT_USER = """
    INSERT INTO users (full_name, email, phone, password_hash, role)
    VALUES (%s, %s, %s, %s, %s)
"""

INSERT_SESSION = """
    INSERT INTO sessions (token_hash, user_id, expires_at)
    VALUES (%s, %s, %s)
"""

GET_SESSION_USER = """
    SELECT u.id, u.full_name, u.email, u.phone, u.role, u.created_at, s.expires_at
    FROM sessions s
    INNER JOIN users u ON u.id = s.user_id
    WHERE s.token_hash = %s
"""

DELETE_SESSION = """
    DELETE FROM sessions WHERE token_hash = %s
"""

# ---------------- STATIONS ----------------
LIST_STATIONS = """
    SELECT code, name, city, state
    FROM stations
    ORDER BY name ASC
"""

SEARCH_STATIONS = """
    SELECT code, name, city, state
    FROM stations
    WHERE LOWER(code) LIKE %s
       OR LOWER(name) LIKE %s
       OR LOWER(city) LIKE %s
       OR LOWER(state) LIKE %s
    ORDER BY name ASC
"""

GET_STATION_BY_CODE = """
    SELECT code, name, city, state
    FROM stations
    WHERE UPPER(code) = UPPER(%s)
"""

INSERT_STATION = """
    INSERT INTO stations (code, name, city, state)
    VALUES (%s, %s, %s, %s)
"""

COUNT_STATION_USAGE = """
    SELECT COUNT(*) AS usage_count
    FROM train_schedules
    WHERE UPPER(station_code) = UPPER(%s)
"""

DELETE_STATION = """
    DELETE FROM stations WHERE UPPER(code) = UPPER(%s)
"""

# ---------------- TRAINS & SCHEDULES ----------------
SEARCH_TRAINS_BETWEEN_STATIONS = """
    SELECT
        t.id,
        t.train_number,
        t.name,
        t.train_type,
        t.running_days,
        fs.stop_order AS from_order,
        fs.departure_time AS dep_time,
        fs.day_number AS from_day,
        fs.distance_km AS from_dist,
        fs.platform AS from_platform,
        ts.stop_order AS to_order,
        ts.arrival_time AS arr_time,
        ts.day_number AS to_day,
        ts.distance_km AS to_dist,
        ts.platform AS to_platform
    FROM trains t
    INNER JOIN train_schedules fs
        ON fs.train_id = t.id AND UPPER(fs.station_code) = UPPER(%s)
    INNER JOIN train_schedules ts
        ON ts.train_id = t.id AND UPPER(ts.station_code) = UPPER(%s)
    WHERE t.is_active = 1
      AND fs.stop_order < ts.stop_order
    ORDER BY fs.departure_time ASC
"""

LIST_ALL_TRAINS = """
    SELECT id, train_number, name, train_type, running_days, is_active, created_at
    FROM trains
    ORDER BY train_number ASC
"""

GET_TRAIN_BY_ID = """
    SELECT id, train_number, name, train_type, running_days, is_active, created_at
    FROM trains
    WHERE id = %s
"""

GET_TRAIN_BY_NUMBER = """
    SELECT id, train_number FROM trains WHERE train_number = %s
"""

INSERT_TRAIN = """
    INSERT INTO trains (train_number, name, train_type, running_days, is_active)
    VALUES (%s, %s, %s, %s, 1)
"""

UPDATE_TRAIN = """
    UPDATE trains
    SET name = %s, train_type = %s, running_days = %s, is_active = %s
    WHERE id = %s
"""

DEACTIVATE_TRAIN = """
    UPDATE trains SET is_active = 0 WHERE id = %s
"""

DELETE_TRAIN = """
    DELETE FROM trains WHERE id = %s
"""

GET_TRAIN_STOPS = """
    SELECT
        ts.id, ts.train_id, ts.station_code,
        s.name AS station_name, s.city, s.state,
        ts.stop_order, ts.arrival_time, ts.departure_time,
        ts.day_number, ts.distance_km, ts.platform, ts.halt_minutes
    FROM train_schedules ts
    INNER JOIN stations s ON s.code = ts.station_code
    WHERE ts.train_id = %s
    ORDER BY ts.stop_order ASC
"""

GET_SEGMENT_STOP = """
    SELECT ts.*, s.name AS station_name, s.city, s.state
    FROM train_schedules ts
    INNER JOIN stations s ON s.code = ts.station_code
    WHERE ts.train_id = %s AND UPPER(ts.station_code) = UPPER(%s)
"""

DELETE_TRAIN_SCHEDULES = """
    DELETE FROM train_schedules WHERE train_id = %s
"""

INSERT_TRAIN_STOP = """
    INSERT INTO train_schedules (
        train_id, station_code, stop_order, arrival_time, departure_time,
        day_number, distance_km, platform, halt_minutes
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

GET_TRAIN_CLASSES = """
    SELECT
        id, train_id, class_code, class_name, coach_prefix,
        coaches_count, seats_per_coach, total_seats, rac_limit, wl_limit,
        base_fare_min, rate_per_km, reservation_charge, superfast_charge, gst_percent
    FROM train_classes
    WHERE train_id = %s
    ORDER BY base_fare_min ASC
"""

GET_TRAIN_CLASS_BY_CODE = """
    SELECT * FROM train_classes
    WHERE train_id = %s AND UPPER(class_code) = UPPER(%s)
"""

INSERT_TRAIN_CLASS = """
    INSERT INTO train_classes (
        train_id, class_code, class_name, coach_prefix,
        coaches_count, seats_per_coach, total_seats, rac_limit, wl_limit,
        base_fare_min, rate_per_km, reservation_charge, superfast_charge, gst_percent
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

UPDATE_TRAIN_CLASS_CAPACITY = """
    UPDATE train_classes
    SET total_seats = %s, coaches_count = %s, seats_per_coach = %s
    WHERE train_id = %s AND UPPER(class_code) = UPPER(%s)
"""

# ---------------- SEGMENT-AWARE AVAILABILITY ----------------
GET_SEGMENT_OCCUPANCY = """
    SELECT bp.status, bp.coach, bp.seat_number, bp.queue_number
    FROM booking_passengers bp
    INNER JOIN bookings b ON b.id = bp.booking_id
    WHERE b.train_id = %s
      AND b.journey_date = %s
      AND UPPER(b.class_code) = UPPER(%s)
      AND bp.status IN ('CONFIRMED', 'RAC', 'WAITLIST')
      AND b.from_stop_order < %s
      AND b.to_stop_order > %s
"""

GET_SEGMENT_OCCUPANCY_FOR_UPDATE = GET_SEGMENT_OCCUPANCY + " FOR UPDATE"

# ---------------- BOOKINGS, PASSENGERS & REFUNDS ----------------
CHECK_PNR_EXISTS = """
    SELECT 1 FROM bookings WHERE pnr = %s
"""

INSERT_BOOKING = """
    INSERT INTO bookings (
        pnr, user_id, train_id, from_station_code, to_station_code,
        from_stop_order, to_stop_order, journey_date,
        departure_datetime, arrival_datetime, distance_km, class_code,
        contact_email, contact_phone,
        base_fare_total, charges_total, gst_total, total_fare, refunded_amount,
        status, payment_ref
    ) VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s,
        %s, %s, %s, %s,
        %s, %s,
        %s, %s, %s, %s, 0.00,
        %s, %s
    )
"""

INSERT_BOOKING_PASSENGER = """
    INSERT INTO booking_passengers (
        booking_id, passenger_name, age, gender, berth_preference,
        seat_number, coach, berth_type, status, queue_number, fare, refund_amount
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0.00)
"""

GET_BOOKING_BY_PNR = """
    SELECT * FROM bookings WHERE pnr = %s
"""

GET_BOOKING_BY_PNR_FOR_UPDATE = """
    SELECT * FROM bookings WHERE pnr = %s FOR UPDATE
"""

GET_BOOKING_BY_ID = """
    SELECT * FROM bookings WHERE id = %s
"""

LIST_USER_BOOKINGS = """
    SELECT * FROM bookings
    WHERE user_id = %s
    ORDER BY booked_at DESC, id DESC
"""

GET_BOOKING_PASSENGERS = """
    SELECT * FROM booking_passengers
    WHERE booking_id = %s
    ORDER BY id ASC
"""

GET_BOOKING_PASSENGER_STATUSES = """
    SELECT status FROM booking_passengers WHERE booking_id = %s
"""

CANCEL_PASSENGER = """
    UPDATE booking_passengers
    SET status = 'CANCELLED',
        coach = NULL,
        seat_number = NULL,
        berth_type = NULL,
        queue_number = NULL,
        refund_amount = %s,
        cancelled_at = %s
    WHERE id = %s
"""

UPDATE_BOOKING_AFTER_CANCEL = """
    UPDATE bookings
    SET status = %s, refunded_amount = %s
    WHERE id = %s
"""

UPDATE_BOOKING_STATUS = """
    UPDATE bookings SET status = %s WHERE id = %s
"""

GET_QUEUED_CANDIDATES = """
    SELECT
        bp.id, bp.booking_id, bp.berth_preference, bp.queue_number,
        b.from_stop_order, b.to_stop_order
    FROM booking_passengers bp
    INNER JOIN bookings b ON b.id = bp.booking_id
    WHERE b.train_id = %s
      AND b.journey_date = %s
      AND UPPER(b.class_code) = UPPER(%s)
      AND bp.status = %s
    ORDER BY bp.queue_number ASC, bp.id ASC
    FOR UPDATE
"""

PROMOTE_PASSENGER_TO_CONFIRMED = """
    UPDATE booking_passengers
    SET status = 'CONFIRMED', coach = %s, seat_number = %s, berth_type = %s, queue_number = NULL
    WHERE id = %s
"""

PROMOTE_PASSENGER_TO_RAC = """
    UPDATE booking_passengers
    SET status = 'RAC', coach = 'RAC', seat_number = %s, berth_type = 'SL', queue_number = %s
    WHERE id = %s
"""

INSERT_REFUND = """
    INSERT INTO refunds (
        refund_ref, booking_id, passenger_id, pnr,
        gross_fare, deduction_amount, refund_amount,
        hours_before_departure, policy_applied, reason, status
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'PROCESSED')
"""

GET_BOOKING_REFUNDS = """
    SELECT * FROM refunds
    WHERE booking_id = %s
    ORDER BY id DESC
"""

# ---------------- ADMIN ANALYTICS & LEDGERS ----------------
COUNT_TRAIN_ACTIVE_BOOKINGS = """
    SELECT COUNT(*) AS c FROM bookings
    WHERE train_id = %s AND status != 'CANCELLED'
"""

COUNT_TRAIN_ALL_BOOKINGS = """
    SELECT COUNT(*) AS c FROM bookings WHERE train_id = %s
"""

ADMIN_STATS_TRAINS = """
    SELECT
        COUNT(*) AS total_trains,
        COALESCE(SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END), 0) AS active_trains
    FROM trains
"""

ADMIN_STATS_STATIONS = """
    SELECT COUNT(*) AS total_stations FROM stations
"""

ADMIN_STATS_USERS = """
    SELECT COUNT(*) AS total_users FROM users WHERE role = 'user'
"""

ADMIN_STATS_BOOKINGS = """
    SELECT
        COUNT(*) AS total_bookings,
        COALESCE(SUM(CASE WHEN status = 'CONFIRMED' THEN 1 ELSE 0 END), 0) AS confirmed_bookings,
        COALESCE(SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END), 0) AS cancelled_bookings,
        COALESCE(SUM(CASE WHEN status IN ('RAC', 'WAITLIST') THEN 1 ELSE 0 END), 0) AS queued_bookings,
        COALESCE(SUM(total_fare), 0) AS gross_revenue,
        COALESCE(SUM(refunded_amount), 0) AS total_refunds
    FROM bookings
"""

LIST_ALL_BOOKINGS_ADMIN = """
    SELECT b.*
    FROM bookings b
    INNER JOIN trains t ON t.id = b.train_id
    WHERE (%s = '' OR b.pnr LIKE %s OR t.train_number LIKE %s OR LOWER(b.contact_email) LIKE %s)
      AND (%s = '' OR b.status = %s)
    ORDER BY b.booked_at DESC, b.id DESC
    LIMIT 100
"""

LIST_ALL_REFUNDS_ADMIN = """
    SELECT
        r.*,
        bp.passenger_name,
        b.class_code,
        b.journey_date,
        t.train_number,
        t.name AS train_name
    FROM refunds r
    LEFT JOIN booking_passengers bp ON bp.id = r.passenger_id
    INNER JOIN bookings b ON b.id = r.booking_id
    INNER JOIN trains t ON t.id = b.train_id
    ORDER BY r.created_at DESC, r.id DESC
    LIMIT 100
"""
