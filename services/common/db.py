"""Database connection and schema. In Azure the password is a file mounted from Key Vault."""
import logging
import os
import time
from pathlib import Path

from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id        INT PRIMARY KEY,
    name      TEXT NOT NULL,
    venue     TEXT NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    price     INT NOT NULL
);
CREATE TABLE IF NOT EXISTS seats (
    event_id   INT NOT NULL REFERENCES events(id),
    label      TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'free',   -- free | held | sold
    booking_id UUID,
    held_until TIMESTAMPTZ,
    PRIMARY KEY (event_id, label)
);
CREATE TABLE IF NOT EXISTS bookings (
    id          UUID PRIMARY KEY,
    event_id    INT NOT NULL,
    seat        TEXT NOT NULL,
    customer    TEXT NOT NULL,
    status      TEXT NOT NULL,                 -- held | paying | confirmed | failed | expired
    ticket_code TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS local_queue (       -- used only when QUEUE_BACKEND=postgres (your PC)
    id         BIGSERIAL PRIMARY KEY,
    queue      TEXT NOT NULL,
    body       TEXT NOT NULL,
    attempts   INT NOT NULL DEFAULT 0,
    visible_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

# id, name, venue, days from now, price, rows, seats per row
EVENTS = [
    (1, "Indie Night Live", "Harbour Hall", 14, 799, 8, 10),
    (2, "Stand-up Saturday", "The Loft", 21, 499, 6, 8),
    (3, "Stadium Tour (rush test)", "City Stadium", 45, 1999, 20, 25),
]


def _password() -> str:
    path = os.getenv("DB_PASSWORD_FILE")
    return Path(path).read_text().strip() if path else os.environ["DB_PASSWORD"]


def _init(pool: ConnectionPool) -> None:
    with pool.connection() as c:
        # the lock stops several services creating the tables at the same moment
        c.execute("SELECT pg_advisory_xact_lock(424242)")
        c.execute(SCHEMA)
        for eid, name, venue, days, price, rows, per_row in EVENTS:
            c.execute("INSERT INTO events VALUES (%s, %s, %s, now() + make_interval(days => %s), %s) "
                      "ON CONFLICT (id) DO NOTHING", (eid, name, venue, days, price))
            c.execute("INSERT INTO seats (event_id, label) "
                      "SELECT %s, chr(64 + r) || n FROM generate_series(1, %s) r, generate_series(1, %s) n "
                      "ON CONFLICT DO NOTHING", (eid, rows, per_row))


def connect() -> ConnectionPool:
    conninfo = make_conninfo(
        host=os.environ["DB_HOST"],
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=_password(),
        sslmode=os.getenv("DB_SSLMODE", "require"),
    )
    pool = ConnectionPool(conninfo, min_size=1, max_size=int(os.getenv("DB_POOL", "5")),
                          open=True, kwargs={"row_factory": dict_row})
    for _ in range(30):
        try:
            _init(pool)
            return pool
        except Exception as exc:  # database not up yet
            logging.warning("database not ready (%s), retrying", exc)
            time.sleep(2)
    raise RuntimeError("database not reachable")
