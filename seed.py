"""Demo data so the project looks alive on first run."""
from werkzeug.security import generate_password_hash

def run(con):
    pw = generate_password_hash("password123")
    customers = [("Rahim Uddin", "rahim@demo.com", "01711000001"), ("Nusrat Jahan", "nusrat@demo.com", "01711000002"),
                 ("Tanvir Hasan", "tanvir@demo.com", "01711000003")]
    for n, e, ph in customers:
        con.execute("INSERT INTO users(name,email,password_hash,phone,role) VALUES (?,?,?,?,'customer')", (n, e, pw, ph))
    providers = [  # name, email, phone, category, city, rate, bio
        ("Kamal Hossain", "kamal@demo.com", "01811000001", "Electrician", "Gazipur", 450, "10 years wiring homes and shops."),
        ("Jamal Mia", "jamal@demo.com", "01811000002", "Plumber", "Dhaka", 400, "Leak repair, pipe fitting, bathroom installs."),
        ("Sabbir Ahmed", "sabbir@demo.com", "01811000003", "Carpenter", "Gazipur", 500, "Custom furniture and door/window repair."),
        ("Rubel Sheikh", "rubel@demo.com", "01811000004", "Mechanic", "Dhaka", 600, "Cars and motorbikes, quick diagnostics."),
        ("Anwar Hossain", "anwar@demo.com", "01811000005", "Painter", "Narayanganj", 350, "Interior and exterior wall painting."),
        ("Salma Khatun", "salma@demo.com", "01811000006", "Tailor", "Dhaka", 300, "Alterations and custom stitching."),
    ]
    for n, e, ph, cat, city, rate, bio in providers:
        uid = con.execute("INSERT INTO users(name,email,password_hash,phone,role) VALUES (?,?,?,?,'provider')",
                          (n, e, pw, ph)).lastrowid
        cid = con.execute("SELECT category_id FROM categories WHERE name=?", (cat,)).fetchone()[0]
        con.execute("INSERT INTO providers(provider_id,category_id,bio,city,hourly_rate,verified) VALUES (?,?,?,?,?,1)",
                    (uid, cid, bio, city, rate))
    # one unverified provider for the admin to approve
    uid = con.execute("INSERT INTO users(name,email,password_hash,phone,role) VALUES ('New Plumber','newplumber@demo.com',?,'01811000099','provider')", (pw,)).lastrowid
    con.execute("INSERT INTO providers(provider_id,category_id,bio,city,hourly_rate,verified) VALUES (?,2,'Waiting for approval',?,380,0)", (uid, "Dhaka"))
    # bookings + reviews
    B = [(2, 5, "2026-11-10", "House 12, Road 3, Gazipur", "Fan wiring", "completed"),
         (3, 6, "2026-11-12", "Flat 4B, Mirpur", "Leaking tap", "completed"),
         (2, 7, "2026-11-15", "Tongi Bazar", "Door repair", "completed"),
         (4, 5, "2026-12-05", "Konabari", "Switchboard install", "accepted"),
         (3, 8, "2026-12-07", "Uttara", "Car AC check", "pending")]
    for c, p, d, a, desc, s in B:
        con.execute("INSERT INTO bookings(customer_id,provider_id,service_date,address,description,status) VALUES (?,?,?,?,?,?)",
                    (c, p, d, a, desc, s))
    for bid, r, cm in [(1, 5, "Very professional and quick!"), (2, 4, "Fixed it fast."), (3, 5, "Excellent work.")]:
        con.execute("INSERT INTO reviews(booking_id,rating,comment) VALUES (?,?,?)", (bid, r, cm))
    con.commit()
