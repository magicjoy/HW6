"""SQLite persistence with ownership attached to every user query."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3


class Store:
    def __init__(self, directory):
        Path(directory).mkdir(parents=True, exist_ok=True)
        self.path = str(Path(directory) / "meals.sqlite3")
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS meals (
                    id INTEGER PRIMARY KEY, owner TEXT NOT NULL, day TEXT NOT NULL,
                    slot TEXT NOT NULL, menu_id TEXT NOT NULL, UNIQUE(owner,day,slot));
                CREATE TABLE IF NOT EXISTS exclusions (
                    owner TEXT NOT NULL, menu_id TEXT NOT NULL, PRIMARY KEY(owner,menu_id));
                CREATE TABLE IF NOT EXISTS metrics (
                    owner TEXT NOT NULL, name TEXT NOT NULL, value INTEGER NOT NULL,
                    PRIMARY KEY(owner,name));
                CREATE TABLE IF NOT EXISTS llm_budget (
                    bucket INTEGER PRIMARY KEY, used INTEGER NOT NULL);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def records(self, owner, start, end):
        with self.connect() as db:
            rows = db.execute("SELECT id,day AS date,slot,menu_id FROM meals WHERE owner=? AND day BETWEEN ? AND ? ORDER BY day DESC, id",
                              (owner, start, end)).fetchall()
            return [dict(row) for row in rows]

    def save_meal(self, owner, day, slot, menu_id):
        with self.connect() as db:
            db.execute("INSERT INTO meals(owner,day,slot,menu_id) VALUES(?,?,?,?) ON CONFLICT(owner,day,slot) DO UPDATE SET menu_id=excluded.menu_id",
                       (owner, day, slot, menu_id))

    def delete_meal(self, owner, record_id):
        with self.connect() as db:
            return db.execute("DELETE FROM meals WHERE owner=? AND id=?", (owner, record_id)).rowcount > 0

    def edit_meal(self, owner, record_id, day, slot, menu_id):
        with self.connect() as db:
            return db.execute("UPDATE meals SET day=?,slot=?,menu_id=? WHERE owner=? AND id=?",
                              (day, slot, menu_id, owner, record_id)).rowcount > 0

    def take_llm_slot(self, timestamp, limit):
        """Global atomic budget; new cookies/restarts cannot reset provider usage."""
        bucket = int(timestamp // 3600)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM llm_budget WHERE bucket < ?", (bucket - 48,))
            db.execute("INSERT OR IGNORE INTO llm_budget VALUES(?,0)", (bucket,))
            return db.execute("UPDATE llm_budget SET used=used+1 WHERE bucket=? AND used<?", (bucket, limit)).rowcount == 1

    def excluded(self, owner):
        with self.connect() as db:
            return [r[0] for r in db.execute("SELECT menu_id FROM exclusions WHERE owner=? ORDER BY menu_id", (owner,))]

    def set_excluded(self, owner, menu_id, excluded):
        with self.connect() as db:
            if excluded:
                db.execute("INSERT OR IGNORE INTO exclusions VALUES(?,?)", (owner, menu_id))
            else:
                db.execute("DELETE FROM exclusions WHERE owner=? AND menu_id=?", (owner, menu_id))

    def metrics(self, owner):
        values = dict.fromkeys(("calls", "failures", "discarded", "fallbacks"), 0)
        with self.connect() as db:
            values.update({r[0]: r[1] for r in db.execute("SELECT name,value FROM metrics WHERE owner=?", (owner,))})
        return values

    def add_metrics(self, owner, values):
        with self.connect() as db:
            for name, value in values.items():
                db.execute("INSERT INTO metrics VALUES(?,?,?) ON CONFLICT(owner,name) DO UPDATE SET value=value+excluded.value", (owner, name, value))

    def healthy(self):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM meals LIMIT 1").fetchall() is not None
