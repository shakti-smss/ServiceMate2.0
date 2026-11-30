# ServiceMate – Local Service Provider Marketplace
DBMS course project. Flask + SQLite (relational SQL), server-rendered HTML/CSS.

## Run (3 steps)
```
pip install -r requirements.txt
python app.py
# open http://127.0.0.1:5000
This website is also running LIVE on: https://shakti21.pythonanywhere.com/
```
The database (`servicemate.db`) is created from `schema.sql` and filled with demo data on first run.
To reset everything, stop the app and delete `servicemate.db`.

## Demo logins
| Role | Email | Password |
|---|---|---|
| Admin | admin@servicemate.com | admin123 |
| Customer | rahim@demo.com | password123 |
| Provider | kamal@demo.com | password123 |

## Features
- **Customer:** sign up, search categories, filter providers (category / city / sort), book, cancel, review completed jobs.
- **Provider:** sign up with PDF document, edit profile, accept / reject / complete bookings, see rating.
- **Admin:** verify or reject providers (view their PDF), delete users, platform stats, SQL reports page.

## Database design
Tables: `users`, `categories`, `providers`, `bookings`, `reviews` (see `schema.sql`).

```
users 1───1 providers (provider is a user; PK = FK)
categories 1───* providers
users(customer) 1───* bookings *───1 providers
bookings 1───0..1 reviews
```
- **Normalization:** 3NF. Category names live once in `categories`; contact data once in `users`; reviews reference a booking, so customer and provider are never duplicated.
- **Controlled denormalization:** `providers.avg_rating` and `review_count` are maintained by trigger `trg_review_insert` for fast listing.
- **Constraints:** PK, FK with `ON DELETE CASCADE`, `UNIQUE(email)`, `UNIQUE(reviews.booking_id)`, `CHECK` on role, status, rating (1–5), rate >= 0.
- **Index:** on provider category, customer bookings, provider+status.
- **View:** `v_provider_listing` (joins providers, users, categories).
- **Queries for the report:** Admin > SQL Reports shows JOIN, GROUP BY / HAVING, NOT EXISTS and nested subquery examples with the SQL text.

## Notes
- Passwords are hashed (Werkzeug). All SQL uses parameter binding (no SQL injection).
- Set `SECRET_KEY` env var before any real deployment.
- Original Firebase prototype was replaced because Firestore is NoSQL; this version uses SQL as the course expects.
- Mobile later: the same routes can be turned into a JSON API for a mobile app.
