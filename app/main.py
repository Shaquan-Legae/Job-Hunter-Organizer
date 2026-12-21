"""The web layer: checks what comes in, calls the other files, sends JSON back."""
import base64
import json
import os
import secrets
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from . import ai, db
from .extract import ME, read_note
from .plan import day_plan, rank

ONLINE = os.getenv("RENDER_EXTERNAL_HOSTNAME")  # Render sets this to the site's address
PASSWORD = os.getenv("APP_PASSWORD", "").strip()
if ONLINE and not PASSWORD:
    raise RuntimeError("Set APP_PASSWORD. Without it, anyone could read your notes and use your Gemini key.")

app = FastAPI(title="Job-hunt organiser")
# Refuses requests that arrive under another site's name (DNS rebinding).
app.add_middleware(TrustedHostMiddleware,
                   allowed_hosts=["localhost", "127.0.0.1"] + ([ONLINE] if ONLINE else []))


def password_ok(header: str) -> bool:
    """HTTP Basic: the browser asks for the password itself. Any user name is accepted."""
    try:
        given = base64.b64decode(header.removeprefix("Basic "), validate=True).partition(b":")[2]
    except ValueError:
        return False
    return secrets.compare_digest(given, PASSWORD.encode())


@app.middleware("http")
async def protect(request, call_next):
    if PASSWORD and not password_ok(request.headers.get("authorization", "")):
        return Response("Password needed.", 401, {"WWW-Authenticate": 'Basic realm="Job-hunt organiser"'})
    response = await call_next(request)
    if not request.url.path.startswith("/docs"):  # FastAPI's own docs page loads outside scripts
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    return response


def today() -> date:
    """The date in South Africa, even if the server runs in another time zone."""
    return datetime.now(ZoneInfo("Africa/Johannesburg")).date()


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class NewNote(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12_000)]
    written_on: date | None = None


class TaskChange(BaseModel):
    task: Text | None = None
    owner: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    due: date | None = None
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


@app.patch("/api/tasks/{task_id}")
def change_task(task_id: int, change: TaskChange) -> dict:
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
def remove(table: Literal["notes", "tasks"], row_id: int) -> dict:
    with db.connect() as conn:
        if not db.delete(conn, table, row_id):
            raise HTTPException(404, "That no longer exists.")
    return {"ok": True}


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
