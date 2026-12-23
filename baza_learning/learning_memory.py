"""SQLite storage for Baza Learning Machine. Render Free storage is ephemeral."""
import os, sqlite3, threading
from contextlib import contextmanager
from pathlib import Path

_lock = threading.RLock()
_ready = set()
SCHEMA = (
"""CREATE TABLE IF NOT EXISTS bl_examples (
id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT NOT NULL, answer TEXT NOT NULL,
context TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT 'общее',
label INTEGER NOT NULL DEFAULT 1, source TEXT NOT NULL DEFAULT 'manual',
hash TEXT UNIQUE, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
"CREATE INDEX IF NOT EXISTS bl_examples_category ON bl_examples(category)",
"""CREATE TABLE IF NOT EXISTS bl_weights (
q TEXT NOT NULL, a TEXT NOT NULL, w REAL NOT NULL DEFAULT 0, PRIMARY KEY(q,a))""",
"""CREATE TABLE IF NOT EXISTS bl_history (
id INTEGER PRIMARY KEY AUTOINCREMENT, examples INTEGER, concepts INTEGER,
params INTEGER, changed INTEGER, loss REAL, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"""
)
def database_path():
    return os.environ.get("BAZA_SQLITE", "baza_learning.db")
def _connect():
    path=database_path()
    Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    conn=sqlite3.connect(path, timeout=30)
    conn.row_factory=sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn
def _initialize(conn,key):
    if key in _ready: return
    with _lock:
        if key in _ready: return
        for statement in SCHEMA: conn.execute(statement)
        conn.commit()
        _ready.add(key)
@contextmanager
def db():
    """Commit on success; rollback on any exception."""
    path=str(Path(database_path()).expanduser().resolve())
    conn=_connect()
    try:
        _initialize(conn,path)
        yield conn.execute
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
def export_database():
    """Portable JSON snapshot of all learning tables."""
    import json
    with db() as run:
        result={"format":"baza-learning-backup-v1","tables":{}}
        for table in ("bl_examples","bl_weights","bl_history"):
            result["tables"][table]=[dict(row) for row in run(f"SELECT * FROM {table}").fetchall()]
    return json.dumps(result,ensure_ascii=False,indent=2,default=str)
