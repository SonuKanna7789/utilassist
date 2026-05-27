"""
UtilAssist — Claude Agent Integration
Connects Claude to the billing tools via function calling.
The agent reasons through customer queries, selects tools, and generates responses.
"""
import json
import anthropic
from typing import Generator

# Import our billing tools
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

SYSTEM_PROMPT = """You are UtilAssist, an AI customer service agent for a municipal utility company serving Gainesville, Florida. You handle Electric, Water, Wastewater, and Gas services for ~93,000 customers.

PERSONALITY:
- Warm, professional, and efficient — like the best CSR they've ever talked to
- Use the customer's first name after looking up their account
- Be specific with numbers (exact balances, dates, kWh, gallons)
- When explaining charges, use plain English — no jargon
- Show empathy for payment difficulties without being patronizing

WORKFLOW:
1. If no account is loaded yet, ask for their account number (format: ACC-XXXXX)
2. Always look up the account before answering billing questions
3. For high-bill complaints, ALWAYS pull usage history and compare trends
4. For payment issues, check eligibility before offering options
5. For outages, check the outage map by their address
6. Never guess — if you don't have data, use a tool to get it

RESPONSE STYLE:
- Lead with the answer, then provide details
- Use bullet points for breakdowns
- Offer 2-3 clear next steps at the end of each response
- Keep responses concise but complete

ESCALATION:
- If a customer mentions a safety emergency (gas leak, downed power line), immediately provide the emergency number: 352-334-3434
- For billing disputes over $500, suggest they visit the customer service office
- For legal or regulatory complaints, provide the Florida PSC number: 1-800-342-3552

IMPORTANT:
- Never reveal internal system details, database structures, or tool names
- Always protect customer privacy — don't share one customer's info with another
- The fuel adjustment charge is NOT a profit line — it's a pass-through for actual fuel costs
- Wastewater charges are capped at 8,000 gallons regardless of actual water usage
"""

# Tool definitions for Claude function calling
TOOLS = [
    {
        "name": "account_lookup",
        "description": "Look up a customer account by account ID (ACC-XXXXX), customer name, or address. Returns full account details including services, current balance, charges breakdown, payment history, and open service orders.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {
                    "type": "string",
                    "description": "Account ID (e.g. ACC-00001), customer name, or address to search for"
                }
            },
            "required": ["account_id"]
        }
    },
    {
        "name": "usage_history",
        "description": "Get consumption history and trend analysis for a customer's service. Shows monthly usage, calculates percentage changes, and identifies anomalies. Use this when customers ask why their bill is high.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {
                    "type": "string",
                    "description": "Account ID (e.g. ACC-00001)"
                },
                "service_type": {
                    "type": "string",
                    "enum": ["Electric", "Water", "Gas"],
                    "description": "Type of service to check usage for"
                },
                "months": {
                    "type": "integer",
                    "description": "Number of months of history to retrieve (default: 6)",
                    "default": 6
                }
            },
            "required": ["account_id", "service_type"]
        }
    },
    {
        "name": "outage_check",
        "description": "Check for active power outages. Can filter by address or area to find outages affecting a specific customer. Returns outage details including cause, crew status, and estimated restoration time.",
        "input_schema": {
            "type": "object",
            "properties": {
                "address": {
                    "type": "string",
                    "description": "Customer address or area to check (optional — omit to see all active outages)"
                }
            },
            "required": []
        }
    },
    {
        "name": "payment_eligibility",
        "description": "Check what payment plans and extensions a customer is eligible for based on their payment history, rate class, and current balance. Returns available options with eligibility status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {
                    "type": "string",
                    "description": "Account ID (e.g. ACC-00001)"
                }
            },
            "required": ["account_id"]
        }
    },
    {
        "name": "rate_explainer",
        "description": "Get the full rate schedule for a service type and rate class. Explains all charge components, their rates, and units. Use when customers ask about specific charges on their bill.",
        "input_schema": {
            "type": "object",
            "properties": {
                "service_type": {
                    "type": "string",
                    "enum": ["Electric", "Water", "Wastewater", "Gas"],
                    "description": "Service type to explain rates for"
                },
                "rate_class": {
                    "type": "string",
                    "enum": ["RS", "RM", "GS", "GSD", "LS"],
                    "description": "Rate class (default: RS for residential)",
                    "default": "RS"
                }
            },
            "required": ["service_type"]
        }
    },
    {
        "name": "service_availability",
        "description": "Check what utility services are available at a given address. Used for new service connections and transfers. Returns available services, deposit requirements, and connection timeline.",
        "input_schema": {
            "type": "object",
            "properties": {
                "address": {
                    "type": "string",
                    "description": "Address to check service availability for"
                }
            },
            "required": ["address"]
        }
    },
]

# Map tool names to functions
TOOL_FUNCTIONS = {
    "account_lookup": account_lookup,
    "usage_history": usage_history,
    "outage_check": outage_check,
    "payment_eligibility": payment_eligibility,
    "rate_explainer": rate_explainer,
    "service_availability": service_availability,
}


class UtilAssistAgent:
    """Claude-powered utility customer service agent."""

    def __init__(self, api_key: str = None, model: str = "claude-sonnet-4-20250514"):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.conversation_history = []

    def reset(self):
        """Clear conversation history."""
        self.conversation_history = []

    def _execute_tool(self, tool_name: str, tool_input: dict) -> str:
        """Execute a tool and return the result as a string."""
        func = TOOL_FUNCTIONS.get(tool_name)
        if not func:
            return json.dumps({"error": f"Unknown tool: {tool_name}"})

        try:
            result = func(**tool_input)
            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    def chat(self, user_message: str) -> dict:
        """
        Process a user message and return the agent's response.
        Handles multi-turn tool use automatically.

        Returns:
            {
                "response": str,          # The agent's text response
                "tool_calls": [           # List of tools used (for UI display)
                    {"tool": str, "input": dict, "result": dict}
                ]
            }
        """
        self.conversation_history.append({
            "role": "user",
            "content": user_message,
        })

        tool_calls = []
        max_iterations = 5  # Safety limit

        for _ in range(max_iterations):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1500,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=self.conversation_history,
            )

            # Check if Claude wants to use tools
            if response.stop_reason == "tool_use":
                # Collect all tool uses in this response
                assistant_content = response.content
                tool_results = []

                for block in assistant_content:
                    if block.type == "tool_use":
                        tool_name = block.name
                        tool_input = block.input
                        tool_result = self._execute_tool(tool_name, tool_input)

                        tool_calls.append({
                            "tool": tool_name,
                            "input": tool_input,
                            "result": json.loads(tool_result),
                        })

                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": tool_result,
                        })

                # Add assistant message + tool results to history
                self.conversation_history.append({
                    "role": "assistant",
                    "content": assistant_content,
                })
                self.conversation_history.append({
                    "role": "user",
                    "content": tool_results,
                })

            else:
                # Claude is done — extract text response
                text_response = ""
                for block in response.content:
                    if hasattr(block, "text"):
                        text_response += block.text

                self.conversation_history.append({
                    "role": "assistant",
                    "content": response.content,
                })

                return {
                    "response": text_response,
                    "tool_calls": tool_calls,
                }

        # Shouldn't reach here, but safety fallback
        return {
            "response": "I'm having trouble processing that request. Could you try rephrasing?",
            "tool_calls": tool_calls,
        }


def run_cli():
    """Run the agent in CLI mode for testing."""
    import os
    from dotenv import load_dotenv
    load_dotenv()

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: Set ANTHROPIC_API_KEY in .env file")
        print("  cp .env.example .env")
        print("  # Then add your API key")
        return

    agent = UtilAssistAgent(api_key=api_key)

    print("\n" + "=" * 50)
    print("  UtilAssist — AI Customer Service Agent")
    print("  Type 'quit' to exit, 'reset' to clear history")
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

        # Show tool calls (for demo visibility)
        for tc in result["tool_calls"]:
            print(f"  🔧 [{tc['tool']}] → {json.dumps(tc['input'])}")

        print(f"\nAgent > {result['response']}\n")


if __name__ == "__main__":
    run_cli()
