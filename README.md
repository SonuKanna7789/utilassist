# UtilAssist ⚡

**AI Customer Service Agent for Municipal Utilities**

> Handles 80% of utility customer call volume — balance inquiries, high-bill analysis, payment arrangements, outage info, service transfers, and rate explanations — by pulling real account data, not just answering FAQs.

![Python](https://img.shields.io/badge/Python-3.11+-blue) ![Claude](https://img.shields.io/badge/Claude-Sonnet_4-orange) ![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green) ![Docker](https://img.shields.io/badge/Docker-Ready-blue) ![License](https://img.shields.io/badge/License-MIT-yellow)

---

## The Problem

Municipal utilities handle thousands of customer calls daily. The top 6 call types — balance checks, high-bill complaints, payment extensions, outage reports, service transfers, and charge explanations — are repetitive and data-dependent. Each call costs **$5–8** to handle with a human agent.

**UtilAssist replaces the repetitive calls, not the agents.** Complex issues still route to humans — with full context attached.

---

## Quick Start

```bash
git clone https://github.com/YOUR_USERNAME/utilassist.git
cd utilassist

# 1. Set up environment
cp .env.example .env
# Add your Anthropic API key to .env

# 2. Install dependencies
pip install -r requirements.txt

# 3. Seed the demo database (200 accounts, 12 months of billing data)
python data/seed_db.py

# 4. Start the API server
python api/main.py

# API is now running at http://localhost:8000
```

**Or with Docker:**
```bash
cp .env.example .env   # Add your API key
docker-compose up --build
```

---

## Try It

Once the server is running, send a chat message:

```bash
# Start a conversation
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Look up account ACC-00001"}'

# Follow up in the same session
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Why is my bill so high this month?", "session_id": "SESSION_ID_FROM_ABOVE"}'
```

**Or use the CLI:**
```bash
python agent/chat_agent.py
```

---

## What It Handles

| Scenario | What the Agent Does |
|----------|-------------------|
| **"What's my balance?"** | Pulls account, itemizes charges by service, shows due date |
| **"Why is my bill high?"** | Compares 6-month usage trend, identifies seasonal spikes, suggests budget billing |
| **"I can't pay this month"** | Checks payment history, offers extension/split/budget/hardship options |
| **"Is there a power outage?"** | Checks outage map, returns crew status and restoration ETA |
| **"I'm moving next week"** | Validates new address, checks deposit rules, initiates transfer |
| **"What's the fuel adjustment?"** | Explains rate components in plain English, shows effective dates |

---

## Architecture

```
┌──────────────────┐
│   Customer UI    │  (React chat / curl / Slack bot)
└────────┬─────────┘
         │ POST /chat
┌────────▼─────────┐
│  FastAPI Gateway  │  Session mgmt, CORS, health checks
└────────┬─────────┘
         │
┌────────▼─────────┐
│  Claude Agent     │  Sonnet 4 + system prompt + tool calling
│  (chat_agent.py)  │  Reasons → selects tools → generates response
└────────┬─────────┘
         │ function calls
┌────────▼─────────┐
│  Billing Tools    │  6 domain-specific query functions
│  (billing_tools)  │  account_lookup, usage_history, outage_check,
│                   │  payment_eligibility, rate_explainer, service_availability
└────────┬─────────┘
         │ SQL queries
┌────────▼─────────┐
│  SQLite Database  │  200 accounts, 20K+ charges, 12 months history
│  (utilassist.db)  │  GRU-style rates, Florida seasonal patterns
└──────────────────┘
```

---

## Database Schema

The seed script creates a realistic municipal utility database:

| Table | Rows | Description |
|-------|------|-------------|
| `accounts` | 200 | Customer accounts with Gainesville, FL addresses |
| `services` | 617 | Electric, Water, Wastewater, Gas |
| `meter_reads` | 4,560 | 12 months of consumption with seasonal variation |
| `charges` | 20,880 | Itemized billing — tiered electric, volumetric water |
| `payments` | 2,200 | Payment history (70–100% on-time per customer) |
| `outages` | 4 | Active + recently restored outages |
| `rates` | 17 | Tiered rate schedules mirroring real municipal patterns |
| `payment_plans` | 4 | Extension, split, budget billing, hardship |
| `service_orders` | 50 | Connect, disconnect, meter test, etc. |

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/chat` | Send a message, get agent response + tool call details |
| `GET` | `/sessions` | List active chat sessions |
| `DELETE` | `/sessions/{id}` | End a session |
| `GET` | `/health` | Database + API key status |
| `GET` | `/stats` | Database statistics (for dashboard) |

---

## Billing Tools

Six callable functions that wrap domain-specific SQL queries:

- **`account_lookup(account_id)`** — fuzzy match by ID, name, or address
- **`usage_history(account_id, service_type, months)`** — trend analysis with % change
- **`outage_check(address)`** — area matching against active outage records
- **`payment_eligibility(account_id)`** — plan matching based on history + rate class
- **`rate_explainer(service_type, rate_class)`** — full rate schedule breakdown
- **`service_availability(address)`** — premise validation + deposit calculation

---

## Project Structure

```
utilassist/
├── README.md
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
├── data/
│   └── seed_db.py              # Database seeder (200 accounts, 12 months)
├── mcp_server/
│   └── tools/
│       └── billing_tools.py    # 6 domain-specific query tools
├── agent/
│   └── chat_agent.py           # Claude agent with tool calling + CLI
├── api/
│   └── main.py                 # FastAPI backend
└── dashboard/                  # React chat UI (coming soon)
```

---

## Roadmap

- [x] Seed database with realistic utility data
- [x] 6 billing query tools with domain logic
- [x] Claude agent integration with function calling
- [x] FastAPI backend with session management
- [x] Docker deployment
- [ ] React chat UI with tool-call visualization
- [ ] Slack / Teams integration
- [ ] Claude Managed Agents deployment
- [ ] VertexOne CIS API connector
- [ ] Scheduled billing audit mode

---

## Why This Exists

Generic AI chatbots answer FAQs. UtilAssist **pulls real billing data**, calculates payment plan eligibility, cross-references usage trends, and explains rate structures using domain logic that only someone who's worked inside utility billing systems can write.

The AI agent is the delivery vehicle. **Domain expertise is the product.**

---

Built by [Sonu Kanna](https://linkedin.com/in/sonu-kanna-b76bb2176) — Utility billing systems engineer specializing in IPS/Hansen, SQL Server, and .NET.
