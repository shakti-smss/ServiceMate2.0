-- ServiceMate relational schema (3NF). SQLite syntax; portable to MySQL with minor type changes.
PRAGMA foreign_keys = ON;

CREATE TABLE users (
  user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
  name          TEXT NOT NULL,
  email         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  phone         TEXT,
  role          TEXT NOT NULL CHECK (role IN ('customer','provider','admin')),
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE categories (
  category_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL UNIQUE,
  image       TEXT NOT NULL
);

-- 1:1 with users where role='provider'
CREATE TABLE providers (
  provider_id   INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
  category_id   INTEGER NOT NULL REFERENCES categories(category_id),
  bio           TEXT,
  city          TEXT NOT NULL,
  hourly_rate   REAL NOT NULL CHECK (hourly_rate >= 0),
  document_path TEXT,
  verified      INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0,1)),
  avg_rating    REAL NOT NULL DEFAULT 0,
  review_count  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE bookings (
  booking_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  customer_id  INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  provider_id  INTEGER NOT NULL REFERENCES providers(provider_id) ON DELETE CASCADE,
  service_date TEXT NOT NULL,
  address      TEXT NOT NULL,
  description  TEXT,
  status       TEXT NOT NULL DEFAULT 'pending'
               CHECK (status IN ('pending','accepted','rejected','completed','cancelled')),
  created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- one review per completed booking
CREATE TABLE reviews (
  review_id  INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER NOT NULL UNIQUE REFERENCES bookings(booking_id) ON DELETE CASCADE,
  rating     INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  comment    TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_providers_category ON providers(category_id);
CREATE INDEX idx_bookings_customer  ON bookings(customer_id);
CREATE INDEX idx_bookings_provider  ON bookings(provider_id, status);

-- Trigger: keep provider rating summary in sync after each review
CREATE TRIGGER trg_review_insert AFTER INSERT ON reviews
BEGIN
  UPDATE providers SET
    avg_rating   = (SELECT ROUND(AVG(r.rating),2) FROM reviews r JOIN bookings b ON b.booking_id=r.booking_id
                    WHERE b.provider_id = (SELECT provider_id FROM bookings WHERE booking_id=NEW.booking_id)),
    review_count = (SELECT COUNT(*) FROM reviews r JOIN bookings b ON b.booking_id=r.booking_id
                    WHERE b.provider_id = (SELECT provider_id FROM bookings WHERE booking_id=NEW.booking_id))
  WHERE provider_id = (SELECT provider_id FROM bookings WHERE booking_id=NEW.booking_id);
END;

-- View: public provider listing
CREATE VIEW v_provider_listing AS
SELECT p.provider_id, u.name, u.phone, c.category_id, c.name AS category, p.city, p.hourly_rate,
       p.bio, p.avg_rating, p.review_count, p.verified
FROM providers p
JOIN users u      ON u.user_id = p.provider_id
JOIN categories c ON c.category_id = p.category_id;
