"""
UtilAssist — FastAPI Backend
API gateway that manages chat sessions and routes to the Claude agent.
"""
import os
import uuid
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent.chat_agent import UtilAssistAgent
from agent.demo_agent import DemoAgent

load_dotenv()

# Auto-detect mode
API_KEY = os.getenv("ANTHROPIC_API_KEY")
USE_CLAUDE = bool(API_KEY and not API_KEY.startswith("sk-ant-your"))
MODE = "claude" if USE_CLAUDE else "demo"

app = FastAPI(
    title="UtilAssist API",
    description="AI Customer Service Agent for Municipal Utilities",
    version="1.0.0",
)

@app.on_event("startup")
def startup_message():
    if USE_CLAUDE:
        print("🤖 Mode: CLAUDE (live AI agent)")
    else:
        print("🎮 Mode: DEMO (real data, template responses — no API key needed)")
        print("   Add ANTHROPIC_API_KEY to .env to enable Claude mode\n")

# CORS — allow the React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ──── Session Management ────
# In production, use Redis or a database. For demo, in-memory is fine.
sessions: dict[str, dict] = {}


def get_or_create_session(session_id: Optional[str] = None) -> tuple[str, object]:
    """Get existing session or create a new one."""
    if session_id and session_id in sessions:
        return session_id, sessions[session_id]["agent"]

    new_id = session_id or str(uuid.uuid4())[:8]

    if USE_CLAUDE:
        agent = UtilAssistAgent(api_key=API_KEY)
    else:
        agent = DemoAgent()

    sessions[new_id] = {
        "agent": agent,
        "created_at": datetime.now().isoformat(),
        "message_count": 0,
    }
    return new_id, agent


# ──── Request/Response Models ────
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ToolCallInfo(BaseModel):
    tool: str
    input: dict
    result: dict


class ChatResponse(BaseModel):
    session_id: str
    response: str
    tool_calls: list[ToolCallInfo]
    message_count: int
    mode: str = "demo"


class SessionInfo(BaseModel):
    session_id: str
    created_at: str
    message_count: int


# ──── API Routes ────

@app.get("/")
def root():
    return {
        "name": "UtilAssist API",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "POST /chat": "Send a message to the agent",
            "GET /sessions": "List active sessions",
            "DELETE /sessions/{id}": "End a session",
            "GET /health": "Health check",
            "GET /stats": "Database statistics",
        },
    }


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """Send a customer message and get the agent's response."""
    session_id, agent = get_or_create_session(request.session_id)

    result = agent.chat(request.message)

    sessions[session_id]["message_count"] += 1

    return ChatResponse(
        session_id=session_id,
        response=result["response"],
        tool_calls=[ToolCallInfo(**tc) for tc in result["tool_calls"]],
        message_count=sessions[session_id]["message_count"],
        mode=MODE,
    )


@app.get("/sessions", response_model=list[SessionInfo])
def list_sessions():
    """List all active chat sessions."""
    return [
        SessionInfo(
            session_id=sid,
            created_at=data["created_at"],
            message_count=data["message_count"],
        )
        for sid, data in sessions.items()
    ]


@app.delete("/sessions/{session_id}")
def end_session(session_id: str):
    """End a chat session and clear its history."""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    del sessions[session_id]
    return {"status": "ended", "session_id": session_id}


@app.get("/health")
def health():
    """Health check — verifies DB and API key are present."""
    import sqlite3
    db_path = Path(__file__).resolve().parent.parent / "data" / "utilassist.db"
    db_ok = db_path.exists()

    if db_ok:
        try:
            conn = sqlite3.connect(db_path)
            count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
            conn.close()
            db_status = f"ok ({count} accounts)"
        except Exception as e:
            db_status = f"error: {e}"
    else:
        db_status = "missing — run: python data/seed_db.py"

    return {
        "status": "healthy",
        "mode": MODE,
        "database": db_status,
        "api_key": "configured" if USE_CLAUDE else "not set (running in demo mode — still fully functional)",
        "active_sessions": len(sessions),
    }


@app.get("/stats")
def stats():
    """Database statistics for the demo dashboard."""
    import sqlite3
    db_path = Path(__file__).resolve().parent.parent / "data" / "utilassist.db"
    conn = sqlite3.connect(db_path)

    tables = {}
    for table in ["accounts", "services", "meter_reads", "charges", "payments", "outages", "rates", "service_orders"]:
        tables[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    total_billed = conn.execute("SELECT SUM(amount) FROM charges").fetchone()[0]
    total_paid = conn.execute("SELECT SUM(amount) FROM payments").fetchone()[0]
    active_outages = conn.execute("SELECT COUNT(*) FROM outages WHERE status='Active'").fetchone()[0]

    conn.close()

    return {
        "tables": tables,
        "total_billed": round(total_billed, 2),
        "total_paid": round(total_paid, 2),
        "outstanding": round(total_billed - total_paid, 2),
        "active_outages": active_outages,
    }


# ──── Serve React frontend (if built) ────
frontend_path = Path(__file__).resolve().parent.parent / "dashboard" / "dist"
if frontend_path.exists():
    app.mount("/app", StaticFiles(directory=str(frontend_path), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    print(f"\n⚡ Starting UtilAssist API — Mode: {MODE}\n")
    uvicorn.run("api.main:app", host="0.0.0.0", port=8000)
