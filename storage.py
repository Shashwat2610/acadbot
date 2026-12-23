"""Storage for chat history, question statistics and feedback.

Uses Postgres when DATABASE_URL is set (data survives redeploys), otherwise a local SQLite file.
"""
import logging
import os
import sqlite3
import time
from contextlib import closing

DB_PATH = os.environ.get("DATABASE_PATH") or os.path.join(os.path.dirname(__file__), "data", "acadbot.db")
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    import psycopg
    from psycopg.rows import dict_row
    Error = psycopg.Error
else:
    Error = sqlite3.Error

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, sid TEXT, role TEXT, message TEXT, intent TEXT, time TEXT);
CREATE INDEX IF NOT EXISTS history_sid ON history (sid);
CREATE TABLE IF NOT EXISTS questions (id INTEGER PRIMARY KEY, sid TEXT, q TEXT, intent TEXT, date TEXT);
CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY, vote TEXT, intent TEXT, q TEXT, date TEXT);
"""


class _Postgres:
    """Gives a psycopg connection the few sqlite3 methods used here."""

    def __init__(self):
        self.db = psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=10)

    def execute(self, sql, args=()):
        return self.db.execute(sql.replace("?", "%s"), args or None)

    def executemany(self, sql, rows):
        self.db.cursor().executemany(sql.replace("?", "%s"), rows)

    def __enter__(self):
        self.db.__enter__()  # commits or rolls back, then closes
        return self

    def __exit__(self, *exc):
        return self.db.__exit__(*exc)

    def close(self):
        self.db.close()


def _connect():
    if DATABASE_URL:
        return _Postgres()
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init():
    if DATABASE_URL:
        schema = SCHEMA.replace("id INTEGER PRIMARY KEY", "id BIGSERIAL PRIMARY KEY")
        with _Postgres() as db:
            db.execute("SELECT pg_advisory_xact_lock(1)")  # one worker creates the tables at a time
            for statement in filter(str.strip, schema.split(";")):
                db.execute(statement)
        return
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with closing(_connect()) as db:
        db.execute("PRAGMA journal_mode=WAL")  # readers don't block the writer
        db.executescript(SCHEMA)


def _repair(error):
    """Recreate missing tables; set a damaged file aside (never delete it) and start a new one."""
    message = str(error)
    if "not a database" in message or "malformed" in message:
        os.replace(DB_PATH, f"{DB_PATH}.damaged-{int(time.time())}")
        for suffix in ("-wal", "-shm"):
            if os.path.exists(DB_PATH + suffix):
                os.remove(DB_PATH + suffix)
    elif "no such table" not in message:
        raise error
    log.warning("Rebuilding the database after: %s", message)
    init()


def _transaction(work):
    """Run work(db) in one transaction, repairing a SQLite database once if needed."""
    if DATABASE_URL:
        with closing(_connect()) as db, db:
            return work(db)
    for attempt in (1, 2):
        try:
            with closing(_connect()) as db, db:
                return work(db)
        except sqlite3.DatabaseError as error:
            if attempt == 2:
                raise
            _repair(error)


def _run(sql, args=()):
    def work(db):
        cursor = db.execute(sql, args)
        return cursor.fetchall() if cursor.description else []  # writes return no rows
    return _transaction(work)


def add_exchange(sid, question, reply, intent, time_label, date):
    def work(db):
        db.executemany("INSERT INTO history (sid, role, message, intent, time) VALUES (?,?,?,?,?)",
                       [(sid, "user", question, None, time_label), (sid, "bot", reply, intent, time_label)])
        db.execute("INSERT INTO questions (sid, q, intent, date) VALUES (?,?,?,?)", (sid, question, intent, date))
        # keep each conversation bounded
        db.execute("DELETE FROM history WHERE sid=? AND id NOT IN "
                   "(SELECT id FROM history WHERE sid=? ORDER BY id DESC LIMIT 200)", (sid, sid))
    _transaction(work)


def history(sid):
    rows = _run("SELECT role, message, intent, time FROM history WHERE sid=? ORDER BY id", (sid,))
    return [{k: r[k] for k in r.keys() if r[k] is not None} for r in rows]


def clear(sid):
    _run("DELETE FROM history WHERE sid=?", (sid,))


def add_feedback(vote, intent, question, date):
    _run("INSERT INTO feedback (vote, intent, q, date) VALUES (?,?,?,?)", (vote, intent, question, date))


def analytics_rows():
    """Raw figures for the analytics report."""
    totals = _run("SELECT COUNT(*) AS total, COALESCE(SUM(CASE WHEN intent != 'invalid' THEN 1 ELSE 0 END), 0) AS matched, "
                  "COUNT(DISTINCT sid) AS users, MIN(date) AS first_use FROM questions")[0]
    return {
        "totals": totals,
        "intents": [(r["intent"], r["n"]) for r in _run("SELECT intent, COUNT(*) AS n FROM questions WHERE intent != 'invalid' "
                        "GROUP BY intent ORDER BY n DESC LIMIT 10")],
        "daily": {r["date"]: r["n"] for r in _run("SELECT date, COUNT(*) AS n FROM questions GROUP BY date")},
        "recent": [r["q"] for r in _run("SELECT q FROM questions ORDER BY id DESC LIMIT 500")],
        "missed": [r["q"] for r in _run("SELECT q FROM questions WHERE intent='invalid' ORDER BY id DESC LIMIT 300")],
        "votes": _run("SELECT intent, SUM(CASE WHEN vote='up' THEN 1 ELSE 0 END) AS up, SUM(CASE WHEN vote='down' THEN 1 ELSE 0 END) AS down FROM feedback GROUP BY intent"),
        "down": _run("SELECT intent, q, date FROM feedback WHERE vote='down' ORDER BY id DESC LIMIT 10"),
    }
