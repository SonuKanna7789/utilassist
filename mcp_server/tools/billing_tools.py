"""
UtilAssist — Billing Query Tools
These are the tools the Claude agent calls to look up real account data.
Each function queries the SQLite database and returns structured results.
"""
import sqlite3
import json
from pathlib import Path
from datetime import datetime, timedelta

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "utilassist.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def account_lookup(account_id: str) -> dict:
    """Look up full account details by account ID, name, or address."""
    conn = get_db()
    cur = conn.cursor()

    # Try exact account ID first
    row = cur.execute("SELECT * FROM accounts WHERE account_id = ?", (account_id.upper(),)).fetchone()

    # Try partial name match
    if not row:
        row = cur.execute(
            "SELECT * FROM accounts WHERE LOWER(first_name || ' ' || last_name) LIKE ?",
            (f"%{account_id.lower()}%",)
        ).fetchone()

    # Try address match
    if not row:
        row = cur.execute(
            "SELECT * FROM accounts WHERE LOWER(address) LIKE ?",
            (f"%{account_id.lower()}%",)
        ).fetchone()

    if not row:
        return {"error": f"No account found matching '{account_id}'"}

    acct = dict(row)
    acct_id = acct["account_id"]

    # Get active services
    services = [dict(r) for r in cur.execute(
        "SELECT service_type, status, start_date, meter_id FROM services WHERE account_id = ? AND status = 'Active'",
        (acct_id,)
    ).fetchall()]

    # Get current balance (latest billing period)
    latest_period = cur.execute(
        "SELECT billing_period FROM charges WHERE account_id = ? ORDER BY billing_period DESC LIMIT 1",
        (acct_id,)
    ).fetchone()

    current_charges = 0
    charge_breakdown = []
    if latest_period:
        period = latest_period["billing_period"]
        rows = cur.execute(
            "SELECT service_type, description, amount FROM charges WHERE account_id = ? AND billing_period = ? ORDER BY service_type, amount DESC",
            (acct_id, period)
        ).fetchall()
        charge_breakdown = [dict(r) for r in rows]
        current_charges = sum(r["amount"] for r in rows)

    # Get last payment
    last_payment = cur.execute(
        "SELECT payment_date, amount, method FROM payments WHERE account_id = ? ORDER BY payment_date DESC LIMIT 1",
        (acct_id,)
    ).fetchone()

    # Get open service orders
    open_orders = [dict(r) for r in cur.execute(
        "SELECT order_type, status, requested_date, scheduled_date FROM service_orders WHERE account_id = ? AND status != 'Completed'",
        (acct_id,)
    ).fetchall()]

    # Payment history stats
    pay_stats = cur.execute("""
        SELECT COUNT(*) as total_payments,
               SUM(CASE WHEN p.payment_date <= c.due_date THEN 1 ELSE 0 END) as on_time
        FROM payments p
        JOIN (SELECT billing_period, MAX(due_date) as due_date FROM charges WHERE account_id = ? GROUP BY billing_period) c
          ON strftime('%Y-%m', p.payment_date) = c.billing_period
        WHERE p.account_id = ?
    """, (acct_id, acct_id)).fetchone()

    conn.close()

    return {
        "account": acct,
        "services": services,
        "current_period": latest_period["billing_period"] if latest_period else None,
        "current_charges": round(current_charges, 2),
        "charge_breakdown": charge_breakdown,
        "last_payment": dict(last_payment) if last_payment else None,
        "open_orders": open_orders,
        "payment_history": {
            "total_payments": pay_stats["total_payments"] if pay_stats else 0,
            "on_time_payments": pay_stats["on_time"] if pay_stats else 0,
        },
    }


def usage_history(account_id: str, service_type: str = "Electric", months: int = 6) -> dict:
    """Get usage history and trend analysis for an account."""
    conn = get_db()
    cur = conn.cursor()

    reads = cur.execute("""
        SELECT read_date, consumption, read_type
        FROM meter_reads
        WHERE account_id = ? AND service_type = ?
        ORDER BY read_date DESC
        LIMIT ?
    """, (account_id.upper(), service_type, months)).fetchall()

    if not reads:
        conn.close()
        return {"error": f"No {service_type} usage data found for {account_id}"}

    history = [dict(r) for r in reads]

    # Calculate trend
    consumptions = [r["consumption"] for r in reads]
    if len(consumptions) >= 2:
        latest = consumptions[0]
        previous = consumptions[1]
        change_pct = round((latest - previous) / previous * 100, 1) if previous > 0 else 0
        avg_6mo = round(sum(consumptions) / len(consumptions), 0)
    else:
        change_pct = 0
        avg_6mo = consumptions[0] if consumptions else 0

    # Get corresponding charges
    charges = cur.execute("""
        SELECT billing_period, SUM(amount) as total
        FROM charges
        WHERE account_id = ? AND service_type = ?
        GROUP BY billing_period
        ORDER BY billing_period DESC
        LIMIT ?
    """, (account_id.upper(), service_type, months)).fetchall()

    conn.close()

    unit = "kWh" if service_type == "Electric" else "gal" if service_type == "Water" else "therms"

    return {
        "account_id": account_id.upper(),
        "service_type": service_type,
        "unit": unit,
        "history": history,
        "trend": {
            "latest_consumption": consumptions[0] if consumptions else 0,
            "previous_consumption": consumptions[1] if len(consumptions) >= 2 else 0,
            "change_percent": change_pct,
            "six_month_average": avg_6mo,
        },
        "charges_by_period": [dict(r) for r in charges],
    }


def outage_check(address: str = None) -> dict:
    """Check for active outages, optionally filtering by address/area."""
    conn = get_db()
    cur = conn.cursor()

    if address:
        # Try to match address to an outage area
        outages = cur.execute(
            "SELECT * FROM outages WHERE status = 'Active'"
        ).fetchall()
        # Simple area matching
        matched = []
        for o in outages:
            area = o["area"].lower()
            addr_parts = address.lower().split()
            if any(part in area for part in addr_parts if len(part) > 2):
                matched.append(dict(o))
        if not matched:
            # Return all active anyway with note
            matched = [dict(o) for o in outages]
            return {"address_searched": address, "direct_match": False, "active_outages": matched}
        return {"address_searched": address, "direct_match": True, "active_outages": matched}
    else:
        outages = [dict(r) for r in cur.execute("SELECT * FROM outages WHERE status = 'Active'").fetchall()]
        recent_restored = [dict(r) for r in cur.execute(
            "SELECT * FROM outages WHERE status = 'Restored' ORDER BY restored_at DESC LIMIT 3"
        ).fetchall()]
        conn.close()
        return {"active_outages": outages, "recently_restored": recent_restored}


def payment_eligibility(account_id: str) -> dict:
    """Check what payment plans/extensions a customer is eligible for."""
    conn = get_db()
    cur = conn.cursor()

    acct = cur.execute("SELECT * FROM accounts WHERE account_id = ?", (account_id.upper(),)).fetchone()
    if not acct:
        conn.close()
        return {"error": f"Account {account_id} not found"}

    # Count payments
    total_payments = cur.execute("SELECT COUNT(*) FROM payments WHERE account_id=?", (account_id.upper(),)).fetchone()[0]

    # Get current balance
    latest = cur.execute(
        "SELECT billing_period, SUM(amount) as total FROM charges WHERE account_id=? GROUP BY billing_period ORDER BY billing_period DESC LIMIT 1",
        (account_id.upper(),)
    ).fetchone()

    current_balance = latest["total"] if latest else 0
    due_date = cur.execute(
        "SELECT MAX(due_date) FROM charges WHERE account_id=? AND billing_period=?",
        (account_id.upper(), latest["billing_period"])
    ).fetchone()[0] if latest else None

    # Get available plans
    plans = [dict(r) for r in cur.execute("SELECT * FROM payment_plans").fetchall()]

    eligible_plans = []
    for plan in plans:
        eligible_classes = plan["eligible_rate_classes"].split(",")
        if acct["rate_class"] in eligible_classes:
            meets_history = total_payments >= (plan["min_payment_history_months"] or 0)
            eligible_plans.append({
                "plan_type": plan["plan_type"],
                "description": plan["description"],
                "eligible": meets_history,
                "reason": "Meets all requirements" if meets_history else f"Needs {plan['min_payment_history_months']} months payment history",
            })

    conn.close()

    return {
        "account_id": account_id.upper(),
        "current_balance": round(current_balance, 2),
        "due_date": due_date,
        "payment_history_months": total_payments,
        "rate_class": acct["rate_class"],
        "eligible_plans": eligible_plans,
    }


def rate_explainer(service_type: str = "Electric", rate_class: str = "RS") -> dict:
    """Get the full rate schedule for a service type and rate class."""
    conn = get_db()
    cur = conn.cursor()

    rates = [dict(r) for r in cur.execute(
        "SELECT component, description, rate, unit, effective_date FROM rates WHERE service_type=? AND rate_class=? ORDER BY rate_id",
        (service_type, rate_class)
    ).fetchall()]

    conn.close()

    return {
        "service_type": service_type,
        "rate_class": rate_class,
        "components": rates,
    }


def service_availability(address: str) -> dict:
    """Check what services are available at a given address (mock)."""
    # In production, this would hit GIS / premise database
    return {
        "address": address,
        "premise_found": True,
        "available_services": ["Electric", "Water", "Wastewater", "Solid Waste"],
        "meter_status": "Active (previous tenant disconnected)",
        "deposit_required": 0,  # Waived for existing customers in good standing
        "earliest_connect": "1 business day",
        "notes": "Certificate of occupancy required for commercial premises",
    }


# Quick test
if __name__ == "__main__":
    print("=== Account Lookup ===")
    result = account_lookup("ACC-00001")
    print(json.dumps(result, indent=2, default=str))

    print("\n=== Usage History ===")
    result = usage_history("ACC-00001", "Electric", 6)
    print(json.dumps(result, indent=2, default=str))

    print("\n=== Outage Check ===")
    result = outage_check("NW 5th Ave")
    print(json.dumps(result, indent=2, default=str))

    print("\n=== Payment Eligibility ===")
    result = payment_eligibility("ACC-00001")
    print(json.dumps(result, indent=2, default=str))

    print("\n=== Rate Explainer ===")
    result = rate_explainer("Electric", "RS")
    print(json.dumps(result, indent=2, default=str))
