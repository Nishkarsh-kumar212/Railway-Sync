# RailSync — Railway Reservation Management System

Full-stack **Railway Reservation Management System** built with your exact requested stack:

| Technology | Purpose |
|------------|---------|
| **Python** | Backend logic (`app/logic.py`, `app/services.py`, `app/auth.py`) |
| **FastAPI** | REST API (`/api/*`, interactive Swagger docs at `/docs`) & HTML routing |
| **MySQL** | Relational database (`InnoDB`, `utf8mb4`, foreign keys, row-level locking `FOR UPDATE`) |
| **HTML + CSS** | Clean, zero-JavaScript server-rendered frontend (`templates/*.html`, `static/styles.css`) |
| **SQL** | Explicit parameterized SQL queries (`sql/schema.sql`, `sql/seed.sql`, `app/queries.py`) |

## Main Features

1. **User Registration & Login** (`/register`, `/login`, `/api/auth/*`) — salted `scrypt` password hashing, MySQL-backed server sessions (`HttpOnly` cookie + Bearer token).
2. **Search Trains Between Two Stations** (`/`, `/api/trains/search`) — true multi-stop intermediate route matching, running-day indicators, type filter pills, and sorting (`Departure`, `Fastest`, `Lowest Fare`).
3. **Check Seat Availability** (`/availability/{train_id}`, `/api/trains/{id}/availability`) — **segment-aware availability** (a seat booked `NDLS → KOTA` stays available `KOTA → MMCT`) with a 6-day availability matrix and full route schedule.
4. **Book Railway Tickets** (`/book`, `/api/bookings`) — 1–6 passengers, berth preferences, atomic MySQL transaction with `SELECT ... FOR UPDATE`, coach/berth assignment, and RAC/WL queueing.
5. **Generate PNR Number** (`/pnr`, `/api/pnr/{pnr}`) — unique 10-digit PNR, public status lookup, and printable e-ticket.
6. **Cancel Tickets** (`/bookings/{pnr}/cancel`, `/api/bookings/{pnr}/cancel`) — cancel entire ticket or selected passengers, live refund preview, instant seat release, and **automatic RAC → CONFIRMED / WL → RAC promotion**.
7. **Automatic Refund Calculation** (`/refund-calculator`, `/api/refunds/estimate`) — deterministic tiered policy:
   - Confirmed `> 48h` before departure: flat class fee (`1A`/`EC` ₹240 · `2A`/`CC` ₹200 · `3A` ₹180 · `SL` ₹120)
   - Confirmed `12–48h`: 25% deduction (min flat fee)
   - Confirmed `4–12h`: 50% deduction (min flat fee)
   - Confirmed `< 4h`: non-refundable (₹0)
   - `RAC` / `WL` `≥ 30m`: ₹60 clerkage fee; `< 30m`: non-refundable
8. **Admin Panel** (`/admin`, `/api/admin/*`) — KPI dashboard, train CRUD, multi-stop schedule editor, station management, bookings search, and refund audit ledger.

## Project Structure

```text
├── requirements.txt
├── .env.example
├── sql/
│   ├── schema.sql          # MySQL 8.0+ InnoDB schema (9 tables with FKs & indexes)
│   └── seed.sql            # 24 stations & 14 trains seed SQL
├── app/
│   ├── config.py           # Environment config (.env)
│   ├── db.py               # PyMySQL connection, auto-schema init & dynamic seeding
│   ├── queries.py          # Explicit parameterized SQL queries
│   ├── auth.py             # scrypt hashing & MySQL session management
│   ├── logic.py            # Fare, availability, PNR, refund & promotion logic
│   ├── services.py         # Shared DB/transaction services
│   ├── api.py              # FastAPI REST API router (/api/*)
│   ├── pages.py            # FastAPI Jinja2 HTML page routes
│   └── main.py             # FastAPI app entrypoint
├── static/styles.css       # Pure CSS stylesheet
├── templates/*.html        # Pure HTML templates (no JS framework required)
└── tests/test_logic.py     # Unit & FastAPI contract tests
```

## Setup & Run

### 1. Install Python dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Install & start MySQL (macOS Homebrew)
```bash
brew install mysql
brew services start mysql
```

### 3. Configure `.env`
```bash
cp .env.example .env
# Edit MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD if needed
```

### 4. Start the FastAPI server
```bash
uvicorn app.main:app --reload --port 8000
```
On first startup, RailSync automatically executes `sql/schema.sql`, `sql/seed.sql`, and seeds demo accounts, schedules, classes, and sample bookings!

- **Web App (HTML + CSS):** http://localhost:8000
- **Interactive REST API Docs (Swagger):** http://localhost:8000/docs

### Demo Accounts
| Role | Email | Password |
|------|-------|----------|
| **Admin** | `admin@railsync.in` | `admin123` |
| **Passenger** | `demo@railsync.in` | `demo123` |
| **Passenger** | `priya@railsync.in` | `priya123` |

### Sample PNRs
- `4829105374` (`12952` `NDLS → MMCT`, 3A)
- `6394812057` (`22436` `NDLS → BSB`, CC)
- `7152048931` (`12952` `NDLS → KOTA`, 3A)

## Run Tests
```bash
.venv/bin/python -m pytest -v
```

## Real-World Enhancements Added
- **Interactive Coach Seat Map (`/seatmap/{train_id}`):** Click any green berth (`LB`, `MB`, `UB`, `SL`, `SU`, `WS`, `AS`) in any coach to reserve that exact seat on your segment.
- **Scannable QR Code & Downloadable PDF E-Ticket (`/pnr/{pnr}/qr.svg`, `/pnr/{pnr}/pdf`):** IRCTC-style Electronic Reservation Slip (ERS) with embedded QR verification payload.
- **Chart Preparation Status & Countdown:** Automatically shows `Chart Not Prepared`, `Chart Prepared` (within 4 hrs of departure), or `Train Departed` with live time remaining.
- **Optional Live Indian Railways PNR Fallback (`app/external.py`):** Set `LIVE_RAIL_API_KEY` (RapidAPI IRCTC key) in `.env` to look up external real-world PNRs when not found in RailSync's MySQL database.
- **Optional Email E-Tickets & Refund Receipts (`app/notifications.py`):** Set `SMTP_HOST`, `SMTP_USER`, and `SMTP_PASS` in `.env` to send HTML confirmation and cancellation emails automatically.

## Deploy to Vercel

This repo includes [vercel.json](vercel.json) configured for Vercel's Python FastAPI runtime (`app/main.py` on Fluid Compute).

1. **Provision a Cloud MySQL Database** (Vercel serverless functions cannot reach `127.0.0.1:3306`):
   - Recommended free/managed options: **TiDB Cloud Serverless**, **Aiven for MySQL**, **Railway MySQL**, or **DigitalOcean Managed MySQL**.
2. **Import your GitHub repo on Vercel**:
   - Go to https://vercel.com/new and select `Nishkarsh-kumar212/Railway-Sync`.
   - Vercel automatically detects FastAPI (`app/main.py`).
3. **Add Environment Variables in Vercel Project Settings**:
   - `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`
   - `MYSQL_SSL=true` (required by most cloud MySQL providers)
   - `AUTO_INIT_DB=true` (auto-creates tables & seeds data on first cold start; switch to `false` after first boot if preferred)
   - Optional: `LIVE_RAIL_API_KEY`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`
4. **Deploy!** Once live, open `https://<your-app>.vercel.app` and Swagger docs at `https://<your-app>.vercel.app/docs`.

Or deploy via CLI:
```bash
npm i -g vercel
vercel --prod
```
