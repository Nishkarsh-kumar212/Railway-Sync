-- =====================================================================
-- RailSync — Seed Data (MySQL 8.0+)
-- NOTE: User accounts & sample bookings with dynamic future dates are
--       also seeded automatically by app/db.py (with scrypt passwords).
-- =====================================================================

USE railsync;

-- Stations (24 major Indian railway junctions)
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
  ('DHN',  'Dhanbad Jn', 'Dhanbad', 'Jharkhand'),
  ('HWH',  'Howrah Jn', 'Kolkata', 'West Bengal'),
  ('LKO',  'Lucknow Charbagh', 'Lucknow', 'Uttar Pradesh'),
  ('BSB',  'Varanasi Jn', 'Varanasi', 'Uttar Pradesh'),
  ('JP',   'Jaipur Jn', 'Jaipur', 'Rajasthan'),
  ('ADI',  'Ahmedabad Jn', 'Ahmedabad', 'Gujarat'),
  ('PUNE', 'Pune Jn', 'Pune', 'Maharashtra'),
  ('SC',   'Secunderabad Jn', 'Hyderabad', 'Telangana'),
  ('MAS',  'MGR Chennai Central', 'Chennai', 'Tamil Nadu'),
  ('SBC',  'KSR Bengaluru City', 'Bengaluru', 'Karnataka');

-- Trains (14 trains)
INSERT IGNORE INTO trains (train_number, name, train_type, running_days, is_active) VALUES
  ('12952', 'Mumbai Tejas Rajdhani Express', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12951', 'New Delhi Tejas Rajdhani Express', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12904', 'Golden Temple Mail', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12302', 'Howrah Rajdhani Express', 'Rajdhani', 'Mon,Tue,Wed,Thu,Sat,Sun', 1),
  ('22436', 'Vande Bharat Express (Varanasi)', 'Vande Bharat', 'Mon,Tue,Wed,Fri,Sat,Sun', 1),
  ('12002', 'Bhopal Shatabdi Express', 'Shatabdi', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12622', 'Tamil Nadu Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12958', 'Swarna Jayanti Rajdhani', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12724', 'Telangana Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12008', 'Shatabdi Express (Chennai-Bengaluru)', 'Shatabdi', 'Mon,Tue,Thu,Fri,Sat,Sun', 1),
  ('12124', 'Deccan Queen Express', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12430', 'Lucknow AC Superfast', 'Superfast', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12310', 'Tejas Rajdhani (Patna)', 'Rajdhani', 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', 1),
  ('12260', 'Duronto Express (Howrah)', 'Express', 'Mon,Wed,Fri,Sun', 1);
