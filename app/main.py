"""The web layer: checks what comes in, calls the other files, sends JSON back."""
import json
import os
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi import Path as UrlPart
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from . import ai, db
from .extract import ME, find_answers, read_note
from .plan import day_plan, rank

ONLINE = os.getenv("RENDER_EXTERNAL_HOSTNAME")  # Render sets this to the site's address

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",  # other sites can't load anything from here
    "Cross-Origin-Opener-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    **({"Strict-Transport-Security": "max-age=31536000"} if ONLINE else {}),
}
NOT_ACCEPTED = ("That was not accepted. Text can’t be empty, notes can be up to 12,000 characters, "
                "and dates must be from 2000 to 2100.")

# No /docs pages: they load outside scripts. A note is at most 12,000 characters, so 100 KB is plenty.
app = FastAPI(title="Job-hunt organiser", docs_url=None, redoc_url=None, openapi_url=None, max_body_size=100_000)
# Refuses requests that arrive under another site's name (DNS rebinding).
app.add_middleware(TrustedHostMiddleware,
                   allowed_hosts=["localhost", "127.0.0.1"] + ([ONLINE] if ONLINE else []))


@app.middleware("http")
async def protect(request, call_next):
    # Another site can make the visitor's browser send requests here, so only our own page may write.
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        response = Response("Requests from other sites are not allowed.", 403)
    else:
        response = await call_next(request)
    response.headers.update(HEADERS)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"  # private notes stay out of the browser's cache
    return response


@app.exception_handler(RequestValidationError)
async def not_accepted(request, error):
    """FastAPI's own answer repeats what was sent, which could be a whole private note."""
    return JSONResponse({"detail": NOT_ACCEPTED}, 422)


def today() -> date:
    """The date in South Africa, even if the server runs in another time zone."""
    return datetime.now(ZoneInfo("Africa/Johannesburg")).date()


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Day = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2100, 12, 31))]
RowId = Annotated[int, UrlPart(ge=1, le=2**63 - 1)]  # the largest number SQLite can hold


class NewNote(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12_000)]
    written_on: Day | None = None


class Question(BaseModel):
    question: Text


class TaskChange(BaseModel):
    task: Text | None = None
    owner: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    due: Day | None = None
    minutes: int | None = Field(None, ge=5, le=480)
    importance: Literal["high", "normal"] | None = None
    done: bool | None = None


@app.get("/api/state")
def state(minutes: Annotated[int, Query(ge=0, le=1440)] = 120) -> dict:
    """Everything the page shows, in one answer."""
    with db.connect() as conn:
        tasks, notes = db.all_tasks(conn), db.all_notes(conn)
    for task in tasks:
        task["flags"] = json.loads(task["flags"])
    ranked = rank([t for t in tasks if not t["done"]], today())
    mine = [t for t in ranked if t["owner"] in (None, "Me")]
    return {
        "today": today().isoformat(), "model": ai.MODEL, "notes": notes,
        "mine": mine, "waiting": [t for t in ranked if t["owner"] not in (None, "Me")],
        "done": [t for t in tasks if t["done"]], "plan": day_plan(mine, minutes),
    }


@app.post("/api/notes", status_code=201)
def create_note(note: NewNote) -> dict:
    with db.connect() as conn:
        existing = db.find_note(conn, note.text)  # before the AI call, so a repeat costs nothing
    if existing:
        raise HTTPException(409, "You've already added this note.")
    written_on = note.written_on or today()
    try:
        result = read_note(note.text, written_on)  # slow, so no database connection is held open
    except ai.AIError as error:
        raise HTTPException(502, str(error))
    try:
        with db.connect() as conn:
            note_id = db.add_note(conn, note.text, written_on.isoformat(), result)
    except sqlite3.IntegrityError:  # the same note was sent twice at the same moment
        raise HTTPException(409, "You've already added this note.")
    return {"id": note_id, "title": result["title"], "summary": result["summary"], "tasks": len(result["tasks"])}


@app.post("/api/ask")
def ask(question: Question) -> dict:
    with db.connect() as conn:
        notes = db.all_notes(conn)
    if not notes:
        raise HTTPException(409, "Add a note first. There is nothing to search yet.")
    try:
        return find_answers(question.question, notes)
    except ai.AIError as error:
        raise HTTPException(502, str(error))


@app.patch("/api/tasks/{task_id}")
def change_task(task_id: RowId, change: TaskChange) -> dict:
    # exclude_unset separates "due: null" (clear the date) from not mentioning the date at all.
    changes = change.model_dump(exclude_unset=True, mode="json")
    if not changes or any(changes.get(k, "") is None for k in ("task", "minutes", "importance", "done")):
        raise HTTPException(422, "Nothing valid to change.")
    if "owner" in changes:
        owner = changes["owner"] or None
        changes["owner"] = "Me" if owner and owner.lower() in ME else owner  # "me" must stay on my own list
    if set(changes) != {"done"}:
        changes["flags"] = "[]"  # a person has now looked at it
    with db.connect() as conn:
        if not db.update_task(conn, task_id, changes):
            raise HTTPException(404, "That task no longer exists.")
    return {"ok": True}


@app.delete("/api/{table}/{row_id}")
def remove(table: Literal["notes", "tasks"], row_id: RowId) -> dict:
    with db.connect() as conn:
        if not db.delete(conn, table, row_id):
            raise HTTPException(404, "That no longer exists.")
    return {"ok": True}


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
