
import os
import io
import csv
import re
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, send_file, jsonify, make_response
)
from flask_wtf import FlaskForm, CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from wtforms import (
    StringField, PasswordField, DecimalField, IntegerField,
    SelectField, TextAreaField, SubmitField
)
from wtforms.validators import (
    DataRequired, Length, NumberRange, EqualTo, Regexp
)
from werkzeug.security import generate_password_hash, check_password_hash

from config import Config
from database import get_db, init_db
from energy import (
    calculate_appliance_energy,
    calculate_bill,
    get_monthly_energy,
    get_appliance_energy,
    predict_monthly_bill,
    get_saving_recommendations,
    DEFAULT_ELECTRICITY_RATE
)

# --------------------------------------------------
# APPLICATION CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)
app.config.from_object(Config)

csrf = CSRFProtect(app)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"]
)

# Create database tables without deleting existing data.
init_db()


# --------------------------------------------------
# FORMS
# --------------------------------------------------

class RegisterForm(FlaskForm):
    name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=100)]
    )
    email = StringField(
        "Email Address",
        validators=[DataRequired(), Length(max=120)]
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=8, max=128)]
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match.")
        ]
    )
    submit = SubmitField("Create Account")


class LoginForm(FlaskForm):
    email = StringField(
        "Email Address",
        validators=[DataRequired(), Length(max=120)]
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired()]
    )
    submit = SubmitField("Login")


class ApplianceForm(FlaskForm):
    name = StringField(
        "Appliance Name",
        validators=[DataRequired(), Length(max=100)]
    )
    category = SelectField(
        "Category",
        choices=[
            ("Cooling", "Cooling"),
            ("Lighting", "Lighting"),
            ("Kitchen", "Kitchen"),
            ("Entertainment", "Entertainment"),
            ("Laundry", "Laundry"),
            ("Other", "Other")
        ],
        validators=[DataRequired()]
    )
    wattage = DecimalField(
        "Power Consumption (Watts)",
        validators=[DataRequired(), NumberRange(min=1, max=100000)]
    )
    hours = DecimalField(
        "Daily Usage (Hours)",
        validators=[DataRequired(), NumberRange(min=0, max=24)]
    )
    quantity = IntegerField(
        "Quantity",
        default=1,
        validators=[DataRequired(), NumberRange(min=1, max=100)]
    )
    submit = SubmitField("Add Appliance")


class CalculatorForm(FlaskForm):
    wattage = DecimalField(
        "Power Consumption (Watts)",
        validators=[DataRequired(), NumberRange(min=1, max=100000)]
    )
    hours = DecimalField(
        "Daily Usage (Hours)",
        validators=[DataRequired(), NumberRange(min=0, max=24)]
    )
    days = IntegerField(
        "Number of Days",
        default=30,
        validators=[DataRequired(), NumberRange(min=1, max=365)]
    )
    quantity = IntegerField(
        "Quantity",
        default=1,
        validators=[DataRequired(), NumberRange(min=1, max=100)]
    )
    rate = DecimalField(
        "Electricity Rate (₹ per unit)",
        default=8,
        validators=[DataRequired(), NumberRange(min=0, max=1000)]
    )
    submit = SubmitField("Calculate")


class PredictionForm(FlaskForm):
    units = DecimalField(
        "Expected Monthly Units (kWh)",
        validators=[DataRequired(), NumberRange(min=0, max=100000)]
    )
    submit = SubmitField("Predict My Bill")


class BudgetForm(FlaskForm):
    amount = DecimalField(
        "Monthly Electricity Budget (₹)",
        validators=[DataRequired(), NumberRange(min=1, max=10000000)]
    )
    submit = SubmitField("Save Budget")


class DeviceForm(FlaskForm):
    name = StringField(
        "Device Name",
        validators=[DataRequired(), Length(max=100)]
    )
    submit = SubmitField("Add Device")


class AssistantForm(FlaskForm):
    question = TextAreaField(
        "Your Question",
        validators=[DataRequired(), Length(max=1000)]
    )
    submit = SubmitField("Ask Assistant")


# --------------------------------------------------
# COMMON HELPERS
# --------------------------------------------------

def valid_email(email):
    return bool(
        re.fullmatch(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
            email or ""
        )
    )


def get_current_user():
    user_id = session.get("user_id")

    if not user_id:
        return None

    with get_db() as db:
        return db.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()



def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()

        # Reject missing or invalid user sessions
        if user is None:
            session.clear()
            flash("Your session expired. Please log in again.", "warning")
            return redirect(url_for("login"))

        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        user = get_current_user()

        if not user or user["role"] != "admin":
            flash("Administrator access is required.", "danger")
            return redirect(url_for("dashboard"))

        return view(*args, **kwargs)
    return wrapped


def get_user_budget(user_id):
    with get_db() as db:
        row = db.execute(
            "SELECT amount FROM budgets WHERE user_id = ?",
            (user_id,)
        ).fetchone()

    return float(row["amount"]) if row else 0.0


def seed_challenges(user_id):
    default_challenges = [
        "Switch off unused lights for seven days",
        "Reduce AC usage this week",
        "Unplug unused chargers",
        "Use natural daylight whenever possible"
    ]

    with get_db() as db:
        for title in default_challenges:
            db.execute(
                """
                INSERT INTO challenges (user_id, title, completed)
                SELECT ?, ?, 0
                WHERE NOT EXISTS (
                    SELECT 1 FROM challenges
                    WHERE user_id = ? AND title = ?
                )
                """,
                (user_id, title, user_id, title)
            )
        db.commit()


def get_assistant_answer(question, user_id):
    text = question.lower()

    appliances = get_appliance_energy(user_id)
    total_units = get_monthly_energy(user_id)
    bill = calculate_bill(total_units)

    if any(word in text for word in ["bill", "cost", "price", "money"]):
        return (
            f"Your estimated monthly electricity consumption is "
            f"{total_units} kWh. At the illustrative rate of ₹8 per unit, "
            f"your estimated bill is ₹{bill}. You can reduce costs by "
            f"using high-consumption appliances more efficiently."
        )

    if any(word in text for word in ["ac", "air conditioner", "cooling"]):
        return (
            "Set your AC around 24–26°C, clean its filters regularly, "
            "keep doors and windows closed, and switch it off when "
            "you do not need it."
        )

    if any(word in text for word in ["which", "highest", "more", "appliance"]):
        if appliances:
            highest = max(appliances, key=lambda item: item["units"])
            return (
                f"Among your registered appliances, {highest['name']} "
                f"has the highest estimated monthly consumption at "
                f"{highest['units']} kWh."
            )
        return "Add your appliances first so I can compare their consumption."

    if any(word in text for word in ["save", "reduce", "electricity", "energy"]):
        return (
            "Switch off unused lights and fans, unplug chargers, use "
            "LED bulbs, reduce unnecessary AC usage, and choose "
            "energy-efficient appliances."
        )

    return (
        "I can help with electricity bills, appliance consumption, "
        "AC usage, and energy-saving tips. Try asking one of these questions."
    )


# --------------------------------------------------
# TEMPLATE CONTEXT
# --------------------------------------------------

@app.context_processor
def inject_common_values():
    return {
        "current_user": get_current_user(),
        "current_year": datetime.now().year
    }


# --------------------------------------------------
# SECURITY HEADERS
# --------------------------------------------------

@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    response.headers["Cache-Control"] = "no-store"
    return response


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("home.html")


# --------------------------------------------------
# REGISTRATION
# --------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour")
def register():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    form = RegisterForm()

    if form.validate_on_submit():
        name = form.name.data.strip()
        email = form.email.data.strip().lower()

        if not valid_email(email):
            flash("Please enter a valid email address.", "danger")
            return render_template("register.html", form=form)

        with get_db() as db:
            existing = db.execute(
                "SELECT id FROM users WHERE email = ?",
                (email,)
            ).fetchone()

            if existing:
                flash("An account with this email already exists.", "danger")
                return render_template("register.html", form=form)

            role = (
                "admin"
                if app.config.get("ADMIN_EMAIL")
                and email == app.config["ADMIN_EMAIL"]
                else "user"
            )

            cursor = db.execute(
                """
                INSERT INTO users (name, email, password, role)
                VALUES (?, ?, ?, ?)
                """,
                (
                    name,
                    email,
                    generate_password_hash(form.password.data),
                    role
                )
            )
            user_id = cursor.lastrowid
            db.commit()

        seed_challenges(user_id)

        flash("Account created successfully. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html", form=form)


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    form = LoginForm()

    if form.validate_on_submit():
        email = form.email.data.strip().lower()

        with get_db() as db:
            user = db.execute(
                "SELECT * FROM users WHERE email = ?",
                (email,)
            ).fetchone()

        if user and check_password_hash(user["password"], form.password.data):
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = True

            seed_challenges(user["id"])

            flash("Welcome back to HomePulse!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html", form=form)


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))


# --------------------------------------------------
# MAIN DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    user = get_current_user()
    total_units = get_monthly_energy(user["id"])
    estimated_bill = calculate_bill(total_units)

    with get_db() as db:
        appliance_count = db.execute(
            "SELECT COUNT(*) AS total FROM appliances WHERE user_id = ?",
            (user["id"],)
        ).fetchone()["total"]

    return render_template(
        "dashboard.html",
        user=user,
        total_units=total_units,
        estimated_bill=estimated_bill,
        appliance_count=appliance_count
    )


# --------------------------------------------------
# APPLIANCE MANAGEMENT
# --------------------------------------------------

@app.route("/appliances", methods=["GET", "POST"])
@login_required
def appliances():
    user = get_current_user()
    form = ApplianceForm()

    if form.validate_on_submit():
        with get_db() as db:
            db.execute(
                """
                INSERT INTO appliances
                (user_id, name, category, wattage, hours, quantity)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    user["id"],
                    form.name.data.strip(),
                    form.category.data,
                    float(form.wattage.data),
                    float(form.hours.data),
                    form.quantity.data
                )
            )
            db.commit()

        flash("Appliance added successfully.", "success")
        return redirect(url_for("appliances"))

    with get_db() as db:
        rows = db.execute(
            """
            SELECT * FROM appliances
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user["id"],)
        ).fetchall()

    appliance_list = []

    for row in rows:
        item = dict(row)
        item["monthly_units"] = round(
            calculate_appliance_energy(
                item["wattage"], item["hours"], 30, item["quantity"]
            ),
            2
        )
        appliance_list.append(item)

    return render_template(
        "appliances.html",
        form=form,
        appliances=appliance_list
    )


@app.route("/appliances/delete/<int:appliance_id>", methods=["POST"])
@login_required
def delete_appliance(appliance_id):
    with get_db() as db:
        db.execute(
            "DELETE FROM appliances WHERE id = ? AND user_id = ?",
            (appliance_id, session["user_id"])
        )
        db.commit()

    flash("Appliance deleted if it belonged to your account.", "info")
    return redirect(url_for("appliances"))


# --------------------------------------------------
# ELECTRICITY CALCULATOR
# --------------------------------------------------

@app.route("/calculator", methods=["GET", "POST"])
@login_required
def calculator():
    form = CalculatorForm()
    result = None

    if form.validate_on_submit():
        units = calculate_appliance_energy(
            form.wattage.data,
            form.hours.data,
            form.days.data,
            form.quantity.data
        )

        bill = calculate_bill(units, form.rate.data)

        result = {
            "units": round(units, 2),
            "bill": bill
        }

    return render_template(
        "calculator.html",
        form=form,
        result=result
    )


# --------------------------------------------------
# ANALYTICS DASHBOARD
# --------------------------------------------------

@app.route("/analytics")
@login_required
def analytics():
    user_id = session["user_id"]
    appliance_details = get_appliance_energy(user_id)

    total_units = get_monthly_energy(user_id)
    total_bill = calculate_bill(total_units)
    appliance_count = len(appliance_details)

    appliance_chart = {
        "labels": [item["name"] for item in appliance_details],
        "values": [item["units"] for item in appliance_details]
    }

    consumption_chart = {
        "labels": ["Monthly Consumption"],
        "values": [total_units]
    }

    bill_chart = {
        "labels": ["Estimated Monthly Bill"],
        "values": [total_bill]
    }

    return render_template(
        "analytics.html",
        total_units=total_units,
        total_bill=total_bill,
        appliance_count=appliance_count,
        appliance_chart=appliance_chart,
        consumption_chart=consumption_chart,
        bill_chart=bill_chart,
        appliance_details=appliance_details
    )


# --------------------------------------------------
# AI BILL PREDICTION
# --------------------------------------------------

@app.route("/predictions", methods=["GET", "POST"])
@login_required
def predictions():
    form = PredictionForm()
    prediction = None

    if form.validate_on_submit():
        prediction = predict_monthly_bill(form.units.data)

    return render_template(
        "predictions.html",
        form=form,
        prediction=prediction
    )


# --------------------------------------------------
# SMART SAVING RECOMMENDATIONS
# --------------------------------------------------

@app.route("/savings")
@login_required
def savings():
    user_id = session["user_id"]
    total_units = get_monthly_energy(user_id)
    estimated_bill = calculate_bill(total_units)

    recommendations = get_saving_recommendations(user_id)

    return render_template(
        "savings.html",
        recommendations=recommendations,
        total_units=total_units,
        estimated_bill=estimated_bill
    )


# --------------------------------------------------
# ELECTRICITY BUDGET PLANNER
# --------------------------------------------------

@app.route("/budget", methods=["GET", "POST"])
@login_required
def budget():
    user_id = session["user_id"]
    form = BudgetForm()

    if form.validate_on_submit():
        with get_db() as db:
            db.execute(
                """
                INSERT INTO budgets (user_id, amount)
                VALUES (?, ?)
                ON CONFLICT(user_id)
                DO UPDATE SET amount = excluded.amount
                """,
                (user_id, float(form.amount.data))
            )
            db.commit()

        flash("Your monthly budget has been saved.", "success")
        return redirect(url_for("budget"))

    budget_amount = get_user_budget(user_id)
    total_units = get_monthly_energy(user_id)
    estimated_bill = calculate_bill(total_units)
    remaining_budget = round(budget_amount - estimated_bill, 2)

    return render_template(
        "budget.html",
        form=form,
        budget_amount=budget_amount,
        estimated_bill=estimated_bill,
        remaining_budget=remaining_budget
    )


# --------------------------------------------------
# ENERGY ALERTS
# --------------------------------------------------

@app.route("/alerts")
@login_required
def alerts():
    user_id = session["user_id"]
    total_units = get_monthly_energy(user_id)
    estimated_bill = calculate_bill(total_units)
    budget_amount = get_user_budget(user_id)

    alert_list = []

    if total_units > 300:
        alert_list.append({
            "type": "warning",
            "title": "High Electricity Consumption",
            "message": (
                f"Your estimated monthly consumption is {total_units} kWh. "
                "Review your appliance usage."
            ),
            "time": "Based on current registered appliance data"
        })

    if budget_amount > 0 and estimated_bill > budget_amount:
        alert_list.append({
            "type": "danger",
            "title": "Budget Exceeded",
            "message": (
                f"Your estimated bill of ₹{estimated_bill} is above "
                f"your budget of ₹{budget_amount}."
            ),
            "time": "Based on current estimated bill"
        })

    if not alert_list:
        alert_list.append({
            "type": "success",
            "title": "Everything Looks Good",
            "message": "No high-consumption or budget alerts were detected.",
            "time": "Based on current registered appliance data"
        })

    return render_template("alerts.html", alerts=alert_list)


# --------------------------------------------------
# ENERGY CHALLENGES
# --------------------------------------------------

@app.route("/challenges")
@login_required
def challenges():
    user_id = session["user_id"]
    seed_challenges(user_id)

    with get_db() as db:
        challenge_list = db.execute(
            """
            SELECT * FROM challenges
            WHERE user_id = ?
            ORDER BY id
            """,
            (user_id,)
        ).fetchall()

    return render_template(
        "challenges.html",
        challenges=challenge_list
    )


@app.route(
    "/challenges/complete/<int:challenge_id>",
    methods=["POST"]
)
@login_required
def complete_challenge(challenge_id):
    with get_db() as db:
        db.execute(
            """
            UPDATE challenges
            SET completed = 1
            WHERE id = ? AND user_id = ?
            """,
            (challenge_id, session["user_id"])
        )
        db.commit()

    flash("Challenge marked as completed!", "success")
    return redirect(url_for("challenges"))


# --------------------------------------------------
# SIMULATED SMART DEVICES
# --------------------------------------------------

@app.route("/devices", methods=["GET", "POST"])
@login_required
def devices():
    user_id = session["user_id"]
    form = DeviceForm()

    if form.validate_on_submit():
        with get_db() as db:
            db.execute(
                """
                INSERT INTO devices (user_id, name, status)
                VALUES (?, ?, ?)
                """,
                (user_id, form.name.data.strip(), "Simulated")
            )
            db.commit()

        flash("Simulated device added successfully.", "success")
        return redirect(url_for("devices"))

    with get_db() as db:
        device_list = db.execute(
            """
            SELECT * FROM devices
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user_id,)
        ).fetchall()

    return render_template(
        "devices.html",
        form=form,
        devices=device_list
    )


# --------------------------------------------------
# ENERGY ASSISTANT
# --------------------------------------------------

@app.route("/assistant", methods=["GET", "POST"])
@login_required
def assistant():
    form = AssistantForm()
    answer = None

    if form.validate_on_submit():
        answer = get_assistant_answer(
            form.question.data,
            session["user_id"]
        )

    return render_template(
        "assistant.html",
        form=form,
        answer=answer
    )


# --------------------------------------------------
# APPLIANCE COMPARISON
# --------------------------------------------------

@app.route("/comparison")
@login_required
def comparison():
    user_id = session["user_id"]

    with get_db() as db:
        rows = db.execute(
            """
            SELECT id, name, category, wattage, hours, quantity
            FROM appliances
            WHERE user_id = ?
            ORDER BY name
            """,
            (user_id,)
        ).fetchall()

    appliances_list = []

    for row in rows:
        units = calculate_appliance_energy(
            row["wattage"],
            row["hours"],
            30,
            row["quantity"]
        )

        appliances_list.append({
            "name": row["name"],
            "category": row["category"],
            "wattage": row["wattage"],
            "hours": row["hours"],
            "monthly_units": round(units, 2),
            "monthly_cost": calculate_bill(units)
        })

    return render_template(
        "comparison.html",
        appliances=appliances_list
    )

def get_user_appliance_rows(user_id):
    with get_db() as db:
        return db.execute(
            """
            SELECT id, wattage, hours
            FROM appliances
            WHERE user_id = ?
            """,
            (user_id,)
        ).fetchall()


# --------------------------------------------------
# DOWNLOADABLE REPORTS
# --------------------------------------------------

@app.route("/reports")
@login_required
def reports():
    return render_template("reports.html")


@app.route("/export/csv")
@login_required
def export_csv():
    user_id = session["user_id"]
    appliances_data = get_appliance_energy(user_id)

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Appliance",
        "Category",
        "Monthly Consumption (kWh)",
        "Estimated Monthly Cost (INR)"
    ])

    for item in appliances_data:
        writer.writerow([
            item["name"],
            item["category"],
            item["units"],
            item["cost"]
        ])

    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = (
        "attachment; filename=homepulse_energy_report.csv"
    )
    return response


@app.route("/export/pdf")
@login_required
def export_pdf():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    )
    from reportlab.lib.styles import getSampleStyleSheet

    user_id = session["user_id"]
    appliances_data = get_appliance_energy(user_id)
    total_units = get_monthly_energy(user_id)
    total_bill = calculate_bill(total_units)

    buffer = io.BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()

    content = [
        Paragraph("HomePulse Energy Report", styles["Title"]),
        Spacer(1, 15),
        Paragraph(
            f"Generated: {datetime.now().strftime('%d-%m-%Y %H:%M')}",
            styles["Normal"]
        ),
        Spacer(1, 15),
        Paragraph(
            f"Monthly Consumption: {total_units} kWh",
            styles["Heading2"]
        ),
        Paragraph(
            f"Estimated Monthly Bill: Rs. {total_bill}",
            styles["Heading2"]
        ),
        Spacer(1, 20)
    ]

    table_data = [[
        "Appliance", "Category", "Monthly Units", "Estimated Cost"
    ]]

    for item in appliances_data:
        table_data.append([
            item["name"],
            item["category"],
            str(item["units"]),
            "Rs. " + str(item["cost"])
        ])

    table = Table(table_data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17283B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    content.append(table)
    content.append(Spacer(1, 15))
    content.append(
        Paragraph(
            "Electricity costs are estimates using an illustrative "
            "rate of Rs. 8 per unit.",
            styles["Italic"]
        )
    )

    document.build(content)
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="homepulse_energy_report.pdf",
        mimetype="application/pdf"
    )


# --------------------------------------------------
# ADMIN DASHBOARD
# --------------------------------------------------

@app.route("/admin")
@admin_required
def admin():
    with get_db() as db:
        stats = {
            "users": db.execute(
                "SELECT COUNT(*) AS total FROM users"
            ).fetchone()["total"],
            "appliances": db.execute(
                "SELECT COUNT(*) AS total FROM appliances"
            ).fetchone()["total"],
            "devices": db.execute(
                "SELECT COUNT(*) AS total FROM devices"
            ).fetchone()["total"],
            "challenges": db.execute(
                "SELECT COUNT(*) AS total FROM challenges"
            ).fetchone()["total"]
        }

        users = db.execute(
            """
            SELECT id, name, email, role, created_at
            FROM users
            ORDER BY id DESC
            """
        ).fetchall()

    return render_template(
        "admin.html",
        stats=stats,
        users=users
    )


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.route("/health")
def health():
    try:
        with get_db() as db:
            db.execute("SELECT 1").fetchone()

        return jsonify({
            "status": "healthy",
            "application": "HomePulse",
            "database": "connected"
        }), 200

    except Exception:
        app.logger.exception("Health check failed")
        return jsonify({
            "status": "unhealthy",
            "application": "HomePulse",
            "database": "error"
        }), 500


# --------------------------------------------------
# ERROR HANDLERS
# --------------------------------------------------

@app.errorhandler(404)
def page_not_found(error):
    return (
        "<h1>404 - Page Not Found</h1>"
        "<p>The requested HomePulse page does not exist.</p>"
        '<a href="/">Return Home</a>',
        404
    )


@app.errorhandler(500)
def internal_server_error(error):
    app.logger.exception("Internal server error")
    return (
        "<h1>500 - Server Error</h1>"
        "<p>Something went wrong. Please try again later.</p>"
        '<a href="/">Return Home</a>',
        500
    )


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=False)
