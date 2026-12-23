"""PostgreSQL backend for Baza Learning Machine: same db()/run() interface."""
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path

MIGRATIONS = Path(__file__).with_name("migrations")
_lock = threading.Lock()
_ready = False


class Row:
    """Like sqlite3.Row: row[0], row["answer"], unpacking, dict(row)."""

    def __init__(self, names, values):
        self._names, self._values = names, tuple(values)

    def __getitem__(self, key):
        if isinstance(key, str):
            return self._values[self._names.index(key)]
        return self._values[key]

    def keys(self):
        return list(self._names)

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)


class Result(list):
    """Usable as a list of rows or as a cursor."""

    def __init__(self, rows=(), rowcount=-1):
        super().__init__(rows)
        self.rowcount, self._pos = rowcount, 0

    def fetchone(self):
        if self._pos >= len(self):
            return None
        self._pos += 1
        return self[self._pos - 1]

    def fetchall(self):
        rest = self[self._pos:]
        self._pos = len(self)
        return rest

    @property
    def lastrowid(self):
        raise NotImplementedError("PostgreSQL: use INSERT ... RETURNING id")


def translate(sql, has_params):
    """Translate SQLite placeholders and INSERT OR IGNORE to PostgreSQL."""
    sql = sql.strip().rstrip(";")
    if re.match(r"(?i)insert\s+or\s+replace\b", sql):
        raise ValueError("Rewrite INSERT OR REPLACE as INSERT ... ON CONFLICT")
    sql, ignored = re.subn(r"(?i)^insert\s+or\s+ignore\b", "INSERT", sql)
    if ignored:
        sql += " ON CONFLICT DO NOTHING"
    if not has_params:
        return sql
    parts = re.split(r"""('(?:[^']|'')*'|"(?:[^"]|"")*")""", sql.replace("%", "%%"))
    parts[::2] = [part.replace("?", "%s") for part in parts[::2]]
    return "".join(parts)


def _connect(retries=4, delay=0.5):
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    import psycopg

    for attempt in range(retries + 1):
        try:
            return psycopg.connect(url, connect_timeout=10)
        except psycopg.OperationalError:
            if attempt == retries:
                raise
            time.sleep(delay * 2 ** attempt)


def _runner(cursor):
    def run(sql, params=(), many=False):
        if many:
            cursor.executemany(translate(sql, True), list(params))
            return Result(rowcount=cursor.rowcount)
        cursor.execute(translate(sql, bool(params)), params or None)
        if cursor.description is None:
            return Result(rowcount=cursor.rowcount)
        names = [column[0] for column in cursor.description]
        return Result((Row(names, values) for values in cursor.fetchall()), cursor.rowcount)
    return run


def migrate():
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(726001)")
            cur.execute("CREATE TABLE IF NOT EXISTS bl_migrations (name TEXT PRIMARY KEY)")
            cur.execute("SELECT name FROM bl_migrations")
            done = {row[0] for row in cur.fetchall()}
            for path in sorted(MIGRATIONS.glob("*.sql")):
                if path.name in done:
                    continue
                for statement in path.read_text(encoding="utf-8").split(";"):
                    if statement.strip():
                        cur.execute(statement)
                cur.execute("INSERT INTO bl_migrations (name) VALUES (%s)", (path.name,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def db():
    """One transaction: commit on success, rollback on any error."""
    global _ready
    if not _ready:
        with _lock:
            if not _ready:
                migrate()
                _ready = True
    conn = _connect()
    try:
        with conn.cursor() as cur:
            yield _runner(cur)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
