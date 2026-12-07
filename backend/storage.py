import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .engine import UNIVERSE

ROOT = Path(__file__).resolve().parents[1]
DB = os.getenv("DATABASE_URL")
pool = None

@contextmanager
def connection():
    global pool
    if DB:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
        if pool is None:
            pool = ConnectionPool(DB, kwargs={"row_factory": dict_row}, min_size=1, max_size=8, open=True)
        with pool.connection() as conn:
            yield lambda sql, params=(): conn.execute(sql.replace("?", "%s"), params)
    else:
        conn = sqlite3.connect(os.getenv("SQLITE_PATH", str(ROOT / ".local.sqlite")), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn.execute
        finally:
            conn.close()

def init():
    with connection() as execute:
        if DB:
            execute("SELECT pg_advisory_xact_lock(?)", (527_155_010_421,))
        for statement in (ROOT / "db/schema.sql").read_text().split(";"):
            if statement.strip():
                execute(statement)
        for stock in UNIVERSE.values():
            execute("""INSERT INTO stocks(ticker,name,sector,industry) VALUES(?,?,?,?)
                       ON CONFLICT(ticker) DO UPDATE SET
                       name=excluded.name,sector=excluded.sector,industry=excluded.industry
                       WHERE stocks.name<>excluded.name OR stocks.sector<>excluded.sector OR stocks.industry<>excluded.industry""",
                    tuple(stock[k] for k in ("ticker","name","sector","industry")))
