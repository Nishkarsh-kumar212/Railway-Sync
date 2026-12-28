"""MySQL database connection helper, schema initialization, and dynamic data seeding."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, Generator

import pymysql
from pymysql.cursors import DictCursor

from app import config, auth, queries


def _connect(include_db: bool = True) -> pymysql.Connection:
    kwargs: dict[str, Any] = {
        "host": config.MYSQL_HOST,
        "port": config.MYSQL_PORT,
        "user": config.MYSQL_USER,
        "password": config.MYSQL_PASSWORD,
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 10,
    }
    if config.MYSQL_SSL:
        kwargs["ssl"] = {"ssl": {}}
    if include_db:
        kwargs["database"] = config.MYSQL_DATABASE
    return pymysql.connect(**kwargs)


@contextmanager
def get_cursor(commit: bool = False) -> Generator[DictCursor, None, None]:
    conn = _connect(include_db=True)
    try:
        with conn.cursor() as cur:
            yield cur
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _execute_sql_file(cur, path) -> None:
    content = path.read_text(encoding="utf-8")
    statements = []
    buf = []
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buf.append(line)
        if stripped.endswith(";"):
            statements.append("\n".join(buf).rstrip().rstrip(";"))
            buf = []
    for stmt in statements:
        if stmt.strip():
            cur.execute(stmt)


def init_mysql_database() -> None:
    """Create MySQL database/tables from sql/schema.sql and seed stations, trains, schedules, users & sample bookings."""
    conn = _connect(include_db=False)
    try:
        with conn.cursor() as cur:
            _execute_sql_file(cur, config.SCHEMA_SQL_PATH)
            _execute_sql_file(cur, config.SEED_SQL_PATH)
            _seed_python_data(cur)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _seed_python_data(cur) -> None:
    # Seed Users if empty
    cur.execute("SELECT COUNT(*) AS c FROM users")
    if cur.fetchone()["c"] == 0:
        cur.execute(
            queries.INSERT_USER,
            ("System Admin", "admin@railsync.in", "9800000001", auth.hash_password("admin123"), "admin"),
        )
        cur.execute(
            queries.INSERT_USER,
            ("Aarav Sharma", "demo@railsync.in", "9876543210", auth.hash_password("demo123"), "user"),
        )
        demo_user_id = cur.lastrowid
        cur.execute(
            queries.INSERT_USER,
            ("Priya Nair", "priya@railsync.in", "9812345678", auth.hash_password("priya123"), "user"),
        )
        priya_user_id = cur.lastrowid
    else:
        cur.execute(queries.GET_USER_BY_EMAIL, ("demo@railsync.in",))
        u1 = cur.fetchone()
        demo_user_id = u1["id"] if u1 else None
        cur.execute(queries.GET_USER_BY_EMAIL, ("priya@railsync.in",))
        u2 = cur.fetchone()
        priya_user_id = u2["id"] if u2 else None

    # Lookup train IDs
    cur.execute("SELECT id, train_number FROM trains")
    train_ids = {r["train_number"]: r["id"] for r in cur.fetchall()}

    # Seed Schedules & Classes idempotently per train (safe to run on existing DBs!)
    schedule_defs = {
        "12952": [
            ("NDLS", None, "16:55", 1, 0, "3", 0),
            ("KOTA", "21:30", "21:40", 1, 465, "1", 10),
            ("BRC", "03:40", "03:50", 2, 992, "2", 10),
            ("ST", "05:13", "05:18", 2, 1121, "1", 5),
            ("MMCT", "08:35", None, 2, 1384, "1", 0),
        ],
        "12951": [
            ("MMCT", None, "17:00", 1, 0, "1", 0),
            ("ST", "19:43", "19:48", 1, 263, "2", 5),
            ("BRC", "21:06", "21:16", 1, 392, "1", 10),
            ("KOTA", "03:15", "03:25", 2, 919, "2", 10),
            ("NDLS", "08:32", None, 2, 1384, "3", 0),
        ],
        "12904": [
            ("NDLS", None, "04:00", 1, 0, "6", 0),
            ("AGC", "06:35", "06:40", 1, 188, "2", 5),
            ("KOTA", "10:15", "10:25", 1, 465, "3", 10),
            ("BRC", "17:50", "18:00", 1, 992, "1", 10),
            ("ST", "19:45", "19:50", 1, 1121, "2", 5),
            ("MMCT", "23:35", None, 1, 1384, "4", 0),
        ],
        "12302": [
            ("NDLS", None, "16:50", 1, 0, "9", 0),
            ("CNB", "21:32", "21:37", 1, 440, "1", 5),
            ("PRYJ", "23:43", "23:45", 1, 634, "2", 2),
            ("DDU", "01:25", "01:35", 2, 786, "4", 10),
            ("GAYA", "03:45", "03:50", 2, 990, "1", 5),
            ("DHN", "06:28", "06:33", 2, 1192, "2", 5),
            ("HWH", "09:55", None, 2, 1451, "9", 0),
        ],
        "12301": [
            ("HWH", None, "16:50", 1, 0, "9", 0),
            ("DHN", "19:55", "20:00", 1, 259, "2", 5),
            ("KQR", "21:20", "21:22", 1, 385, "1", 2),
            ("GAYA", "22:30", "22:35", 1, 461, "1", 5),
            ("DDU", "01:00", "01:10", 2, 665, "3", 10),
            ("PRYJ", "02:55", "02:57", 2, 817, "2", 2),
            ("CNB", "04:50", "04:55", 2, 1011, "1", 5),
            ("NDLS", "10:05", None, 2, 1451, "9", 0),
        ],
        "22436": [
            ("NDLS", None, "06:00", 1, 0, "16", 0),
            ("CNB", "10:08", "10:10", 1, 440, "1", 2),
            ("PRYJ", "12:08", "12:10", 1, 634, "6", 2),
            ("BSB", "14:00", None, 1, 759, "1", 0),
        ],
        "12002": [
            ("NDLS", None, "06:00", 1, 0, "1", 0),
            ("AGC", "07:50", "07:55", 1, 188, "1", 5),
            ("GWL", "09:18", "09:23", 1, 306, "1", 5),
            ("VGLJ", "10:45", "10:53", 1, 403, "2", 8),
            ("BPL", "14:40", None, 1, 701, "1", 0),
        ],
        "12622": [
            ("NDLS", None, "21:05", 1, 0, "2", 0),
            ("AGC", "23:25", "23:30", 1, 188, "2", 5),
            ("VGLJ", "02:35", "02:45", 2, 403, "3", 10),
            ("BPL", "06:40", "06:50", 2, 701, "2", 10),
            ("NGP", "12:55", "13:05", 2, 1091, "1", 10),
            ("MAS", "06:35", None, 3, 2182, "3", 0),
        ],
        "12958": [
            ("NDLS", None, "19:55", 1, 0, "12", 0),
            ("JP", "00:25", "00:35", 2, 308, "1", 10),
            ("ADI", "09:30", None, 2, 934, "2", 0),
        ],
        "12724": [
            ("NDLS", None, "16:00", 1, 0, "4", 0),
            ("AGC", "18:20", "18:25", 1, 188, "3", 5),
            ("VGLJ", "21:15", "21:25", 1, 403, "2", 10),
            ("BPL", "01:20", "01:30", 2, 701, "1", 10),
            ("NGP", "07:20", "07:30", 2, 1091, "2", 10),
            ("SC", "17:00", None, 2, 1669, "10", 0),
        ],
        "12008": [
            ("MAS", None, "06:00", 1, 0, "2", 0),
            ("SBC", "10:45", None, 1, 362, "1", 0),
        ],
        "12124": [
            ("PUNE", None, "07:15", 1, 0, "1", 0),
            ("MMCT", "10:25", None, 1, 192, "4", 0),
        ],
        "12430": [
            ("NDLS", None, "23:25", 1, 0, "5", 0),
            ("LKO", "07:25", None, 2, 494, "2", 0),
        ],
        "12310": [
            ("NDLS", None, "17:10", 1, 0, "10", 0),
            ("CNB", "21:55", "22:00", 1, 440, "2", 5),
            ("PRYJ", "00:10", "00:12", 2, 634, "1", 2),
            ("DDU", "02:05", "02:15", 2, 786, "3", 10),
            ("PNBE", "04:40", None, 2, 998, "4", 0),
        ],
        "12309": [
            ("RJPB", None, "19:10", 1, 0, "1", 0),
            ("PNBE", "19:25", "19:35", 1, 3, "4", 10),
            ("DDU", "22:10", "22:20", 1, 215, "5", 10),
            ("PRYJ", "00:10", "00:12", 2, 367, "1", 2),
            ("CNB", "02:15", "02:20", 2, 561, "2", 5),
            ("NDLS", "07:40", None, 2, 1001, "10", 0),
        ],
        "12393": [
            ("RJPB", None, "19:20", 1, 0, "2", 0),
            ("PNBE", "19:35", "19:45", 1, 3, "1", 10),
            ("DNR", "19:58", "20:00", 1, 13, "1", 2),
            ("ARA", "20:28", "20:30", 1, 52, "2", 2),
            ("BXR", "21:15", "21:17", 1, 121, "1", 2),
            ("DDU", "22:35", "22:45", 1, 215, "6", 10),
            ("PRYJ", "00:35", "00:38", 2, 367, "4", 3),
            ("CNB", "02:45", "02:50", 2, 561, "3", 5),
            ("NDLS", "07:55", None, 2, 1001, "12", 0),
        ],
        "12394": [
            ("NDLS", None, "17:30", 1, 0, "12", 0),
            ("CNB", "22:15", "22:20", 1, 440, "3", 5),
            ("PRYJ", "00:25", "00:28", 2, 634, "4", 3),
            ("DDU", "02:25", "02:35", 2, 786, "6", 10),
            ("BXR", "03:45", "03:47", 2, 880, "1", 2),
            ("ARA", "04:30", "04:32", 2, 949, "2", 2),
            ("DNR", "05:10", "05:12", 2, 988, "1", 2),
            ("PNBE", "05:45", "05:55", 2, 998, "1", 10),
            ("RJPB", "06:15", None, 2, 1001, "2", 0),
        ],
        "12397": [
            ("GAYA", None, "14:00", 1, 0, "2", 0),
            ("KQR", "15:10", "15:12", 1, 76, "1", 2),
            ("DDU", "17:10", "17:20", 1, 204, "5", 10),
            ("PRYJ", "19:20", "19:25", 1, 356, "3", 5),
            ("CNB", "21:45", "21:50", 1, 550, "2", 5),
            ("NDLS", "04:10", None, 2, 990, "8", 0),
        ],
        "12398": [
            ("NDLS", None, "12:50", 1, 0, "8", 0),
            ("CNB", "18:00", "18:05", 1, 440, "2", 5),
            ("PRYJ", "20:20", "20:25", 1, 634, "3", 5),
            ("DDU", "22:30", "22:40", 1, 786, "5", 10),
            ("KQR", "00:45", "00:47", 2, 914, "1", 2),
            ("GAYA", "02:55", None, 2, 990, "2", 0),
        ],
        "12428": [
            ("REWA", None, "16:20", 1, 0, "1", 0),
            ("STA", "17:10", "17:15", 1, 50, "1", 5),
            ("PRYJ", "20:30", "20:35", 1, 228, "2", 5),
            ("CNB", "23:10", "23:15", 1, 422, "4", 5),
            ("NDLS", "06:40", None, 2, 862, "5", 0),
        ],
        "12427": [
            ("NDLS", None, "22:05", 1, 0, "5", 0),
            ("CNB", "03:45", "03:50", 2, 440, "4", 5),
            ("PRYJ", "06:30", "06:35", 2, 634, "2", 5),
            ("STA", "09:40", "09:45", 2, 812, "1", 5),
            ("REWA", "11:00", None, 2, 862, "1", 0),
        ],
        "12186": [
            ("REWA", None, "20:05", 1, 0, "2", 0),
            ("STA", "20:55", "21:00", 1, 50, "1", 5),
            ("KTE", "22:25", "22:30", 1, 148, "2", 5),
            ("BPL", "04:55", None, 2, 550, "3", 0),
        ],
        "12185": [
            ("BPL", None, "22:15", 1, 0, "3", 0),
            ("KTE", "04:35", "04:40", 2, 402, "2", 5),
            ("STA", "06:05", "06:10", 2, 500, "1", 5),
            ("REWA", "07:20", None, 2, 550, "2", 0),
        ],
        "12365": [
            ("PNBE", None, "06:00", 1, 0, "3", 0),
            ("GAYA", "07:45", "07:50", 1, 92, "1", 5),
            ("KQR", "09:10", "09:12", 1, 168, "1", 2),
            ("RNC", "13:55", None, 1, 412, "1", 0),
        ],
        "12366": [
            ("RNC", None, "14:25", 1, 0, "1", 0),
            ("KQR", "18:45", "18:47", 1, 244, "1", 2),
            ("GAYA", "20:15", "20:20", 1, 320, "1", 5),
            ("PNBE", "22:25", None, 1, 412, "3", 0),
        ],
        "11062": [
            ("MFP", None, "14:15", 1, 0, "2", 0),
            ("PNBE", "16:10", "16:20", 1, 75, "4", 10),
            ("DNR", "16:35", "16:37", 1, 85, "1", 2),
            ("ARA", "17:08", "17:10", 1, 124, "2", 2),
            ("BXR", "17:58", "18:00", 1, 193, "1", 2),
            ("DDU", "19:35", "19:45", 1, 287, "4", 10),
            ("PRYJ", "22:45", "22:50", 1, 439, "3", 5),
            ("STA", "02:35", "02:40", 2, 617, "1", 5),
            ("KTE", "04:10", "04:15", 2, 715, "2", 5),
            ("JBP", "05:45", "05:55", 2, 806, "1", 10),
            ("NGP", "15:20", None, 2, 1345, "1", 0),
        ],
        "12260": [
            ("NDLS", None, "19:45", 1, 0, "7", 0),
            ("CNB", "00:15", "00:20", 2, 440, "3", 5),
            ("DHN", "09:10", "09:15", 2, 1192, "1", 5),
            ("HWH", "12:55", None, 2, 1451, "8", 0),
        ],
    }
    for tnum, stops in schedule_defs.items():
        tid = train_ids.get(tnum)
        if not tid:
            continue
        cur.execute("SELECT COUNT(*) AS c FROM train_schedules WHERE train_id = %s", (tid,))
        if cur.fetchone()["c"] == 0:
            for idx, s in enumerate(stops, start=1):
                cur.execute(queries.INSERT_TRAIN_STOP, (tid, s[0], idx, s[1], s[2], s[3], s[4], s[5], s[6]))

    class_sets = {
        "rajdhani": [
            ("1A", "AC First Class", "H", 1, 18, 18, 0, 10, 1500, 3.10, 60, 75, 5),
            ("2A", "AC 2 Tier", "A", 2, 24, 48, 4, 15, 950, 2.05, 50, 45, 5),
            ("3A", "AC 3 Tier", "B", 2, 32, 64, 6, 20, 680, 1.48, 40, 45, 5),
        ],
        "chair": [
            ("EC", "Executive Chair Car", "E", 1, 20, 20, 0, 10, 1050, 3.05, 60, 75, 5),
            ("CC", "AC Chair Car", "C", 2, 32, 64, 4, 18, 520, 1.72, 40, 45, 5),
        ],
        "mail": [
            ("2A", "AC 2 Tier", "A", 1, 24, 24, 4, 15, 780, 1.65, 50, 45, 5),
            ("3A", "AC 3 Tier", "B", 2, 28, 56, 6, 20, 540, 1.15, 40, 45, 5),
            ("SL", "Sleeper Class", "S", 3, 32, 96, 8, 25, 200, 0.46, 20, 30, 0),
        ],
    }
    train_class_map = {
        "12952": "rajdhani", "12951": "rajdhani", "12302": "rajdhani", "12301": "rajdhani",
        "12958": "rajdhani", "12310": "rajdhani", "12309": "rajdhani", "12430": "rajdhani",
        "22436": "chair", "12002": "chair", "12008": "chair", "12124": "chair",
        "12365": "chair", "12366": "chair",
        "12904": "mail", "12622": "mail", "12724": "mail", "12260": "mail",
        "12393": "mail", "12394": "mail", "12397": "mail", "12398": "mail",
        "12428": "mail", "12427": "mail", "12186": "mail", "12185": "mail", "11062": "mail",
    }
    for tnum, key in train_class_map.items():
        tid = train_ids.get(tnum)
        if not tid:
            continue
        cur.execute("SELECT COUNT(*) AS c FROM train_classes WHERE train_id = %s", (tid,))
        if cur.fetchone()["c"] == 0:
            for c in class_sets[key]:
                cur.execute(queries.INSERT_TRAIN_CLASS, (tid, *c))

    # Seed sample bookings with dynamic future dates
    cur.execute("SELECT COUNT(*) AS c FROM bookings")
    if cur.fetchone()["c"] == 0 and demo_user_id and priya_user_id:
        today = date.today()
        d3 = today + timedelta(days=3)
        d4 = today + timedelta(days=4)
        d7 = today + timedelta(days=7)
        d1 = today + timedelta(days=1)

        if "12952" in train_ids:
            cur.execute(
                queries.INSERT_BOOKING,
                (
                    "4829105374", demo_user_id, train_ids["12952"], "NDLS", "MMCT",
                    1, 5, d3.isoformat(),
                    datetime(d3.year, d3.month, d3.day, 16, 55),
                    datetime(d4.year, d4.month, d4.day, 8, 35),
                    1384, "3A", "demo@railsync.in", "9876543210",
                    4096.0, 170.0, 213.3, 4479.0, "CONFIRMED", "PAY-RS-881204",
                ),
            )
            b1_id = cur.lastrowid
            cur.execute(queries.INSERT_BOOKING_PASSENGER, (b1_id, "Aarav Sharma", 29, "Male", "Lower", "1", "B1", "LB", "CONFIRMED", None, 2239.5))
            cur.execute(queries.INSERT_BOOKING_PASSENGER, (b1_id, "Meera Sharma", 27, "Female", "Side Lower", "2", "B1", "MB", "CONFIRMED", None, 2239.5))

            cur.execute(
                queries.INSERT_BOOKING,
                (
                    "7152048931", priya_user_id, train_ids["12952"], "NDLS", "KOTA",
                    1, 2, d1.isoformat(),
                    datetime(d1.year, d1.month, d1.day, 16, 55),
                    datetime(d1.year, d1.month, d1.day, 21, 30),
                    465, "3A", "priya@railsync.in", "9812345678",
                    688.0, 85.0, 38.65, 812.0, "CONFIRMED", "PAY-RS-915022",
                ),
            )
            b3_id = cur.lastrowid
            cur.execute(queries.INSERT_BOOKING_PASSENGER, (b3_id, "Priya Nair", 31, "Female", "Lower", "1", "B1", "LB", "CONFIRMED", None, 812.0))

        if "22436" in train_ids:
            cur.execute(
                queries.INSERT_BOOKING,
                (
                    "6394812057", demo_user_id, train_ids["22436"], "NDLS", "BSB",
                    1, 4, d7.isoformat(),
                    datetime(d7.year, d7.month, d7.day, 6, 0),
                    datetime(d7.year, d7.month, d7.day, 14, 0),
                    759, "CC", "demo@railsync.in", "9876543210",
                    1305.0, 85.0, 69.5, 1460.0, "CONFIRMED", "PAY-RS-902411",
                ),
            )
            b2_id = cur.lastrowid
            cur.execute(queries.INSERT_BOOKING_PASSENGER, (b2_id, "Aarav Sharma", 29, "Male", "Window", "1", "C1", "WS", "CONFIRMED", None, 1460.0))
