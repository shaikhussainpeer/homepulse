
from database import get_db

import numpy as np
from sklearn.ensemble import RandomForestRegressor


# Illustrative electricity rate
DEFAULT_ELECTRICITY_RATE = 8.0


def calculate_appliance_energy(wattage, hours, days=30, quantity=1):
    """Calculate electricity consumption in kWh."""

    wattage = max(float(wattage), 0)
    hours = max(float(hours), 0)
    days = max(int(days), 0)
    quantity = max(int(quantity), 0)

    return (wattage * hours * days * quantity) / 1000


def calculate_bill(units, rate=DEFAULT_ELECTRICITY_RATE):
    """Calculate estimated electricity bill."""

    units = max(float(units), 0)
    rate = max(float(rate), 0)

    return round(units * rate, 2)


def get_monthly_energy(user_id):
    """Calculate monthly energy consumption for a user's appliances."""

    with get_db() as db:
        appliances = db.execute(
            """
            SELECT wattage, hours, quantity
            FROM appliances
            WHERE user_id = ?
            """,
            (user_id,)
        ).fetchall()

    total_units = 0

    for appliance in appliances:
        total_units += calculate_appliance_energy(
            appliance["wattage"],
            appliance["hours"],
            30,
            appliance["quantity"]
        )

    return round(total_units, 2)


def get_appliance_energy(user_id):
    """Return individual appliance energy consumption."""

    with get_db() as db:
        appliances = db.execute(
            """
            SELECT id, name, category, wattage, hours, quantity
            FROM appliances
            WHERE user_id = ?
            ORDER BY name
            """,
            (user_id,)
        ).fetchall()

    results = []

    for appliance in appliances:
        units = calculate_appliance_energy(
            appliance["wattage"],
            appliance["hours"],
            30,
            appliance["quantity"]
        )

        results.append({
            "id": appliance["id"],
            "name": appliance["name"],
            "category": appliance["category"],
            "units": round(units, 2),
            "cost": calculate_bill(units)
        })

    return results


def predict_monthly_bill(units):
    """
    Estimate an electricity bill using a Random Forest model.
    Training values are illustrative demonstration data.
    """

    training_units = np.array([
        [50], [75], [100], [125], [150],
        [175], [200], [225], [250], [275],
        [300], [325], [350], [375], [400],
        [425], [450], [475], [500]
    ])

    training_bills = np.array([
        400, 600, 800, 1000, 1200,
        1400, 1600, 1800, 2000, 2200,
        2400, 2600, 2800, 3000, 3200,
        3400, 3600, 3800, 4000
    ])

    model = RandomForestRegressor(
        n_estimators=100,
        random_state=42
    )

    model.fit(training_units, training_bills)

    units = max(float(units), 0)

    prediction = model.predict(
        np.array([[units]])
    )[0]

    return round(float(prediction), 2)


def get_saving_recommendations(user_id):
    """Generate simple energy-saving recommendations."""

    appliances = get_appliance_energy(user_id)

    recommendations = []

    for appliance in appliances:

        if appliance["units"] >= 100:
            recommendations.append({
                "title": f"Reduce usage of {appliance['name']}",
                "description": (
                    f"This appliance consumes "
                    f"{appliance['units']} kWh per month. "
                    "Try reducing its daily usage."
                )
            })

        if appliance["units"] >= 200:
            recommendations.append({
                "title": f"Check {appliance['name']} efficiency",
                "description": (
                    "Consider using an energy-efficient model "
                    "or checking its maintenance."
                )
            })

    if not recommendations:
        recommendations.append({
            "title": "Good energy habits!",
            "description": (
                "Your registered appliances do not currently "
                "show high monthly consumption."
            )
        })

    return recommendations
