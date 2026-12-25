import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from google import genai
from pydantic import BaseModel, Field

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "calmlearn.db")))
FRONTEND_PATH = BASE_DIR / "special-ed-ai-app.html"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
CAREGIVER_PIN = os.getenv("CAREGIVER_PIN", "1234").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 300

app = FastAPI(title="CalmLearn Study Pal API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until REAL NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO auth_state (id, failed_attempts, locked_until)
            VALUES (1, 0, 0)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS iep_profiles (
                profile_id TEXT PRIMARY KEY,
                learner_name TEXT NOT NULL,
                grade_level TEXT NOT NULL DEFAULT '',
                sensory_theme TEXT NOT NULL DEFAULT 'calm-sage',
                font_scale REAL NOT NULL DEFAULT 1.0,
                accommodations TEXT NOT NULL DEFAULT '',
                updated_at REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS caregiver_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at REAL NOT NULL,
                resolved INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def verify_pin_or_lockout(pin: str) -> None:
    now = time.time()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT failed_attempts, locked_until FROM auth_state WHERE id = 1"
        ).fetchone()
        failed_attempts = int(row["failed_attempts"]) if row else 0
        locked_until = float(row["locked_until"]) if row else 0.0

        if locked_until > now:
            remaining = int(locked_until - now)
            raise HTTPException(
                status_code=429,
                detail=f"PIN locked. Try again in {remaining} seconds.",
            )

        if pin != CAREGIVER_PIN:
            failed_attempts += 1
            new_lock = now + LOCKOUT_SECONDS if failed_attempts >= MAX_FAILED_ATTEMPTS else 0.0
            conn.execute(
                """
                UPDATE auth_state
                SET failed_attempts = ?, locked_until = ?
                WHERE id = 1
                """,
                (failed_attempts, new_lock),
            )
            conn.commit()
            if new_lock > 0:
                raise HTTPException(
                    status_code=429,
                    detail="Too many failed PIN attempts. Locked for 300 seconds.",
                )
            raise HTTPException(status_code=401, detail="Invalid PIN.")

        conn.execute(
            "UPDATE auth_state SET failed_attempts = 0, locked_until = 0 WHERE id = 1"
        )
        conn.commit()


class PinVerifyRequest(BaseModel):
    pin: str = Field(..., min_length=1, max_length=32)


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    profile_id: str = "default"
    prompt: str = Field(..., min_length=1, max_length=4000)
    history: List[ChatMessage] = Field(default_factory=list)


class ProfileRequest(BaseModel):
    profile_id: str = Field(..., min_length=1, max_length=64)
    learner_name: str = Field(..., min_length=1, max_length=120)
    grade_level: str = ""
    sensory_theme: str = "calm-sage"
    font_scale: float = 1.0
    accommodations: str = ""


class AlertRequest(BaseModel):
    profile_id: str = "default"
    alert_type: str = Field(..., min_length=1, max_length=64)
    message: str = Field(..., min_length=1, max_length=1000)


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "model": GEMINI_MODEL,
        "image_generation": False,
        "gemini_key_configured": bool(GEMINI_API_KEY),
    }


@app.get("/", response_class=HTMLResponse)
def serve_frontend() -> Any:
    if FRONTEND_PATH.exists():
        return FileResponse(FRONTEND_PATH)
    return HTMLResponse(
        "<h2>CalmLearn Study Pal API is running.</h2><p>Place special-ed-ai-app.html beside app.py or use /docs.</p>"
    )


@app.post("/api/auth/verify")
def verify_pin(payload: PinVerifyRequest) -> Dict[str, Any]:
    verify_pin_or_lockout(payload.pin)
    return {"verified": True}


@app.get("/api/auth/status")
def auth_status() -> Dict[str, Any]:
    now = time.time()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT failed_attempts, locked_until FROM auth_state WHERE id = 1"
        ).fetchone()
    locked_until = float(row["locked_until"]) if row else 0.0
    remaining = max(0, int(locked_until - now))
    return {
        "locked": remaining > 0,
        "retry_after_seconds": remaining,
        "failed_attempts": int(row["failed_attempts"]) if row else 0,
    }


@app.get("/api/profile/{profile_id}")
def get_profile(profile_id: str) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM iep_profiles WHERE profile_id = ?", (profile_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return dict(row)


@app.put("/api/profile")
def upsert_profile(
    payload: ProfileRequest,
    x_caregiver_pin: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    if x_caregiver_pin is not None:
        verify_pin_or_lockout(x_caregiver_pin)

    now = time.time()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO iep_profiles (
                profile_id, learner_name, grade_level, sensory_theme,
                font_scale, accommodations, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(profile_id) DO UPDATE SET
                learner_name = excluded.learner_name,
                grade_level = excluded.grade_level,
                sensory_theme = excluded.sensory_theme,
                font_scale = excluded.font_scale,
                accommodations = excluded.accommodations,
                updated_at = excluded.updated_at
            """,
            (
                payload.profile_id,
                payload.learner_name,
                payload.grade_level,
                payload.sensory_theme,
                payload.font_scale,
                payload.accommodations,
                now,
            ),
        )
        conn.commit()
    return {"saved": True, "profile_id": payload.profile_id}


@app.get("/api/alerts")
def list_alerts(profile_id: Optional[str] = None) -> Dict[str, Any]:
    with get_conn() as conn:
        if profile_id:
            rows = conn.execute(
                "SELECT * FROM caregiver_alerts WHERE profile_id = ? ORDER BY id DESC",
                (profile_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM caregiver_alerts ORDER BY id DESC"
            ).fetchall()
    return {"alerts": [dict(r) for r in rows]}


@app.post("/api/alerts")
def create_alert(payload: AlertRequest) -> Dict[str, Any]:
    now = time.time()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO caregiver_alerts (profile_id, alert_type, message, created_at, resolved)
            VALUES (?, ?, ?, ?, 0)
            """,
            (payload.profile_id, payload.alert_type, payload.message, now),
        )
        conn.commit()
        alert_id = cur.lastrowid
    return {"id": alert_id, "created": True}


@app.post("/api/alerts/{alert_id}/resolve")
def resolve_alert(
    alert_id: int,
    x_caregiver_pin: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    if x_caregiver_pin is not None:
        verify_pin_or_lockout(x_caregiver_pin)

    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE caregiver_alerts SET resolved = 1 WHERE id = ?", (alert_id,)
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Alert not found.")
    return {"id": alert_id, "resolved": True}


@app.post("/api/chat")
def chat_tutor(payload: ChatRequest) -> Dict[str, Any]:
    if not GEMINI_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is not configured on the server.",
        )

    profile_context = ""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM iep_profiles WHERE profile_id = ?", (payload.profile_id,)
        ).fetchone()
    if row:
        profile_context = (
            f"Learner: {row['learner_name']}, Grade: {row['grade_level']}, "
            f"Accommodations: {row['accommodations']}."
        )

    system_instruction = (
        "You are CalmLearn Study Pal, a patient, low-sensory special-education tutor. "
        "Use short sentences, clear steps, encouraging tone, and no overwhelming formatting. "
        f"{profile_context}"
    ).strip()

    transcript_lines: List[str] = []
    for item in payload.history[-10:]:
        role_label = "Student" if item.role == "user" else "Tutor"
        transcript_lines.append(f"{role_label}: {item.content}")
    transcript_lines.append(f"Student: {payload.prompt}")
    combined_prompt = "\n".join(transcript_lines)

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=combined_prompt,
            config={
                "system_instruction": system_instruction,
                "temperature": 0.4,
            },
        )
        reply_text = (response.text or "").strip()
        if not reply_text:
            reply_text = "Let's take that one small step at a time. Can you rephrase your question?"
        return {"reply": reply_text, "model": GEMINI_MODEL}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini API error: {exc}") from exc
