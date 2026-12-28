-- =====================================================================
-- RailSync — Railway Reservation Management System
-- MySQL 8.0+ Schema (InnoDB, utf8mb4)
-- =====================================================================

CREATE DATABASE IF NOT EXISTS railsync
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE railsync;

-- 1. Users (Passengers & Admins)
CREATE TABLE IF NOT EXISTS users (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(190) NOT NULL,
  phone VARCHAR(25) NOT NULL DEFAULT '',
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('user', 'admin') NOT NULL DEFAULT 'user',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Sessions (Server-side authenticated sessions)
CREATE TABLE IF NOT EXISTS sessions (
  token_hash CHAR(64) NOT NULL,
  user_id INT UNSIGNED NOT NULL,
  expires_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (token_hash),
  KEY idx_sessions_user (user_id),
  CONSTRAINT fk_sessions_user
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Stations
CREATE TABLE IF NOT EXISTS stations (
  code VARCHAR(10) NOT NULL,
  name VARCHAR(120) NOT NULL,
  city VARCHAR(100) NOT NULL,
  state VARCHAR(100) NOT NULL,
  PRIMARY KEY (code),
  KEY idx_stations_name (name),
  KEY idx_stations_city (city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Trains
CREATE TABLE IF NOT EXISTS trains (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  train_number VARCHAR(10) NOT NULL,
  name VARCHAR(140) NOT NULL,
  train_type ENUM('Rajdhani', 'Shatabdi', 'Vande Bharat', 'Superfast', 'Express') NOT NULL DEFAULT 'Superfast',
  running_days VARCHAR(40) NOT NULL DEFAULT 'Mon,Tue,Wed,Thu,Fri,Sat,Sun',
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_trains_number (train_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Train Schedules (Multi-stop routes with distance & day offsets)
CREATE TABLE IF NOT EXISTS train_schedules (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  train_id INT UNSIGNED NOT NULL,
  station_code VARCHAR(10) NOT NULL,
  stop_order SMALLINT UNSIGNED NOT NULL,
  arrival_time CHAR(5) DEFAULT NULL,
  departure_time CHAR(5) DEFAULT NULL,
  day_number TINYINT UNSIGNED NOT NULL DEFAULT 1,
  distance_km INT UNSIGNED NOT NULL DEFAULT 0,
  platform VARCHAR(10) NOT NULL DEFAULT '1',
  halt_minutes SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  UNIQUE KEY uq_schedule_order (train_id, stop_order),
  UNIQUE KEY uq_schedule_station (train_id, station_code),
  KEY idx_schedule_station (station_code),
  CONSTRAINT fk_schedule_train
    FOREIGN KEY (train_id) REFERENCES trains(id) ON DELETE CASCADE,
  CONSTRAINT fk_schedule_station
    FOREIGN KEY (station_code) REFERENCES stations(code) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Train Travel Classes (Seat inventory & fare rules per train)
CREATE TABLE IF NOT EXISTS train_classes (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  train_id INT UNSIGNED NOT NULL,
  class_code VARCHAR(6) NOT NULL,
  class_name VARCHAR(60) NOT NULL,
  coach_prefix VARCHAR(4) NOT NULL,
  coaches_count SMALLINT UNSIGNED NOT NULL DEFAULT 1,
  seats_per_coach SMALLINT UNSIGNED NOT NULL DEFAULT 24,
  total_seats SMALLINT UNSIGNED NOT NULL,
  rac_limit SMALLINT UNSIGNED NOT NULL DEFAULT 4,
  wl_limit SMALLINT UNSIGNED NOT NULL DEFAULT 20,
  base_fare_min DECIMAL(10, 2) NOT NULL,
  rate_per_km DECIMAL(6, 3) NOT NULL,
  reservation_charge DECIMAL(8, 2) NOT NULL DEFAULT 20.00,
  superfast_charge DECIMAL(8, 2) NOT NULL DEFAULT 0.00,
  gst_percent DECIMAL(5, 2) NOT NULL DEFAULT 5.00,
  PRIMARY KEY (id),
  UNIQUE KEY uq_train_class (train_id, class_code),
  CONSTRAINT fk_class_train
    FOREIGN KEY (train_id) REFERENCES trains(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. Bookings (With unique 10-digit PNR & segment stop orders)
CREATE TABLE IF NOT EXISTS bookings (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  pnr VARCHAR(14) NOT NULL,
  user_id INT UNSIGNED NOT NULL,
  train_id INT UNSIGNED NOT NULL,
  from_station_code VARCHAR(10) NOT NULL,
  to_station_code VARCHAR(10) NOT NULL,
  from_stop_order SMALLINT UNSIGNED NOT NULL,
  to_stop_order SMALLINT UNSIGNED NOT NULL,
  journey_date DATE NOT NULL,
  departure_datetime DATETIME NOT NULL,
  arrival_datetime DATETIME NOT NULL,
  distance_km INT UNSIGNED NOT NULL,
  class_code VARCHAR(6) NOT NULL,
  contact_email VARCHAR(190) NOT NULL,
  contact_phone VARCHAR(25) NOT NULL DEFAULT '',
  base_fare_total DECIMAL(10, 2) NOT NULL,
  charges_total DECIMAL(10, 2) NOT NULL,
  gst_total DECIMAL(10, 2) NOT NULL,
  total_fare DECIMAL(10, 2) NOT NULL,
  refunded_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  status ENUM('CONFIRMED', 'PARTIAL', 'RAC', 'WAITLIST', 'CANCELLED') NOT NULL DEFAULT 'CONFIRMED',
  payment_ref VARCHAR(40) NOT NULL,
  booked_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_bookings_pnr (pnr),
  KEY idx_bookings_train_date_class (train_id, journey_date, class_code),
  KEY idx_bookings_user (user_id),
  CONSTRAINT fk_booking_user
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
  CONSTRAINT fk_booking_train
    FOREIGN KEY (train_id) REFERENCES trains(id) ON DELETE RESTRICT,
  CONSTRAINT fk_booking_from_station
    FOREIGN KEY (from_station_code) REFERENCES stations(code) ON DELETE RESTRICT,
  CONSTRAINT fk_booking_to_station
    FOREIGN KEY (to_station_code) REFERENCES stations(code) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. Booking Passengers (Per-passenger berth, queue & refund tracking)
CREATE TABLE IF NOT EXISTS booking_passengers (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  booking_id INT UNSIGNED NOT NULL,
  passenger_name VARCHAR(120) NOT NULL,
  age TINYINT UNSIGNED NOT NULL,
  gender ENUM('Male', 'Female', 'Other') NOT NULL,
  berth_preference VARCHAR(30) NOT NULL DEFAULT 'No Preference',
  seat_number VARCHAR(10) DEFAULT NULL,
  coach VARCHAR(10) DEFAULT NULL,
  berth_type VARCHAR(10) DEFAULT NULL,
  status ENUM('CONFIRMED', 'RAC', 'WAITLIST', 'CANCELLED') NOT NULL DEFAULT 'CONFIRMED',
  queue_number SMALLINT UNSIGNED DEFAULT NULL,
  fare DECIMAL(10, 2) NOT NULL,
  refund_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
  cancelled_at DATETIME DEFAULT NULL,
  PRIMARY KEY (id),
  KEY idx_passengers_booking (booking_id),
  KEY idx_passengers_status (status),
  CONSTRAINT fk_pax_booking
    FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 9. Refunds Ledger (Automatic cancellation refund records)
CREATE TABLE IF NOT EXISTS refunds (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  refund_ref VARCHAR(40) NOT NULL,
  booking_id INT UNSIGNED NOT NULL,
  passenger_id INT UNSIGNED DEFAULT NULL,
  pnr VARCHAR(14) NOT NULL,
  gross_fare DECIMAL(10, 2) NOT NULL,
  deduction_amount DECIMAL(10, 2) NOT NULL,
  refund_amount DECIMAL(10, 2) NOT NULL,
  hours_before_departure DECIMAL(10, 2) NOT NULL,
  policy_applied VARCHAR(255) NOT NULL,
  reason VARCHAR(200) NOT NULL DEFAULT 'User Requested Cancellation',
  status ENUM('PROCESSED', 'PENDING') NOT NULL DEFAULT 'PROCESSED',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_refund_ref (refund_ref),
  KEY idx_refunds_booking (booking_id),
  KEY idx_refunds_pnr (pnr),
  CONSTRAINT fk_refund_booking
    FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
  CONSTRAINT fk_refund_passenger
    FOREIGN KEY (passenger_id) REFERENCES booking_passengers(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
