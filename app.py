















import os
import io
import csv
import re
import sqlite3
from contextlib import contextmanager
from functools import wraps

import numpy as np
from flask import (
    Flask, request, redirect, url_for, session,
    render_template_string, flash, make_response, abort
)
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.security import generate_password_hash, check_password_hash
from sklearn.ensemble import RandomForestRegressor
from markupsafe import Markup


# ==================================================
# CONFIGURATION
# ==================================================

app = Flask(__name__)

app.config.update(
    SECRET_KEY=os.environ.get(
        "SECRET_KEY", "local-development-only-change-before-deployment"
    ),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
    PERMANENT_SESSION_LIFETIME=1800
)

CSRFProtect(app)


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"],
    storage_uri="memory://"
)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "homepulse.db")


# ==================================================
# DATABASE
# ==================================================

@contextmanager
def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS appliances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            wattage REAL NOT NULL,
            hours REAL NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS budgets (
            user_id INTEGER PRIMARY KEY,
            amount REAL NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS devices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            status TEXT DEFAULT 'Simulated',
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS challenges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            completed INTEGER DEFAULT 0,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """)

        # Promote the configured administrator account if it already exists.
        admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        if admin_email:
            db.execute(
                "UPDATE users SET role='admin' WHERE email = ?",
                (admin_email,)
            )


init_db()


# ==================================================
# AUTHENTICATION
# ==================================================

def get_user():
    user_id = session.get("user_id")
    if not user_id:
        return None

    with get_db() as db:
        return db.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not get_user():
            flash("Please log in to continue.")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        user = get_user()
        if not user or user["role"] != "admin":
            abort(403)
        return function(*args, **kwargs)
    return wrapper


# ==================================================
# ENERGY AND AI
# ==================================================

def monthly_energy(user_id):
    with get_db() as db:
        appliances = db.execute(
            "SELECT * FROM appliances WHERE user_id = ?", (user_id,)
        ).fetchall()

    return sum(
        a["wattage"] * a["hours"] * 30 * a["quantity"] / 1000
        for a in appliances
    )


def predict_bill(kwh):
    # Demonstration training data. Replace with real historical readings
    # before presenting this as a validated household forecast.
    X = np.array([
        [50], [75], [100], [125], [150], [175], [200],
        [225], [250], [300], [350], [400], [450], [500]
    ])
    y = np.array([
        400, 600, 800, 1000, 1200, 1400, 1600,
        1800, 2000, 2400, 2800, 3200, 3600, 4000
    ])

    model = RandomForestRegressor(n_estimators=100, random_state=42)
    model.fit(X, y)
    return float(model.predict(np.array([[kwh]]))[0])


# ==================================================
# COMMON DESIGN
# ==================================================

BASE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }} | HomePulse</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root {
 --bg:#101b2d; --panel:#17283b; --green:#10b981;
 --blue:#38bdf8; --white:#f8fafc; --muted:#9aadc1;
 --border:rgba(255,255,255,.09);
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--white);
font-family:Arial,sans-serif}
header{background:#14243a;padding:18px 5%;display:flex;
justify-content:space-between;align-items:center;gap:15px;
flex-wrap:wrap;border-bottom:1px solid var(--border)}
.logo{font-size:24px;font-weight:bold;color:white;text-decoration:none}
.logo span{color:var(--green)}
nav{display:flex;gap:13px;flex-wrap:wrap}
nav a{color:var(--muted);font-size:13px;text-decoration:none}
nav a:hover{color:var(--green)}
main{max-width:1250px;margin:auto;padding:30px 5%}
h1{font-size:30px}
h2{font-size:20px}
p{color:var(--muted);line-height:1.6}
a{color:var(--green)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px}
.card{background:var(--panel);padding:22px;border-radius:15px;
border:1px solid var(--border);margin-bottom:18px;overflow-x:auto}
.metric{font-size:30px;font-weight:bold;margin:12px 0}
.green{color:var(--green)}
.blue{color:var(--blue)}
input,select,textarea{width:100%;padding:12px;margin:8px 0 15px;
background:#101b2d;border:1px solid var(--border);border-radius:8px;color:white}
label{color:var(--muted);font-size:13px}
button,.btn{display:inline-block;padding:11px 17px;border:0;
border-radius:8px;background:var(--green);color:#05251b;
font-weight:bold;cursor:pointer;text-decoration:none}
button.danger{background:#ef4444;color:white}
table{width:100%;border-collapse:collapse;min-width:500px}
td,th{text-align:left;padding:12px;border-bottom:1px solid var(--border)}
th{color:var(--green)}
.notice{padding:13px;border-radius:9px;background:#352e1a;margin:12px 0}
.small{font-size:12px;color:var(--muted)}
footer{text-align:center;padding:25px;color:var(--muted)}
@media(max-width:650px){
 main{padding:20px 4%}
 header{align-items:flex-start;flex-direction:column}
 h1{font-size:25px}
 .metric{font-size:25px}
}
</style>
</head>
<body>
<header>
<a class="logo" href="/">Home<span>Pulse</span> ⚡</a>
<nav>
{% if user %}
<a href="/dashboard">Dashboard</a>
<a href="/appliances">Appliances</a>
<a href="/calculator">Calculator</a>
<a href="/analytics">Analytics</a>
<a href="/predictions">AI</a>
<a href="/savings">Savings</a>
<a href="/alerts">Alerts</a>
<a href="/budget">Budget</a>
<a href="/challenges">Challenges</a>
<a href="/devices">IoT</a>
<a href="/comparison">Compare</a>
<a href="/reports">Reports</a>
<a href="/assistant">Assistant</a>
{% if user.role == 'admin' %}<a href="/admin">Admin</a>{% endif %}
<form method="post" action="/logout" style="margin:0">
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
<button type="submit">Logout</button>
</form>
{% else %}
<a href="/">Home</a><a href="/login">Login</a><a href="/register">Register</a>
{% endif %}
</nav>
</header>
<main>
{% with messages = get_flashed_messages() %}
{% for message in messages %}
<div class="notice">{{ message }}</div>
{% endfor %}
{% endwith %}
{{ content }}
</main>
<footer>HomePulse · Smart Home Energy Intelligence Platform</footer>
</body>
</html>
"""


def render_page(title, template, **data):
    user = get_user()
    content = render_template_string(template, user=user, **data)
    # The inner template has already been rendered with Jinja auto-escaping.
    # Mark it safe here so the resulting HTML is rendered, not shown as text.
    return render_template_string(
        BASE, title=title, user=user, content=Markup(content)
    )


# ==================================================
# HOME
# ==================================================

@app.route("/")
def home():
    return render_page("Home", """
    <div class="card" style="padding:40px">
    <p class="green">SMART ENERGY INTELLIGENCE</p>
    <h1 style="font-size:42px">Your Home.<br><span class="green">Your Energy.</span><br>Your Control.</h1>
    <p>Monitor electricity usage, understand your appliances and plan smarter energy savings.</p>
    <a class="btn" href="/register">Get Started</a>
    <a class="btn" style="background:#263b52;color:white" href="/login">Login</a>
    </div>
    <div class="grid">
    <div class="card"><h2>⚡ AI Predictions</h2><p>Explore estimated future electricity bills.</p></div>
    <div class="card"><h2>🏠 Appliances</h2><p>Manage household appliances and usage.</p></div>
    <div class="card"><h2>📊 Analytics</h2><p>View energy consumption charts.</p></div>
    <div class="card"><h2>🌱 Smart Savings</h2><p>Get practical energy-saving suggestions.</p></div>
    </div>
    """)


# ==================================================
# REGISTER AND LOGIN
# ==================================================

@app.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if (not name or len(name) > 80 or len(email) > 150
                or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
                or len(password) < 8 or len(password) > 128):
            flash("Enter a valid name, email and password of at least 8 characters.")
            return redirect(url_for("register"))

        admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        role = "admin" if admin_email and email == admin_email else "user"

        try:
            with get_db() as db:
                db.execute(
                    "INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                    (name, email, generate_password_hash(password), role)
                )
            flash("Account created. Please log in.")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("That email is already registered.")

    return render_page("Register", """
    <div class="card"><h1>Create Account</h1>
    <form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Name</label><input name="name" maxlength="80" required>
    <label>Email</label><input type="email" name="email" maxlength="150" required>
    <label>Password (minimum 8 characters)</label><input type="password" name="password" minlength="8" required>
    <button>Create Account</button>

6.4 kWh
    














    </form></div>
    """)


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with get_db() as db:
            user = db.execute(
                "SELECT * FROM users WHERE email=?", (email,)
            ).fetchone()

        if user and len(password) <= 128 and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = True
            return redirect(url_for("dashboard"))

        flash("Incorrect email or password.")

    return render_page("Login", """
    <div class="card"><h1>Welcome Back</h1>
    <form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Email</label><input type="email" name="email" required>
    <label>Password</label><input type="password" name="password" required>
    <button>Login</button>
    </form></div>
    """)


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have logged out.")
    return redirect(url_for("home"))


# ==================================================
# DASHBOARD
# ==================================================

@app.route("/dashboard")
@login_required
def dashboard():
    user = get_user()
    uid = user["id"]
    total = monthly_energy(uid)
    bill = total * 8
    prediction = predict_bill(total)

    with get_db() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM appliances WHERE user_id=?", (uid,)
        ).fetchone()[0]
        budget = db.execute(
            "SELECT amount FROM budgets WHERE user_id=?", (uid,)
        ).fetchone()

    budget_amount = budget["amount"] if budget else 0

    return render_page("Dashboard", """
    <h1>Welcome, {{ user.name }} 👋</h1>
    <p>Your estimated home energy overview.</p>
    <div class="grid">
    <div class="card"><p>Monthly usage</p><div class="metric green">{{ "%.1f"|format(total) }} kWh</div></div>
    <div class="card"><p>Estimated bill</p><div class="metric">₹{{ "%.0f"|format(bill) }}</div></div>
    <div class="card"><p>Model prediction</p><div class="metric blue">₹{{ "%.0f"|format(prediction) }}</div></div>
    <div class="card"><p>Appliances</p><div class="metric">{{ count }}</div></div>
    </div>
    <div class="grid">
    <div class="card"><h2>Energy overview</h2><canvas id="chart"></canvas></div>
    <div class="card"><h2>Smart tip</h2><p>Review appliances with long daily usage and switch off unused devices.</p><a class="btn" href="/savings">View savings</a></div>
    </div>
    <div class="card"><h2>Monthly budget</h2>
    <p>Saved budget: ₹{{ "%.0f"|format(budget_amount) if budget_amount else "Not set" }}</p>
    <a class="btn" href="/budget">Manage budget</a></div>
    <p class="small">The dashboard uses appliance-based estimates and an illustrative ₹8/kWh rate, not actual meter readings.</p>
    <script>
    new Chart(document.getElementById('chart'), {
      type:'doughnut',
      data:{labels:['Estimated use','Illustrative remainder'],
      datasets:[{data:[{{ total }},Math.max(0,300-{{ total }})],
      backgroundColor:['#10b981','#38bdf8']}]},
      options:{plugins:{legend:{labels:{color:'#f8fafc'}}}}
    });
    </script>
    """, total=total, bill=bill, prediction=prediction,
    count=count, budget_amount=budget_amount)


# ==================================================
# APPLIANCES
# ==================================================

@app.route("/appliances", methods=["GET", "POST"])
@login_required
def appliances():
    uid = session["user_id"]

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "Other").strip()
        allowed_categories = {"Cooling", "Kitchen", "Lighting", "Entertainment", "Other"}
        try:
            if category not in allowed_categories:
                raise ValueError
            watts = float(request.form.get("wattage", 0))
            hours = float(request.form.get("hours", 0))
            quantity = int(request.form.get("quantity", 1))

            if not name or len(name) > 80 or not 0 < watts <= 100000 or not 0 <= hours <= 24 or not 1 <= quantity <= 100:
                raise ValueError

            with get_db() as db:
                db.execute(
                    """INSERT INTO appliances(user_id,name,category,wattage,hours,quantity)
                    VALUES(?,?,?,?,?,?)""",
                    (uid, name, category, watts, hours, quantity)
                )
            flash("Appliance added.")
        except (ValueError, TypeError):
            flash("Please enter valid appliance information.")

        return redirect(url_for("appliances"))

    with get_db() as db:
        items = db.execute(
            "SELECT * FROM appliances WHERE user_id=? ORDER BY id DESC", (uid,)
        ).fetchall()

    return render_page("Appliances", """
    <h1>My Appliances</h1>
    <div class="card"><h2>Add Appliance</h2>
    <form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Appliance name</label><input name="name" maxlength="80" required>
    <label>Category</label>
    <select name="category">
    <option>Cooling</option><option>Kitchen</option><option>Lighting</option>
    <option>Entertainment</option><option>Other</option>
    </select>
    <label>Power in Watts</label><input type="number" name="wattage" min="1" max="100000" required>
    <label>Hours per day</label><input type="number" name="hours" min="0" max="24" step="0.5" required>
    <label>Quantity</label><input type="number" name="quantity" min="1" max="100" value="1" required>
    <button>Add Appliance</button>
    </form></div>
    <div class="card"><h2>Your appliances</h2>
    <table><tr><th>Name</th><th>Watts</th><th>Hours/day</th><th>Monthly kWh</th><th>Action</th></tr>
    {% for a in items %}
    <tr><td>{{ a.name }}</td><td>{{ a.wattage }}</td><td>{{ a.hours }}</td>
    <td>{{ "%.1f"|format(a.wattage*a.hours*30*a.quantity/1000) }}</td>
    <td><form method="post" action="/appliance/delete/{{ a.id }}">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <button class="danger">Delete</button></form></td></tr>
    {% else %}<tr><td colspan="5">No appliances added yet.</td></tr>{% endfor %}
    </table></div>
    """, items=items)


@app.route("/appliance/delete/<int:item_id>", methods=["POST"])
@login_required
def delete_appliance(item_id):
    with get_db() as db:
        db.execute(
            "DELETE FROM appliances WHERE id=? AND user_id=?",
            (item_id, session["user_id"])
        )
    flash("Appliance deleted.")
    return redirect(url_for("appliances"))


# ==================================================
# ELECTRICITY CALCULATOR
# ==================================================

@app.route("/calculator", methods=["GET", "POST"])
@login_required
def calculator():
    result = None

    if request.method == "POST":
        try:
            watts = float(request.form["watts"])
            hours = float(request.form["hours"])
            days = float(request.form["days"])
            rate = float(request.form["rate"])

            if not (0 < watts <= 100000 and 0 <= hours <= 24 and 1 <= days <= 366 and 0 <= rate <= 100000):
                raise ValueError

            units = watts * hours * days / 1000
            result = {"units": units, "cost": units * rate}
        except (ValueError, KeyError):
            flash("Enter valid calculator values.")

    return render_page("Calculator", """
    <div class="card"><h1>Electricity Calculator ⚡</h1>
    <form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Power in Watts</label><input type="number" name="watts" min="1" required>
    <label>Hours per day</label><input type="number" name="hours" min="0" max="24" step="0.5" required>
    <label>Days</label><input type="number" name="days" min="1" max="366" value="30" required>
    <label>Rate ₹ per kWh</label><input type="number" name="rate" min="0" step="0.01" value="8" required>
    <button>Calculate</button></form>
    {% if result %}<div class="notice"><h2>{{ "%.2f"|format(result.units) }} kWh</h2>
    Estimated cost: ₹{{ "%.2f"|format(result.cost) }}</div>{% endif %}
    <p class="small">Actual bills may include slab tariffs, fixed charges and taxes.</p>
    </div>
    """, result=result)


# ==================================================
# ANALYTICS
# ==================================================

@app.route("/analytics")
@login_required
def analytics():
    with get_db() as db:
        items = db.execute(
            "SELECT * FROM appliances WHERE user_id=?", (session["user_id"],)
        ).fetchall()

    labels = [a["name"] for a in items]
    values = [
        round(a["wattage"] * a["hours"] * 30 * a["quantity"] / 1000, 2)
        for a in items
    ]

    return render_page("Analytics", """
    <h1>Energy Analytics 📊</h1>
    <div class="card"><canvas id="chart"></canvas></div>
    <div class="card"><table><tr><th>Appliance</th><th>Monthly kWh</th></tr>
    {% for i in range(labels|length) %}
    <tr><td>{{ labels[i] }}</td><td>{{ values[i] }}</td></tr>
    {% else %}<tr><td colspan="2">Add appliances to view analytics.</td></tr>{% endfor %}
    </table></div>
    <script>
    new Chart(document.getElementById('chart'), {
      type:'bar',
      data:{labels:{{ labels|tojson }},datasets:[{
        label:'Monthly kWh',data:{{ values|tojson }},
        backgroundColor:'#10b981',borderRadius:7}]},
      options:{scales:{
        x:{ticks:{color:'#f8fafc'}},
        y:{beginAtZero:true,ticks:{color:'#f8fafc'}}
      }}
    });
    </script>
    """, labels=labels, values=values)


# ==================================================
# AI PREDICTIONS
# ==================================================

@app.route("/predictions")
@login_required
def predictions():
    total = monthly_energy(session["user_id"])
    prediction = predict_bill(total)

    return render_page("Predictions", """
    <h1>AI Energy Predictions 🤖</h1>
    <div class="grid">
    <div class="card"><p>Estimated monthly units</p><div class="metric green">{{ "%.1f"|format(total) }} kWh</div></div>
    <div class="card"><p>Model-estimated bill</p><div class="metric blue">₹{{ "%.0f"|format(prediction) }}</div></div>
    </div>
    <div class="card"><h2>Model information</h2>
    <p>This Random Forest model uses illustrative training data. It is a demonstration, not a validated forecast based on your actual past bills.</p></div>
    """, total=total, prediction=prediction)


# ==================================================
# SAVINGS RECOMMENDATIONS
# ==================================================

@app.route("/savings")
@login_required
def savings():
    with get_db() as db:
        items = db.execute(
            "SELECT * FROM appliances WHERE user_id=?", (session["user_id"],)
        ).fetchall()

    tips = []
    for a in items:
        if a["hours"] >= 8:
            tips.append(f"Review the daily usage of {a['name']}; it runs {a['hours']} hours per day.")
        if a["wattage"] >= 1000:
            tips.append(f"{a['name']} is high-wattage. Check whether its usage can be reduced.")

    if not tips:
        tips.append("Add appliances to receive recommendations based on your usage.")

    return render_page("Savings", """
    <h1>Smart Saving Recommendations 🌱</h1>
    {% for tip in tips %}<div class="card">💡 {{ tip }}</div>{% endfor %}
    <p class="small">Suggestions are based on the appliance information you entered.</p>
    """, tips=tips)


# ==================================================
# BUDGET PLANNER
# ==================================================

@app.route("/budget", methods=["GET", "POST"])
@login_required
def budget():
    uid = session["user_id"]

    if request.method == "POST":
        try:
            amount = float(request.form["amount"])
            if not 0 < amount <= 10000000:
                raise ValueError
            with get_db() as db:
                db.execute(
                    """INSERT INTO budgets(user_id,amount) VALUES(?,?)
                    ON CONFLICT(user_id) DO UPDATE SET amount=excluded.amount""",
                    (uid, amount)
                )
            flash("Budget saved.")
        except (ValueError, KeyError):
            flash("Enter a valid budget.")
        return redirect(url_for("budget"))

    with get_db() as db:
        record = db.execute(
            "SELECT amount FROM budgets WHERE user_id=?", (uid,)
        ).fetchone()

    amount = record["amount"] if record else 0
    estimated = monthly_energy(uid) * 8

    return render_page("Budget", """
    <h1>Electricity Budget Planner 💰</h1>
    <div class="card"><form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Monthly budget ₹</label>
    <input type="number" name="amount" min="1" value="{{ amount or '' }}" required>
    <button>Save Budget</button></form></div>
    <div class="grid">
    <div class="card"><p>Budget</p><div class="metric">₹{{ "%.0f"|format(amount) }}</div></div>
    <div class="card"><p>Estimated bill</p><div class="metric green">₹{{ "%.0f"|format(estimated) }}</div></div>
    </div>
    {% if amount and estimated > amount %}<div class="notice">Your estimate is above your budget.</div>
    {% elif amount %}<div class="card green">Your estimate is within your budget.</div>{% endif %}
    """, amount=amount, estimated=estimated)


# ==================================================
# ALERTS
# ==================================================

@app.route("/alerts")
@login_required
def alerts():
    total = monthly_energy(session["user_id"])

    with get_db() as db:
        budget = db.execute(
            "SELECT amount FROM budgets WHERE user_id=?", (session["user_id"],)
        ).fetchone()

    messages = []
    if total > 300:
        messages.append("Estimated monthly consumption is above 300 kWh.")
    if budget and total * 8 > budget["amount"]:
        messages.append("Estimated bill is above your saved budget.")
    if not messages:
        messages.append("No current budget or consumption alerts.")

    return render_page("Alerts", """
    <h1>Energy Alerts 🔔</h1>















    {% for message in messages %}<div class="card">{{ message }}</div>{% endfor %}
    <p class="small">These are calculated when the page is opened, not push notifications.</p>
    """, messages=messages)


# ==================================================
# CHALLENGES
# ==================================================

@app.route("/challenges", methods=["GET", "POST"])
@login_required
def challenges():
    uid = session["user_id"]

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if title and len(title) <= 100:
            with get_db() as db:
                db.execute(
                    "INSERT INTO challenges(user_id,title) VALUES(?,?)",
                    (uid, title)
                )
        return redirect(url_for("challenges"))

    with get_db() as db:
        items = db.execute(
            "SELECT * FROM challenges WHERE user_id=?", (uid,)
        ).fetchall()

    return render_page("Challenges", """
    <h1>Energy Challenges 🏆</h1>
    <div class="card"><form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Create a challenge</label>
    <input name="title" maxlength="100" required placeholder="Switch off unused lights">
    <button>Create</button></form></div>
    <div class="card">{% for item in items %}
    <p>{{ item.title }} — {% if item.completed %}<span class="green">Completed</span>
    {% else %}<form method="post" action="/challenge/complete/{{ item.id }}">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <button>Mark Complete</button></form>{% endif %}</p>
    {% else %}<p>No challenges yet.</p>{% endfor %}</div>
    """, items=items)


@app.route("/challenge/complete/<int:item_id>", methods=["POST"])
@login_required
def complete_challenge(item_id):
    with get_db() as db:
        db.execute(
            "UPDATE challenges SET completed=1 WHERE id=? AND user_id=?",
            (item_id, session["user_id"])
        )
    return redirect(url_for("challenges"))


# ==================================================
# SIMULATED IOT DEVICES
# ==================================================

@app.route("/devices", methods=["GET", "POST"])
@login_required
def devices():
    uid = session["user_id"]

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name and len(name) <= 80:
            with get_db() as db:
                db.execute(
                    "INSERT INTO devices(user_id,name) VALUES(?,?)",
                    (uid, name)
                )
        return redirect(url_for("devices"))

    with get_db() as db:
        items = db.execute(
            "SELECT * FROM devices WHERE user_id=?", (uid,)
        ).fetchall()

    return render_page("Devices", """
    <h1>Smart Meter & IoT Devices 📡</h1>
    <div class="card"><form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Device name</label><input name="name" maxlength="80" required>
    <button>Add Simulated Device</button></form></div>
    <div class="card"><h2>Registered devices</h2>
    {% for item in items %}<p>{{ item.name }} <span class="green">{{ item.status }}</span></p>
    {% else %}<p>No devices registered.</p>{% endfor %}
    <p class="small">These are simulated device records, not live hardware connections.</p>
    </div>
    """, items=items)


# ==================================================
# RULE-BASED ENERGY ASSISTANT
# ==================================================

@app.route("/assistant", methods=["GET", "POST"])
@login_required
def assistant():
    answer = None

    if request.method == "POST":
        question = request.form.get("question", "").strip().lower()
        if not question or len(question) > 500:
            flash("Please enter a question up to 500 characters.")
            return redirect(url_for("assistant"))
        total = monthly_energy(session["user_id"])
        bill = total * 8

        if any(word in question for word in ["bill", "cost", "price"]):
            answer = f"Your estimated monthly bill is ₹{bill:.2f}, using the illustrative rate of ₹8 per unit."
        elif any(word in question for word in ["usage", "energy", "units", "consumption"]):
            answer = f"Your estimated monthly appliance consumption is {total:.2f} kWh."
        elif any(word in question for word in ["save", "saving", "reduce"]):
            answer = "Reduce unnecessary appliance operating hours, use LED lights and switch off unused devices."
        elif "ac" in question:
            answer = "Keep doors and windows closed while cooling, clean AC filters regularly and use an efficient temperature setting."
        else:
            answer = "Ask me about your electricity bill, energy usage or saving electricity."

    return render_page("Assistant", """
    <h1>HomePulse Energy Assistant 🤖</h1>
    <div class="card"><form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Your question</label>
    <textarea name="question" rows="3" required placeholder="How can I save electricity?"></textarea>
    <button>Ask</button></form>
    {% if answer %}<div class="notice"><strong>HomePulse:</strong> {{ answer }}</div>{% endif %}
    <p class="small">This is a rule-based assistant. A generative AI API can be connected later.</p>
    </div>
    """, answer=answer)


# ==================================================
# APPLIANCE COMPARISON
# ==================================================

@app.route("/comparison")
@login_required
def comparison():
    with get_db() as db:
        items = db.execute(
            "SELECT * FROM appliances WHERE user_id=?", (session["user_id"],)
        ).fetchall()

    return render_page("Comparison", """
    <h1>Appliance Comparison</h1>
    <div class="card"><table>
    <tr><th>Appliance</th><th>Power</th><th>Hours/day</th><th>Monthly units</th></tr>
    {% for a in items %}
    <tr><td>{{ a.name }}</td><td>{{ a.wattage }} W</td><td>{{ a.hours }}</td>
    <td>{{ "%.2f"|format(a.wattage*a.hours*30*a.quantity/1000) }}</td></tr>
    {% else %}<tr><td colspan="4">Add appliances to compare them.</td></tr>{% endfor %}
    </table></div>
    """, items=items)


# ==================================================
# REPORTS
# ==================================================

@app.route("/reports")
@login_required
def reports():
    return render_page("Reports", """
    <h1>Energy Reports 📄</h1>
    <div class="card"><p>Download your appliance consumption report.</p>
    <a class="btn" href="/reports/download">Download CSV Report</a></div>
    """)


@app.route("/reports/download")
@login_required
def download_report():
    with get_db() as db:
        items = db.execute(
            "SELECT * FROM appliances WHERE user_id=?",
            (session["user_id"],)
        ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Appliance", "Category", "Watts", "Hours/day", "Quantity", "Monthly kWh"])

    for a in items:
        safe_name = a["name"]
        safe_category = a["category"]
        if safe_name.startswith(("=", "+", "-", "@")):
            safe_name = "'" + safe_name
        if safe_category.startswith(("=", "+", "-", "@")):
            safe_category = "'" + safe_category
        writer.writerow([
            safe_name, safe_category, a["wattage"], a["hours"],
            a["quantity"],
            round(a["wattage"] * a["hours"] * 30 * a["quantity"] / 1000, 2)
        ])

    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=homepulse_report.csv"
    return response


# ==================================================
# ADMIN
# ==================================================

@app.route("/admin")
@login_required
@admin_required
def admin():
    with get_db() as db:
        users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        appliances = db.execute("SELECT COUNT(*) FROM appliances").fetchone()[0]
        devices = db.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
        accounts = db.execute(
            "SELECT name,email,role,created_at FROM users ORDER BY id DESC"
        ).fetchall()

    return render_page("Admin", """
    <h1>HomePulse Admin Dashboard</h1>
    <div class="grid">
    <div class="card"><p>Total users</p><div class="metric green">{{ users }}</div></div>
    <div class="card"><p>Total appliances</p><div class="metric">{{ appliances }}</div></div>
    <div class="card"><p>Simulated devices</p><div class="metric blue">{{ devices }}</div></div>
    </div>
    <div class="card"><h2>Accounts</h2><table>
    <tr><th>Name</th><th>Email</th><th>Role</th><th>Created</th></tr>
    {% for a in accounts %}
    <tr><td>{{ a.name }}</td><td>{{ a.email }}</td><td>{{ a.role }}</td><td>{{ a.created_at }}</td></tr>
    {% endfor %}</table></div>
    """, users=users, appliances=appliances, devices=devices, accounts=accounts)


# ==================================================
# HEALTH AND ERROR PAGES
# ==================================================

@app.route("/health")
def health():
    return {"status": "HomePulse is running"}


@app.errorhandler(400)
def bad_request(error):
    return render_page("Bad Request", """
    <div class="card"><h1>400 - Bad request</h1>
    <p>Your request could not be processed. Refresh the page and try again.</p>
    <a class="btn" href="/">Return Home</a></div>
    """), 400


@app.errorhandler(403)
def forbidden(error):
    return render_page("Access Denied", """
    <div class="card"><h1>403 - Access denied</h1>
    <p>You do not have permission to access this page.</p>
    <a class="btn" href="/dashboard">Dashboard</a></div>
    """), 403


@app.errorhandler(404)
def not_found(error):
    return render_page("Not Found", """
    <div class="card"><h1>404 - Page not found</h1>
    <a class="btn" href="/">Return Home</a></div>
    """), 404


@app.errorhandler(429)
def too_many_requests(error):
    return render_page("Slow Down", """
    <div class="card"><h1>Too many requests</h1>
    <p>Please wait before trying again.</p></div>
    """), 429


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")
