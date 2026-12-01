import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent


def connect(reader=False):
    key = "EDS_READ_DSN" if reader else "EDS_WRITE_DSN"
    dsn = os.environ.get(key)
    if not dsn:
        raise RuntimeError(f"Atur variabel lingkungan {key} terlebih dahulu.")
    return psycopg.connect(dsn, row_factory=dict_row, options="-c search_path=eds")


def query(sql, params=None):
    with connect(reader=True) as conn:
        return conn.execute(sql, params).fetchall()


def initialize():
    with connect() as conn:
        for name in ("schema.sql", "analytics.sql"):
            conn.execute((ROOT / name).read_text(encoding="utf-8"))
