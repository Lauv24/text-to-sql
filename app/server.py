"""Web app: a small Starlette API around the pipeline, plus the page in app/web/.

    python -m uvicorn app.server:app --port 8010          (from the project root)

It runs setup B, unchanged from the final test. Questions are sent to the model provider and are not stored here.
"""

from __future__ import annotations

import contextlib
import json
import logging
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from asksql.llm import LLMError  # noqa: E402
from asksql.money import rupees_to_reais  # noqa: E402
from asksql.pipeline import Asker  # noqa: E402
from asksql.present import present  # noqa: E402
from asksql.safety import connect  # noqa: E402

WEB, DATA = ROOT / "app" / "web", ROOT / "app" / "data"
MAX_QUESTION, MAX_REPLY = 300, 200
PER_VISITOR, WINDOW = 12, 300          # questions per visitor per 5 minutes
PER_DAY = 400                          # for everyone together, so a busy day cannot drain the free limits
MODELS = [("qwen/qwen4-35b-a3b", "nvidia"), ("gemini-3.1-flash-lite", "aistudio")]  # both were in the final test

log = logging.getLogger("asksql")
DEFINITIONS = {d["id"]: d for d in json.loads((DATA / "definitions.json").read_text(encoding="utf-8"))["definitions"]}
CURRENCY = json.loads((DATA / "currency.json").read_text(encoding="utf-8"))  # display only: the database is in reais
askers: list[Asker] = []  # filled when the server starts


@contextlib.asynccontextmanager
async def lifespan(_app):
    con = connect()
    askers[:] = [Asker(con, model, endpoint, "B") for model, endpoint in MODELS]
    yield
    askers.clear()
    con.close()


class Limiter:
    def __init__(self, per_visitor: int = PER_VISITOR, per_day: int = PER_DAY):
        self.per_visitor, self.per_day = per_visitor, per_day
        self.visits: dict[str, deque] = defaultdict(deque)
        self.day, self.used, self.lock = "", 0, threading.Lock()

    def allow(self, visitor: str) -> str | None:
        """None if allowed, otherwise the reason to show."""
        now, today = time.time(), time.strftime("%Y-%m-%d")
        with self.lock:
            if today != self.day:
                self.day, self.used = today, 0
                self.visits.clear()
            mine = self.visits[visitor]
            while mine and mine[0] < now - WINDOW:
                mine.popleft()
            if len(mine) >= self.per_visitor:
                return "You have asked a lot of questions in a short time. Please wait a few minutes."
            if self.used >= self.per_day:
                return "The app has used its free limit for today. The sample questions still work."
            mine.append(now)
            self.used += 1
        return None


limiter = Limiter()


def answer_question(question: str) -> dict:
    for asker in askers:
        try:
            return present(asker.ask(question), DEFINITIONS)
        except LLMError as e:
            log.warning("model %s failed: %s", asker.model, str(e)[:200])
    raise LLMError("no model answered")


async def ask(request: Request) -> JSONResponse:
    try:
        body = await request.json()
        question = str(body.get("question") or "").strip()
        asked, reply = str(body.get("asked") or "").strip(), str(body.get("reply") or "").strip()
    except (ValueError, AttributeError):
        return JSONResponse({"error": "The request was not understood."}, 400)
    if not question or len(question) > MAX_QUESTION or len(asked) > 500 or len(reply) > MAX_REPLY:
        return JSONResponse({"error": f"Please ask a question of up to {MAX_QUESTION} characters."}, 400)
    if reason := limiter.allow(request.client.host if request.client else "unknown"):
        return JSONResponse({"error": reason}, 429)
    full = f"{question}\n(You asked: {asked} The reply was: {reply})" if reply else question
    try:
        out = await run_in_threadpool(answer_question, rupees_to_reais(full, CURRENCY["rate"]))
    except LLMError:
        return JSONResponse({"error": "The AI models are not answering right now. The sample questions still work."}, 503)
    except Exception:
        log.exception("question failed")
        return JSONResponse({"error": "Something went wrong with that question. Please try another."}, 500)
    return JSONResponse({**out, "question": question, "reply": reply})


def data_file(name: str):
    async def send(request: Request) -> FileResponse:
        return FileResponse(DATA / name, media_type="application/json", headers={"Cache-Control": "no-cache"})
    return send


async def home(request: Request) -> FileResponse:
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


class Headers(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response


app = Starlette(
    routes=[Route("/", home), Route("/api/ask", ask, methods=["POST"]),
            Route("/api/samples", data_file("samples.json")), Route("/api/results", data_file("results.json")),
            Route("/api/definitions", data_file("definitions.json")),
            Route("/api/currency", data_file("currency.json")), Mount("/web", StaticFiles(directory=WEB))],
    middleware=[Middleware(Headers)], lifespan=lifespan)
