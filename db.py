"""Дерекқор қабаты: PostgreSQL (негізгі) және SQLite (жылдам демо, тесттер).

DATABASE_URL=postgresql://user:pass@localhost:5432/labprokat  -> PostgreSQL (psycopg 3)
DATABASE_URL бос болса                                          -> labprokat.db (SQLite)
Сұраныстар «?» белгісімен жазылады; PostgreSQL үшін «%s»-ке ауыстырылады.
"""
import os, sqlite3, datetime as dt

def _load_env():
    """.env файлы болса, ішіндегі айнымалыларды оқиды (python-dotenv керек емес)."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8-sig"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())
_load_env()
URL = os.environ.get("DATABASE_URL", "").strip()
IS_PG = URL.startswith("postgres")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id {pk},
    full_name VARCHAR(120) NOT NULL,
    group_code VARCHAR(40),
    email VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'student' CHECK (role IN ('student','lab','admin')),
    lang VARCHAR(2) NOT NULL DEFAULT 'kk',
    created_at {ts}
);
CREATE TABLE IF NOT EXISTS equipment (
    id {pk},
    name_kk VARCHAR(160) NOT NULL,
    name_ru VARCHAR(160) NOT NULL,
    category VARCHAR(60) NOT NULL,
    description TEXT,
    inv_number VARCHAR(40),
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    archived SMALLINT NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bookings (
    id {pk},
    user_id INTEGER NOT NULL REFERENCES users(id),
    equipment_id INTEGER NOT NULL REFERENCES equipment(id),
    date_from DATE NOT NULL,
    date_to DATE NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('booked','cancelled','issued','returned','lost')),
    due_date DATE,
    issued_at {tsn},
    issued_by INTEGER REFERENCES users(id),
    returned_at {tsn},
    returned_by INTEGER REFERENCES users(id),
    condition_note TEXT,
    created_at {ts},
    CHECK (date_to >= date_from)
);
CREATE INDEX IF NOT EXISTS ix_bookings_equipment ON bookings(equipment_id, status);
CREATE INDEX IF NOT EXISTS ix_bookings_user ON bookings(user_id);
CREATE TABLE IF NOT EXISTS audit_log (
    id {pk},
    user_id INTEGER REFERENCES users(id),
    action VARCHAR(40) NOT NULL,
    object_type VARCHAR(30),
    object_id INTEGER,
    details TEXT,
    created_at {ts}
);
CREATE INDEX IF NOT EXISTS ix_audit_created ON audit_log(created_at);
"""

def schema_sql(pg=None):
    if (IS_PG if pg is None else pg):
        return SCHEMA.format(pk="SERIAL PRIMARY KEY", ts="TIMESTAMP NOT NULL DEFAULT now()", tsn="TIMESTAMP")
    return SCHEMA.format(pk="INTEGER PRIMARY KEY AUTOINCREMENT", ts="TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP", tsn="TEXT")


class DB:
    """Бір сұранысқа бір қосылым. Транзакция: with db.tx(): ..."""
    def __init__(self, url=None):
        self.url = url or URL or ""
        self.pg = self.url.startswith("postgres")
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            self.con = psycopg.connect(self.url, row_factory=dict_row)
        else:
            path = self.url.replace("sqlite:///", "") if self.url else os.path.join(os.path.dirname(__file__), "labprokat.db")
            self.con = sqlite3.connect(path, isolation_level=None, timeout=10)
            self.con.row_factory = sqlite3.Row
            self.con.execute("PRAGMA foreign_keys = ON")

    def _q(self, sql):
        return sql.replace("?", "%s") if self.pg else sql

    def all(self, sql, *args):
        cur = self.con.execute(self._q(sql), args)
        return [dict(r) for r in cur.fetchall()]

    def one(self, sql, *args):
        r = self.all(sql, *args)
        return r[0] if r else None

    def run(self, sql, *args):
        if self.pg and sql.lstrip().upper().startswith("INSERT"):
            row = self.con.execute(self._q(sql) + " RETURNING id", args).fetchone()
            if not self._in_tx: self.con.commit()
            return row["id"]
        cur = self.con.execute(self._q(sql), args)
        if self.pg and not self._in_tx: self.con.commit()
        return None if self.pg else cur.lastrowid

    _in_tx = False
    def tx(self):
        db = self
        class _T:
            def __enter__(s):
                if db.pg: db.con.commit()   # алдыңғы оқу транзакциясын жабу
                db._in_tx = True
                if not db.pg: db.con.execute("BEGIN IMMEDIATE")   # SQLite: жазуды бірден бұғаттау
            def __exit__(s, et, ev, tb):
                db._in_tx = False
                if et: db.con.rollback()
                else: db.con.commit()
        return _T()

    def lock_equipment(self, equipment_id):
        """US-06: соңғы данаға қатар бронь болмауы үшін жабдық жолын бұғаттау (тек транзакция ішінде)."""
        if self.pg:
            self.con.execute("SELECT id FROM equipment WHERE id = %s FOR UPDATE", (equipment_id,))

    def script(self, sql):
        if self.pg:
            for stmt in [s for s in sql.split(";") if s.strip()]:
                self.con.execute(stmt)
            self.con.commit()
        else:
            self.con.executescript(sql)

    def close(self):
        self.con.close()


# --- күн көмекшілері: PostgreSQL date/datetime қайтарады, SQLite — жол ---
def as_date(v):
    if v is None or isinstance(v, dt.date) and not isinstance(v, dt.datetime): return v
    if isinstance(v, dt.datetime): return v.date()
    return dt.date.fromisoformat(str(v)[:10])

def fmt_date(v):
    d = as_date(v)
    return d.strftime("%d.%m.%Y") if d else ""

def fmt_ts(v):
    if v is None: return ""
    if isinstance(v, str): v = dt.datetime.fromisoformat(v.replace("Z", ""))
    return v.strftime("%d.%m.%Y %H:%M")
