import os, sqlite3, functools
from datetime import date
from flask import (Flask, g, render_template, request, redirect, url_for,
                   session, flash, abort, send_from_directory)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "servicemate.db")
UPLOADS = os.path.join(BASE, "uploads")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

CATEGORIES = [("Electrician", "electrician.png"), ("Plumber", "plumber.png"),
              ("Carpenter", "carpenter.png"), ("Blacksmith", "blacksmith.png"),
              ("Mechanic", "mechanic.jpeg"), ("Painter", "painter.jpeg"),
              ("Key Maker", "keymaker.jpeg"), ("Cobbler", "cobbler.jpeg"),
              ("Tailor", "tailor.jpeg"), ("Pharmacies", "pharmacies.jpeg")]

# ---------- database helpers ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

def q(sql, args=(), one=False):
    cur = db().execute(sql, args)
    rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows

def ex(sql, args=()):
    cur = db().execute(sql, args)
    db().commit()
    return cur.lastrowid

def init_db():
    os.makedirs(UPLOADS, exist_ok=True)
    first = not os.path.exists(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    if first:
        con.executescript(open(os.path.join(BASE, "schema.sql")).read())
        con.executemany("INSERT INTO categories(name,image) VALUES (?,?)", CATEGORIES)
        con.execute("INSERT INTO users(name,email,password_hash,role) VALUES (?,?,?,'admin')",
                    ("Admin", "admin@servicemate.com", generate_password_hash("admin123")))
        con.commit()
        import seed
        seed.run(con)
    con.close()

# ---------- auth helpers ----------
@app.before_request
def load_user():
    g.user = None
    if "uid" in session:
        g.user = q("SELECT * FROM users WHERE user_id=?", (session["uid"],), one=True)
        if g.user is None: session.clear()

def login_required(*roles):
    def deco(f):
        @functools.wraps(f)
        def wrapper(*a, **kw):
            if g.user is None:
                flash("Please log in first.", "error")
                return redirect(url_for("login", next=request.path))
            if roles and g.user["role"] not in roles:
                abort(403)
            return f(*a, **kw)
        return wrapper
    return deco

def home_for(role):
    return url_for({"customer": "customer_dash", "provider": "provider_dash", "admin": "admin_dash"}[role])

# ---------- public pages ----------
@app.route("/")
def index():
    cats = q("SELECT * FROM categories LIMIT 4")
    stats = q("""SELECT (SELECT COUNT(*) FROM providers WHERE verified=1) AS providers,
                        (SELECT COUNT(*) FROM bookings WHERE status='completed') AS jobs,
                        (SELECT COUNT(*) FROM categories) AS cats""", one=True)
    return render_template("index.html", cats=cats, stats=stats)

@app.route("/about")
def about(): return render_template("about.html")

@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        flash("Thanks! Your message has been received.", "success")
        return redirect(url_for("contact"))
    return render_template("contact.html")

@app.route("/services")
def services():
    term = request.args.get("q", "").strip()
    cats = q("""SELECT c.*, (SELECT COUNT(*) FROM providers p WHERE p.category_id=c.category_id AND p.verified=1) AS n
                FROM categories c WHERE c.name LIKE ? ORDER BY c.name""", (f"%{term}%",))
    return render_template("services.html", cats=cats, term=term)

@app.route("/providers")
def providers():
    cat = request.args.get("category", type=int)
    city = request.args.get("city", "").strip()
    sort = request.args.get("sort", "rating")
    order = {"rating": "avg_rating DESC, review_count DESC", "price": "hourly_rate ASC",
             "reviews": "review_count DESC"}.get(sort, "avg_rating DESC")
    sql, args = "SELECT * FROM v_provider_listing WHERE verified=1", []
    if cat: sql += " AND category_id=?"; args.append(cat)
    if city: sql += " AND city LIKE ?"; args.append(f"%{city}%")
    rows = q(sql + f" ORDER BY {order}", args)
    return render_template("providers.html", rows=rows, cats=q("SELECT * FROM categories ORDER BY name"),
                           cat=cat, city=city, sort=sort)

@app.route("/provider/<int:pid>")
def provider(pid):
    p = q("SELECT * FROM v_provider_listing WHERE provider_id=? AND verified=1", (pid,), one=True)
    if not p: abort(404)
    reviews = q("""SELECT r.rating, r.comment, r.created_at, u.name AS customer
                   FROM reviews r JOIN bookings b ON b.booking_id=r.booking_id
                   JOIN users u ON u.user_id=b.customer_id
                   WHERE b.provider_id=? ORDER BY r.created_at DESC""", (pid,))
    return render_template("provider.html", p=p, reviews=reviews)

# ---------- auth ----------
@app.route("/signup", methods=["GET", "POST"])
def signup():
    cats = q("SELECT * FROM categories ORDER BY name")
    if request.method == "POST":
        f = request.form
        name, email, pw = f["name"].strip(), f["email"].strip().lower(), f["password"]
        role = f["role"] if f["role"] in ("customer", "provider") else "customer"
        if len(pw) < 6:
            flash("Password must be at least 6 characters.", "error")
        elif q("SELECT 1 FROM users WHERE email=?", (email,), one=True):
            flash("That email is already registered.", "error")
        else:
            doc = None
            if role == "provider":
                file = request.files.get("document")
                if not (f.get("city", "").strip() and f.get("category_id") and f.get("hourly_rate")):
                    flash("Providers must fill in category, city and hourly rate.", "error")
                    return render_template("signup.html", cats=cats)
                if file and file.filename:
                    if not file.filename.lower().endswith(".pdf"):
                        flash("Verification document must be a PDF.", "error")
                        return render_template("signup.html", cats=cats)
                    doc = f"{email.replace('@','_')}_{secure_filename(file.filename)}"
                    file.save(os.path.join(UPLOADS, doc))
            uid = ex("INSERT INTO users(name,email,password_hash,phone,role) VALUES (?,?,?,?,?)",
                     (name, email, generate_password_hash(pw), f.get("phone", "").strip(), role))
            if role == "provider":
                ex("""INSERT INTO providers(provider_id,category_id,bio,city,hourly_rate,document_path)
                      VALUES (?,?,?,?,?,?)""",
                   (uid, int(f["category_id"]), f.get("bio", "").strip(), f["city"].strip(),
                    float(f["hourly_rate"]), doc))
                flash("Account created. An admin must verify you before you appear in search.", "success")
            else:
                flash("Account created. Welcome!", "success")
            session["uid"] = uid
            return redirect(home_for(role))
    return render_template("signup.html", cats=cats)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = q("SELECT * FROM users WHERE email=?", (request.form["email"].strip().lower(),), one=True)
        if u and check_password_hash(u["password_hash"], request.form["password"]):
            session["uid"] = u["user_id"]
            nxt = request.args.get("next")
            return redirect(nxt if nxt and nxt.startswith("/") else home_for(u["role"]))
        flash("Invalid email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))

# ---------- customer ----------
@app.route("/book/<int:pid>", methods=["GET", "POST"])
@login_required("customer")
def book(pid):
    p = q("SELECT * FROM v_provider_listing WHERE provider_id=? AND verified=1", (pid,), one=True)
    if not p: abort(404)
    if request.method == "POST":
        d = request.form["service_date"]
        if d < date.today().isoformat():
            flash("Please choose a date today or later.", "error")
        else:
            ex("INSERT INTO bookings(customer_id,provider_id,service_date,address,description) VALUES (?,?,?,?,?)",
               (g.user["user_id"], pid, d, request.form["address"].strip(), request.form.get("description", "").strip()))
            flash("Booking request sent!", "success")
            return redirect(url_for("customer_dash"))
    return render_template("book.html", p=p, today=date.today().isoformat())

@app.route("/dashboard/customer")
@login_required("customer")
def customer_dash():
    rows = q("""SELECT b.*, u.name AS provider_name, u.phone AS provider_phone, c.name AS category,
                       r.rating, r.comment
                FROM bookings b JOIN users u ON u.user_id=b.provider_id
                JOIN providers p ON p.provider_id=b.provider_id
                JOIN categories c ON c.category_id=p.category_id
                LEFT JOIN reviews r ON r.booking_id=b.booking_id
                WHERE b.customer_id=? ORDER BY b.created_at DESC""", (g.user["user_id"],))
    return render_template("customer_dash.html", rows=rows)

@app.post("/booking/<int:bid>/cancel")
@login_required("customer")
def cancel_booking(bid):
    ex("UPDATE bookings SET status='cancelled' WHERE booking_id=? AND customer_id=? AND status IN ('pending','accepted')",
       (bid, g.user["user_id"]))
    flash("Booking cancelled.", "success")
    return redirect(url_for("customer_dash"))

@app.post("/booking/<int:bid>/review")
@login_required("customer")
def review(bid):
    b = q("SELECT * FROM bookings WHERE booking_id=? AND customer_id=? AND status='completed'",
          (bid, g.user["user_id"]), one=True)
    if not b: abort(404)
    if q("SELECT 1 FROM reviews WHERE booking_id=?", (bid,), one=True):
        flash("You already reviewed this job.", "error")
    else:
        ex("INSERT INTO reviews(booking_id,rating,comment) VALUES (?,?,?)",
           (bid, int(request.form["rating"]), request.form.get("comment", "").strip()))
        flash("Thanks for your review!", "success")
    return redirect(url_for("customer_dash"))

# ---------- provider ----------
@app.route("/dashboard/provider", methods=["GET", "POST"])
@login_required("provider")
def provider_dash():
    uid = g.user["user_id"]
    if request.method == "POST":
        f = request.form
        ex("UPDATE providers SET bio=?, city=?, hourly_rate=?, category_id=? WHERE provider_id=?",
           (f["bio"].strip(), f["city"].strip(), float(f["hourly_rate"]), int(f["category_id"]), uid))
        ex("UPDATE users SET phone=? WHERE user_id=?", (f["phone"].strip(), uid))
        flash("Profile updated.", "success")
        return redirect(url_for("provider_dash"))
    prof = q("SELECT * FROM providers WHERE provider_id=?", (uid,), one=True)
    rows = q("""SELECT b.*, u.name AS customer_name, u.phone AS customer_phone
                FROM bookings b JOIN users u ON u.user_id=b.customer_id
                WHERE b.provider_id=? ORDER BY CASE b.status WHEN 'pending' THEN 0 WHEN 'accepted' THEN 1 ELSE 2 END,
                b.service_date""", (uid,))
    earned = q("""SELECT COALESCE(COUNT(*),0) AS jobs FROM bookings WHERE provider_id=? AND status='completed'""",
               (uid,), one=True)
    return render_template("provider_dash.html", prof=prof, rows=rows, jobs=earned["jobs"],
                           cats=q("SELECT * FROM categories ORDER BY name"))

@app.post("/booking/<int:bid>/<action>")
@login_required("provider")
def booking_action(bid, action):
    allowed = {"accept": ("accepted", "pending"), "reject": ("rejected", "pending"),
               "complete": ("completed", "accepted")}
    if action not in allowed: abort(404)
    new, old = allowed[action]
    ex("UPDATE bookings SET status=? WHERE booking_id=? AND provider_id=? AND status=?",
       (new, bid, g.user["user_id"], old))
    return redirect(url_for("provider_dash"))

# ---------- admin ----------
@app.route("/dashboard/admin")
@login_required("admin")
def admin_dash():
    stats = q("""SELECT (SELECT COUNT(*) FROM users WHERE role='customer') AS customers,
                        (SELECT COUNT(*) FROM providers) AS providers,
                        (SELECT COUNT(*) FROM providers WHERE verified=0) AS unverified,
                        (SELECT COUNT(*) FROM bookings) AS bookings,
                        (SELECT COUNT(*) FROM reviews) AS reviews""", one=True)
    pending = q("""SELECT p.*, u.name, u.email, c.name AS category FROM providers p
                   JOIN users u ON u.user_id=p.provider_id JOIN categories c ON c.category_id=p.category_id
                   WHERE p.verified=0""")
    users = q("SELECT user_id,name,email,role,created_at FROM users ORDER BY created_at DESC")
    return render_template("admin_dash.html", stats=stats, pending=pending, users=users)

@app.post("/admin/provider/<int:pid>/<action>")
@login_required("admin")
def admin_provider(pid, action):
    if action == "verify":
        ex("UPDATE providers SET verified=1 WHERE provider_id=?", (pid,))
        flash("Provider verified.", "success")
    elif action == "reject":
        ex("DELETE FROM users WHERE user_id=?", (pid,))   # cascades to providers/bookings
        flash("Provider rejected and removed.", "success")
    return redirect(url_for("admin_dash"))

@app.post("/admin/user/<int:uid>/delete")
@login_required("admin")
def admin_delete_user(uid):
    if uid == g.user["user_id"]:
        flash("You can't delete yourself.", "error")
    else:
        ex("DELETE FROM users WHERE user_id=?", (uid,))
        flash("User deleted.", "success")
    return redirect(url_for("admin_dash"))

@app.route("/admin/document/<path:fname>")
@login_required("admin")
def admin_document(fname):
    return send_from_directory(UPLOADS, fname)

REPORTS = {
 "Top-rated providers (JOIN + ORDER BY)":
  """SELECT u.name AS provider, c.name AS category, p.avg_rating, p.review_count
     FROM providers p JOIN users u ON u.user_id=p.provider_id JOIN categories c ON c.category_id=p.category_id
     WHERE p.review_count > 0 ORDER BY p.avg_rating DESC, p.review_count DESC LIMIT 10""",
 "Bookings per category (GROUP BY)":
  """SELECT c.name AS category, COUNT(b.booking_id) AS total_bookings
     FROM categories c LEFT JOIN providers p ON p.category_id=c.category_id
     LEFT JOIN bookings b ON b.provider_id=p.provider_id GROUP BY c.category_id ORDER BY total_bookings DESC""",
 "Booking status summary (GROUP BY + HAVING)":
  """SELECT status, COUNT(*) AS n FROM bookings GROUP BY status HAVING COUNT(*) > 0 ORDER BY n DESC""",
 "Customers with no bookings (subquery / NOT EXISTS)":
  """SELECT u.name, u.email FROM users u WHERE u.role='customer'
     AND NOT EXISTS (SELECT 1 FROM bookings b WHERE b.customer_id=u.user_id)""",
 "Providers above average rate (nested query)":
  """SELECT u.name, p.hourly_rate FROM providers p JOIN users u ON u.user_id=p.provider_id
     WHERE p.hourly_rate > (SELECT AVG(hourly_rate) FROM providers) ORDER BY p.hourly_rate DESC""",
}

@app.route("/admin/reports")
@login_required("admin")
def admin_reports():
    results = []
    for title, sql in REPORTS.items():
        cur = db().execute(sql)
        results.append((title, " ".join(sql.split()), [d[0] for d in cur.description], cur.fetchall()))
    return render_template("admin_reports.html", results=results)

@app.errorhandler(403)
def forbidden(_): return render_template("error.html", code=403, msg="You don't have access to this page."), 403
@app.errorhandler(404)
def notfound(_): return render_template("error.html", code=404, msg="Page not found."), 404

init_db()
if __name__ == "__main__":
    app.run(debug=True, port=5000)
