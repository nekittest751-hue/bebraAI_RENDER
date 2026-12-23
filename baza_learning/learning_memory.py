"""PostgreSQL storage for Baza Learning Machine; SQLite is for local development."""
import os, sqlite3, threading
from contextlib import contextmanager

SCHEMA = [
 """CREATE TABLE IF NOT EXISTS bl_examples(id {pk}, question TEXT NOT NULL, answer TEXT NOT NULL, context TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT 'общее', label INTEGER NOT NULL DEFAULT 1, source TEXT NOT NULL DEFAULT 'manual', hash TEXT NOT NULL UNIQUE, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
 "CREATE TABLE IF NOT EXISTS bl_weights(q TEXT, a TEXT, w REAL NOT NULL, PRIMARY KEY(q,a))",
 """CREATE TABLE IF NOT EXISTS bl_history(id {pk}, examples INTEGER, concepts INTEGER, params INTEGER, changed INTEGER, loss REAL, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"""
]
_lock, _ready = threading.RLock(), set()

@contextmanager
def db():
    url=os.getenv("DATABASE_URL","")
    if not url and os.getenv("RENDER"):
        raise RuntimeError("На Render нужна переменная DATABASE_URL")
    if url:
        import psycopg
        con=psycopg.connect(url); key=url; pk="SERIAL PRIMARY KEY"
    else:
        key=os.getenv("BAZA_SQLITE","baza_learning.db")
        con=sqlite3.connect(key,timeout=30); pk="INTEGER PRIMARY KEY AUTOINCREMENT"
    cur=con.cursor()
    def run(sql,params=(),many=False):
        if url: sql=sql.replace("?","%s")
        (cur.executemany if many else cur.execute)(sql,params)
        return cur
    try:
        with _lock:
            if key not in _ready:
                for statement in SCHEMA: run(statement.format(pk=pk))
                con.commit(); _ready.add(key)
        yield run
        con.commit()
    except Exception:
        con.rollback(); raise
    finally:
        con.close()
