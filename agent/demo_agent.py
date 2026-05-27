"""
UtilAssist — Demo Agent (No API Key Required)
Uses the real billing tools + simple intent detection to generate responses.
Perfect for GitHub demos and local testing.

When ANTHROPIC_API_KEY is set → uses Claude (full AI agent)
When missing → falls back to this demo agent (still uses real DB data)
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mcp_server.tools.billing_tools import (
    account_lookup,
    usage_history,
    outage_check,
    payment_eligibility,
    rate_explainer,
    service_availability,
)


class DemoAgent:
    """
    Offline agent that queries real billing data without needing Claude API.
    Demonstrates the tool layer and data quality — the core value prop.
    """

    def __init__(self):
        self.active_account = None
        self.account_data = None

    def reset(self):
        self.active_account = None
        self.account_data = None

    def _detect_intent(self, msg: str) -> dict:
        m = msg.lower().strip()

        # Account lookup
        acct_match = re.search(r'acc-?(\d{3,5})', msg, re.IGNORECASE)
        if acct_match:
            return {"intent": "account_lookup", "account": f"ACC-{acct_match.group(1).zfill(5)}"}

        # Name lookup
        if m.startswith("look up") or m.startswith("lookup") or m.startswith("find account") or m.startswith("search"):
            query = re.sub(r'^(look\s*up|lookup|find account|search)\s*', '', m).strip()
            if query:
                return {"intent": "account_lookup", "account": query}

        if any(w in m for w in ["outage", "power out", "no power", "electricity out", "lights out", "dark"]):
            return {"intent": "outage"}
        if any(w in m for w in ["balance", "how much", "current bill", "what do i owe"]) or re.search(r'\bowe\b', m):
            return {"intent": "balance"}
        if any(w in m for w in ["high", "expensive", "spike", "increased", "why is my bill", "usage", "went up"]):
            return {"intent": "high_bill"}
        if any(w in m for w in ["pay", "extension", "can't afford", "arrangement", "plan", "help paying", "struggling"]):
            return {"intent": "payment_plan"}
        if any(w in m for w in ["moving", "move", "transfer", "new address", "relocat", "start service", "stop service", "disconnect"]):
            return {"intent": "move"}
        if any(w in m for w in ["fuel", "adjustment", "rate", "explain", "charge", "what is", "breakdown", "how is"]):
            return {"intent": "rate_explain"}

        return {"intent": "general"}

    def _format_account_response(self, data: dict) -> str:
        acct = data["account"]
        name = f"{acct['first_name']} {acct['last_name']}"
        first = acct["first_name"]
        services = ", ".join(s["service_type"] for s in data["services"])
        lp = data.get("last_payment")
        lp_str = f"${lp['amount']:.2f} on {lp['payment_date']} via {lp['method']}" if lp else "None on file"
        ph = data.get("payment_history", {})

        return (
            f"Hi {first}! I found your account. Here's your summary:\n\n"
            f"• Account: {acct['account_id']}\n"
            f"• Name: {name}\n"
            f"• Address: {acct['address']}, {acct['city']}, {acct['state']} {acct['zip']}\n"
            f"• Services: {services}\n"
            f"• Rate Class: {acct['rate_class']}\n"
            f"• Current Balance: ${data['current_charges']:.2f} (Period: {data['current_period']})\n"
            f"• Last Payment: {lp_str}\n"
            f"• Payment History: {ph.get('on_time_payments', 0)}/{ph.get('total_payments', 0)} on-time\n"
            f"• AutoPay: {'Yes' if acct['autopay'] else 'No'} | eBill: {'Yes' if acct['ebill'] else 'No'}\n\n"
            f"How can I help you today?"
        )

    def _format_balance_response(self, data: dict) -> str:
        acct = data["account"]
        charges = data["charge_breakdown"]
        by_svc = {}
        for c in charges:
            svc = c["service_type"]
            by_svc.setdefault(svc, []).append(c)

        lines = [f"Your current balance is ${data['current_charges']:.2f} for period {data['current_period']}.\n\nHere's the breakdown:\n"]
        for svc, items in by_svc.items():
            svc_total = sum(i["amount"] for i in items)
            lines.append(f"  {svc}: ${svc_total:.2f}")
            for item in items:
                lines.append(f"    • {item['description']}: ${item['amount']:.2f}")

        lines.append(f"\nDue date: Check your bill statement for the exact due date.")
        lines.append(f"AutoPay: {'Enabled ✓' if acct['autopay'] else 'Not enabled — would you like to set it up?'}")
        return "\n".join(lines)

    def _format_usage_response(self, data: dict) -> str:
        if "error" in data:
            return data["error"]

        trend = data["trend"]
        history = data["history"]
        unit = data["unit"]
        latest = trend["latest_consumption"]
        prev = trend["previous_consumption"]
        change = trend["change_percent"]
        avg = trend["six_month_average"]

        lines = [
            f"Here's your {data['service_type']} usage analysis:\n",
            f"Recent usage history ({unit}):"
        ]
        for h in reversed(history):
            lines.append(f"  • {h['read_date']}: {h['consumption']:,.0f} {unit}")

        direction = "up" if change > 0 else "down"
        lines.append(f"\nLatest: {latest:,.0f} {unit} ({direction} {abs(change)}% from previous month)")
        lines.append(f"6-month average: {avg:,.0f} {unit}")

        if change > 15:
            lines.append(f"\nYour usage increased significantly ({change}%). Possible reasons:")
            lines.append("  • Seasonal temperature changes (Florida summers = more AC)")
            lines.append("  • New appliances or changed household size")
            lines.append("  • Potential meter issue (rare but worth checking)")
            lines.append("\nWould you like to:\n1. Check budget billing eligibility\n2. Get energy efficiency tips\n3. Request a meter test")
        elif change < -10:
            lines.append(f"\nGood news — your usage is down {abs(change)}% from last month!")

        return "\n".join(lines)

    def _format_payment_response(self, data: dict) -> str:
        if "error" in data:
            return data["error"]

        plans = data["eligible_plans"]
        bal = data["current_balance"]
        half = bal / 2

        lines = [
            f"I understand — let me check your options.\n",
            f"Current balance: ${bal:.2f}",
            f"Payment history: {data['payment_history_months']} payments on file\n",
            f"Available payment options:\n"
        ]

        for p in plans:
            status = "✓ Eligible" if p["eligible"] else f"✗ {p['reason']}"
            lines.append(f"  {p['plan_type']}: {p['description']}")
            lines.append(f"    Status: {status}\n")

        if any(p["eligible"] and p["plan_type"] == "Split Payment" for p in plans):
            lines.append(f"For a split payment, you'd pay ${half:.2f} now and ${half:.2f} in 15 days.")

        lines.append("\nYou may also qualify for LIHEAP or local assistance programs.")
        lines.append("Which option works best for you?")
        return "\n".join(lines)

    def _format_outage_response(self, data: dict) -> str:
        active = data.get("active_outages", [])
        if not active:
            return "Good news — there are no active outages in your area right now. If you're experiencing a power issue, please call 352-334-3434 to report it."

        lines = ["Active outages found:\n"]
        for o in active:
            lines.append(f"📍 Outage: {o['outage_id']}")
            lines.append(f"   Area: {o['area']}")
            lines.append(f"   Affected: ~{o['affected_customers']} customers")
            lines.append(f"   Cause: {o['cause']}")
            lines.append(f"   Reported: {o['reported_at']}")
            if o.get("crew_dispatched_at"):
                lines.append(f"   Crew dispatched: {o['crew_dispatched_at']}")
            if o.get("estimated_restore"):
                lines.append(f"   Estimated restore: {o['estimated_restore']}")
            lines.append("")

        lines.append("Tips while you wait:")
        lines.append("  • Keep fridge/freezer doors closed")
        lines.append("  • For medical equipment needs, call 352-334-3434")
        lines.append("\nWould you like a notification when power is restored?")
        return "\n".join(lines)

    def _format_rate_response(self, data: dict) -> str:
        lines = [
            f"Here's the {data['service_type']} rate schedule (Rate Class: {data['rate_class']}):\n"
        ]
        for c in data["components"]:
            lines.append(f"  • {c['component']}: ${c['rate']:.4f} {c['unit']}")
            if c.get("description"):
                lines.append(f"    {c['description']}")

        lines.append(f"\nEffective since: {data['components'][0]['effective_date'] if data['components'] else 'N/A'}")
        lines.append("\nThe Fuel Adjustment is a pass-through for actual fuel costs — it's not a profit line.")
        lines.append("Stormwater and Solid Waste are flat monthly fees set by the city.")
        lines.append("\nWant me to calculate how a specific charge applies to your usage?")
        return "\n".join(lines)

    def chat(self, user_message: str) -> dict:
        """Process message using real DB tools + template responses."""
        intent = self._detect_intent(user_message)
        tool_calls = []
        response = ""

        if intent["intent"] == "account_lookup":
            result = account_lookup(intent["account"])
            tool_calls.append({"tool": "account_lookup", "input": {"account_id": intent["account"]}, "result": result})

            if "error" in result:
                response = f"I couldn't find an account matching '{intent['account']}'. Please check the format — it should be ACC-XXXXX (e.g., ACC-00001). You can also search by name or address."
            else:
                self.active_account = result["account"]["account_id"]
                self.account_data = result
                response = self._format_account_response(result)

        elif intent["intent"] == "balance":
            if not self.active_account:
                response = "I'd be happy to look up your balance! Please share your account number (format: ACC-XXXXX). You can find it in the top-right corner of your bill."
            else:
                result = account_lookup(self.active_account)
                tool_calls.append({"tool": "account_lookup", "input": {"account_id": self.active_account}, "result": result})
                self.account_data = result
                response = self._format_balance_response(result)

        elif intent["intent"] == "high_bill":
            if not self.active_account:
                response = "Let me look into that for you! Please share your account number so I can pull up your usage history."
            else:
                result = usage_history(self.active_account, "Electric", 6)
                tool_calls.append({"tool": "usage_history", "input": {"account_id": self.active_account, "service_type": "Electric", "months": 6}, "result": result})
                response = self._format_usage_response(result)

        elif intent["intent"] == "payment_plan":
            if not self.active_account:
                response = "I understand — let me check your options right away. Please share your account number."
            else:
                result = payment_eligibility(self.active_account)
                tool_calls.append({"tool": "payment_eligibility", "input": {"account_id": self.active_account}, "result": result})
                response = self._format_payment_response(result)

        elif intent["intent"] == "outage":
            addr = None
            if self.account_data:
                addr = self.account_data["account"]["address"]
            result = outage_check(addr)
            tool_calls.append({"tool": "outage_check", "input": {"address": addr}, "result": result})
            response = self._format_outage_response(result)

        elif intent["intent"] == "move":
            addr_match = re.search(r'to\s+(.+?)(?:\.|$)', user_message, re.IGNORECASE)
            addr = addr_match.group(1).strip() if addr_match else "new address"
            result = service_availability(addr)
            tool_calls.append({"tool": "service_availability", "input": {"address": addr}, "result": result})
            response = (
                f"I can help with your move!\n\n"
                f"Service availability at {result['address']}:\n"
                f"  • Services: {', '.join(result['available_services'])}\n"
                f"  • Meter status: {result['meter_status']}\n"
                f"  • Deposit: ${result['deposit_required']:.2f} {'(waived for good payment history)' if result['deposit_required'] == 0 else ''}\n"
                f"  • Earliest connect: {result['earliest_connect']}\n\n"
                f"To proceed, I'll need:\n"
                f"1. Your last day at the current address\n"
                f"2. The exact new address\n"
                f"3. Desired start date at the new location\n\n"
                f"A final bill will be sent to your new address or email."
            )

        elif intent["intent"] == "rate_explain":
            svc = "Electric"
            if "water" in user_message.lower(): svc = "Water"
            elif "waste" in user_message.lower(): svc = "Wastewater"
            elif "gas" in user_message.lower(): svc = "Gas"

            rc = self.account_data["account"]["rate_class"] if self.account_data else "RS"
            result = rate_explainer(svc, rc)
            tool_calls.append({"tool": "rate_explainer", "input": {"service_type": svc, "rate_class": rc}, "result": result})
            response = self._format_rate_response(result)

        else:
            response = (
                "Welcome to UtilAssist! I can help with:\n\n"
                "• Account lookup — share your account number (e.g., ACC-00001)\n"
                "• Bill inquiries — \"What's my balance?\"\n"
                "• High bill analysis — \"Why is my bill so high?\"\n"
                "• Payment options — \"I need a payment extension\"\n"
                "• Outage info — \"Is there a power outage?\"\n"
                "• Moving — \"I'm moving to a new address\"\n"
                "• Rate explanations — \"What's the fuel adjustment charge?\"\n\n"
                "Start by sharing your account number and I'll pull up your details!"
            )

        return {
            "response": response,
            "tool_calls": tool_calls,
            "mode": "demo",
        }


def run_cli():
    agent = DemoAgent()
    print("\n" + "=" * 50)
    print("  UtilAssist — Demo Mode (No API Key)")
    print("  Uses real database, template responses")
    print("  Type 'quit' to exit, 'reset' to clear")
    print("=" * 50 + "\n")

    while True:
        user_input = input("Customer > ").strip()
        if not user_input:
            continue
        if user_input.lower() == "quit":
            break
        if user_input.lower() == "reset":
            agent.reset()
            print("[Session reset]\n")
            continue

        result = agent.chat(user_input)
        for tc in result["tool_calls"]:
            print(f"  🔧 [{tc['tool']}]({json.dumps(tc['input'])})")
        print(f"\nAgent > {result['response']}\n")


if __name__ == "__main__":
    run_cli()
