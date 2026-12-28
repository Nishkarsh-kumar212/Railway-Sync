-- =====================================================================
-- RailSync — Seed Data (MySQL 8.0+)
-- NOTE: User accounts, schedules, classes & sample bookings are seeded
--       idempotently by app/db.py (safe to re-run without wiping data).
-- =====================================================================

USE railsync;

-- Stations (38 major Indian railway junctions)
INSERT IGNORE INTO stations (code, name, city, state) VALUES
  ('NDLS', 'New Delhi', 'New Delhi', 'Delhi'),
  ('AGC',  'Agra Cantt', 'Agra', 'Uttar Pradesh'),
  ('GWL',  'Gwalior Jn', 'Gwalior', 'Madhya Pradesh'),
  ('VGLJ', 'Virangana Lakshmibai Jhansi', 'Jhansi', 'Uttar Pradesh'),
  ('BPL',  'Bhopal Jn', 'Bhopal', 'Madhya Pradesh'),
  ('NGP',  'Nagpur Jn', 'Nagpur', 'Maharashtra'),
  ('KOTA', 'Kota Jn', 'Kota', 'Rajasthan'),
  ('BRC',  'Vadodara Jn', 'Vadodara', 'Gujarat'),
  ('ST',   'Surat', 'Surat', 'Gujarat'),
  ('MMCT', 'Mumbai Central', 'Mumbai', 'Maharashtra'),
  ('CNB',  'Kanpur Central', 'Kanpur', 'Uttar Pradesh'),
  ('PRYJ', 'Prayagraj Jn', 'Prayagraj', 'Uttar Pradesh'),
  ('DDU',  'Pt. DD Upadhyaya Jn', 'Mughalsarai', 'Uttar Pradesh'),
  ('PNBE', 'Patna Jn', 'Patna', 'Bihar'),
  ('RJPB', 'Rajendra Nagar Terminal', 'Patna', 'Bihar'),
  ('DNR',  'Danapur', 'Patna', 'Bihar'),
  ('ARA',  'Ara Jn', 'Arrah', 'Bihar'),
  ('BXR',  'Buxar', 'Buxar', 'Bihar'),
  ('GAYA', 'Gaya Jn', 'Gaya', 'Bihar'),
  ('KQR',  'Koderma Jn', 'Koderma', 'Jharkhand'),
  ('KIUL', 'Kiul Jn', 'Lakhisarai', 'Bihar'),
  ('MFP',  'Muzaffarpur Jn', 'Muzaffarpur', 'Bihar'),
  ('RNC',  'Ranchi Jn', 'Ranchi', 'Jharkhand'),
  ('TATA', 'Tatanagar Jn', 'Jamshedpur', 'Jharkhand'),
  ('DHN',  'Dhanbad Jn', 'Dhanbad', 'Jharkhand'),
  ('HWH',  'Howrah Jn', 'Kolkata', 'West Bengal'),
  ('LKO',  'Lucknow Charbagh', 'Lucknow', 'Uttar Pradesh'),
  ('BSB',  'Varanasi Jn', 'Varanasi', 'Uttar Pradesh'),
  ('STA',  'Satna Jn', 'Satna', 'Madhya Pradesh'),
  ('REWA', 'Rewa', 'Rewa', 'Madhya Pradesh'),
  ('KTE',  'Katni Jn', 'Katni', 'Madhya Pradesh'),
  ('JBP',  'Jabalpur Jn', 'Jabalpur', 'Madhya Pradesh'),
  ('JP',   'Jaipur Jn', 'Jaipur', 'Rajasthan'),
  ('ADI',  'Ahmedabad Jn', 'Ahmedabad', 'Gujarat'),
  ('PUNE', 'Pune Jn', 'Pune', 'Maharashtra'),
  ('SC',   'Secunderabad Jn', 'Hyderabad', 'Telangana'),
  ('MAS',  'MGR Chennai Central', 'Chennai', 'Tamil Nadu'),
  ('SBC',  'KSR Bengaluru City', 'Bengaluru', 'Karnataka');

-- Trains (26 bidirectional & regional routes)
INSERT IGNORE INTO trains (train_number, name, train_type, running_days, is_active) VALUES
  ('12952', 'Mumbai Tejas Rajdhani Express', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12951', 'New Delhi Tejas Rajdhani Express', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12904', 'Golden Temple Mail', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12302', 'Howrah Rajdhani Express', 'Rajdhani', 'Mon,Tue,Wed,Thu,Sat,Sun', 1),
  ('12301', 'New Delhi Rajdhani Express (via Gaya)', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('22436', 'Vande Bharat Express (Varanasi)', 'Vande Bharat', 'Mon,Tue,Wed,Fri,Sat,Sun', 1),
  ('12002', 'Bhopal Shatabdi Express', 'Shatabdi', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12622', 'Tamil Nadu Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12958', 'Swarna Jayanti Rajdhani', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12724', 'Telangana Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12008', 'Shatabdi Express (Chennai-Bengaluru)', 'Shatabdi', 'Mon,Tue,Thu,Fri,Sat,Sun', 1),
  ('12124', 'Deccan Queen Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12430', 'Lucknow AC Superfast', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12310', 'Tejas Rajdhani (Patna)', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12309', 'Tejas Rajdhani (Patna-New Delhi)', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12393', 'Sampoorna Kranti Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12394', 'Sampoorna Kranti Express (Return)', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12397', 'Mahabodhi Express (Gaya-New Delhi)', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12398', 'Mahabodhi Express (New Delhi-Gaya)', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12428', 'Rewa - New Delhi SF Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12427', 'New Delhi - Rewa SF Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12186', 'Rewanchal Express (Rewa-Bhopal)', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12185', 'Rewanchal Express (Bhopal-Rewa)', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12365', 'Patna - Ranchi Jan Shatabdi', 'Shatabdi', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12366', 'Ranchi - Patna Jan Shatabdi', 'Shatabdi', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('11062', 'Pawan Express (Muzaffarpur-Nagpur)', 'Express', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12260', 'Duronto Express (Howrah)', 'Express', 'Mon,Wed,Fri,Sun', 1);
