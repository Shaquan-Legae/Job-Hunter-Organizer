"""All the SQL. One SQLite file, two tables."""
import hashlib
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    fingerprint TEXT NOT NULL UNIQUE,
    written_on TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    task TEXT NOT NULL,
    owner TEXT,
    due TEXT,
    due_words TEXT NOT NULL,
    quote TEXT NOT NULL,
    minutes INTEGER NOT NULL,
    importance TEXT NOT NULL,
    flags TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0
);
"""
EDITABLE = ("task", "owner", "due", "minutes", "importance", "done", "flags")


@contextmanager
def connect():
    """One connection per request. Commits if all went well, undoes everything if not."""
    path = Path(os.getenv("DB_PATH", "data/organiser.db"))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)  # only you can open a new folder
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")  # SQLite ignores ON DELETE CASCADE without this
    try:
        db.executescript(SCHEMA)
        with db:
            yield db
    finally:
        db.close()


def fingerprint(text: str) -> str:
    return hashlib.sha256(" ".join(text.lower().split()).encode()).hexdigest()


def find_note(db, text: str) -> int | None:
    row = db.execute("SELECT id FROM notes WHERE fingerprint = ?", (fingerprint(text),)).fetchone()
    return row["id"] if row else None


def add_note(db, text: str, written_on: str, result: dict) -> int:
    note_id = db.execute(
        "INSERT INTO notes (text, fingerprint, written_on, title, company, summary) VALUES (?, ?, ?, ?, ?, ?)",
        (text, fingerprint(text), written_on, result["title"], result["company"], result["summary"]),
    ).lastrowid
    db.executemany(
        """INSERT INTO tasks (note_id, task, owner, due, due_words, quote, minutes, importance, flags)
           VALUES (:note_id, :task, :owner, :due, :due_words, :quote, :minutes, :importance, :flags)""",
        [{**task, "note_id": note_id} for task in result["tasks"]],
    )
    return note_id


def all_notes(db) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT id, text, written_on, title, company, summary FROM notes ORDER BY written_on DESC, id DESC")]


def all_tasks(db) -> list[dict]:
    return [dict(row) for row in db.execute(
        "SELECT tasks.*, notes.title AS note_title, notes.company FROM tasks JOIN notes ON notes.id = note_id")]


def update_task(db, task_id: int, changes: dict) -> bool:
    names = [name for name in EDITABLE if name in changes]  # fixed names only, never the caller's
    sql = "UPDATE tasks SET " + ", ".join(f"{name} = :{name}" for name in names) + " WHERE id = :id"
    return db.execute(sql, {**changes, "id": task_id}).rowcount > 0


def delete(db, table: str, row_id: int) -> bool:
    assert table in ("notes", "tasks")
    return db.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,)).rowcount > 0
