
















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






6.4 kWh
