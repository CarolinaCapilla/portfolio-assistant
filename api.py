"""HTTP API for the portfolio's assistant panel.

    uv run uvicorn api:app --port 8001

Contract (the Nuxt panel depends on it, change both together):
    POST /ask    {"message": str, "history": [{"role": "user" | "assistant", "content": str}]}
        200      {"kind": "answer" | "not_covered" | "off_topic", "answer": str, "citations": [str]}
        429      {"error": "rate_limited"}
        503      {"error": "daily_limit_reached"}
    GET /health  {"ok": true}

With DATABASE_URL set (Neon on Vercel), the limits, the log of unanswered questions and every
question asked (table assistant_questions) live in Postgres, because each request may run in a
different instance. Without it (local runs), limits are kept in memory and reset on restart,
and questions go to data/questions.jsonl.
"""

import json
import os
import sys
import threading
import time
from collections import defaultdict, deque
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

load_dotenv(override=True)

import storage  # noqa: E402
from rag_assistant import RagAssistant  # noqa: E402  (needs the env loaded first)

DAILY_LIMIT = int(os.getenv("ASSISTANT_DAILY_LIMIT", "300"))  # questions per day, all visitors
PER_VISITOR_PER_MINUTE = int(os.getenv("ASSISTANT_PER_MINUTE", "6"))
PER_VISITOR_PER_DAY = int(os.getenv("ASSISTANT_PER_VISITOR_DAY", "40"))
ALLOWED_ORIGINS = os.getenv(
    "ALLOWED_ORIGINS",
    "http://127.0.0.1:3000,http://localhost:3000,https://carolina-capilla-dev-portfolio.vercel.app",
).split(",")
QUESTIONS_FILE = Path(__file__).parent / "data" / "questions.jsonl"  # local runs only; data/ is gitignored


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class AskRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    history: list[Turn] = Field(default_factory=list, max_length=6)


class AskResponse(BaseModel):
    kind: Literal["answer", "not_covered", "off_topic"]
    answer: str
    citations: list[str]


class MemoryLimits:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.day = date.today()
        self.total = 0
        self.per_day: dict[str, int] = defaultdict(int)
        self.recent: dict[str, deque] = defaultdict(deque)

    def check(self, visitor: str) -> str | None:
        """Returns an error code, or None and counts the request."""
        now = time.monotonic()
        with self.lock:
            if date.today() != self.day:
                self.day, self.total = date.today(), 0
                self.per_day.clear()
            if self.total >= DAILY_LIMIT:
                return "daily_limit_reached"
            window = self.recent[visitor]
            while window and now - window[0] > 60:
                window.popleft()
            if len(window) >= PER_VISITOR_PER_MINUTE or self.per_day[visitor] >= PER_VISITOR_PER_DAY:
                return "rate_limited"
            window.append(now)
            self.per_day[visitor] += 1
            self.total += 1
            return None


class DatabaseLimits:
    def check(self, visitor: str) -> str | None:
        """Returns an error code, or None and counts the request."""
        return storage.check_and_count(
            storage.visitor_id(visitor), DAILY_LIMIT, PER_VISITOR_PER_MINUTE, PER_VISITOR_PER_DAY
        )


app = FastAPI(title="Portfolio assistant", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in ALLOWED_ORIGINS if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
assistant = RagAssistant(record=True)
limits = DatabaseLimits() if storage.enabled() else MemoryLimits()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, request: Request):
    # Behind a proxy the first X-Forwarded-For entry is the visitor. The database only ever keeps a
    # keyed hash of it: for two days for the limits, and with each saved question.
    forwarded = request.headers.get("x-forwarded-for", "")
    visitor = forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")
    error = limits.check(visitor)
    if error:
        return JSONResponse({"error": error}, status_code=429 if error == "rate_limited" else 503)
    result = assistant.ask(body.message, [t.model_dump() for t in body.history])
    save_question(visitor, request, body.message, result.kind, result.answer)
    return AskResponse(kind=result.kind, answer=result.answer, citations=result.citations)


def save_question(visitor: str, request: Request, question: str, kind: str, answer: str) -> None:
    """Keeps every question with the hashed visitor and Vercel's rough location. Never costs the answer."""
    entry = {
        "visitor": storage.visitor_id(visitor),
        # Vercel sets these from the IP address; the city arrives URL-encoded. Absent in local runs.
        "country": request.headers.get("x-vercel-ip-country"),
        "city": unquote(request.headers.get("x-vercel-ip-city", "")) or None,
        "question": question,
        "kind": kind,
        "answer": answer,
    }
    try:
        if storage.enabled():
            storage.save_question(entry)
        else:
            QUESTIONS_FILE.parent.mkdir(exist_ok=True)
            with QUESTIONS_FILE.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), **entry}) + "\n")
    except Exception as error:  # noqa: BLE001
        print(f"Could not save the question: {error}", file=sys.stderr)
