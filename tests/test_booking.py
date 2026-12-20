"""Booking rules against a real PostgreSQL (docker compose up -d db)."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services"))
for key, value in {"DB_HOST": "127.0.0.1", "DB_PORT": "5433", "DB_NAME": "seatrush", "DB_USER": "seatrush",
                   "DB_PASSWORD": "local-only-password", "DB_SSLMODE": "disable", "DB_POOL": "20"}.items():
    os.environ.setdefault(key, value)

from common import bookings, db, queue  # noqa: E402

EVENT = 900  # a private event (hidden from the site) so tests never touch the demo data


@pytest.fixture(scope="module")
def pool():
    p = db.connect()
    yield p
    with p.connection() as c:
        c.execute("DELETE FROM bookings WHERE event_id = %s", (EVENT,))
        c.execute("DELETE FROM seats WHERE event_id = %s", (EVENT,))
        c.execute("DELETE FROM events WHERE id = %s", (EVENT,))
        c.execute("DELETE FROM local_queue WHERE queue LIKE 'test%%'")
    p.close()


@pytest.fixture(autouse=True)
def fresh_seats(pool):
    with pool.connection() as c:
        c.execute("INSERT INTO events VALUES (%s, 'Test', 'Test', now(), 1) ON CONFLICT DO NOTHING", (EVENT,))
        c.execute("DELETE FROM seats WHERE event_id = %s", (EVENT,))
        c.execute("INSERT INTO seats (event_id, label) VALUES (%s, 'A1')", (EVENT,))


def hold(pool, seconds=300):
    with pool.connection() as c:
        return bookings.hold_seat(c, EVENT, "A1", "tester", seconds)


def run(pool, fn, *args):
    with pool.connection() as c:
        return fn(c, *args)


def seat_status(pool):
    with pool.connection() as c:
        return c.execute("SELECT status FROM seats WHERE event_id = %s", (EVENT,)).fetchone()["status"]


def test_100_people_one_seat_one_winner(pool):
    with ThreadPoolExecutor(max_workers=20) as ex:
        results = list(ex.map(lambda _: hold(pool), range(100)))
    assert sum(r is not None for r in results) == 1


def test_pay_then_ticket_once(pool):
    b = hold(pool)
    assert run(pool, bookings.start_payment, b["id"])
    assert not run(pool, bookings.start_payment, b["id"])          # double click
    assert run(pool, bookings.finish_payment, b["id"], True)
    assert not run(pool, bookings.finish_payment, b["id"], False)  # repeated message
    assert seat_status(pool) == "sold"
    assert run(pool, bookings.issue_ticket, b["id"]).startswith("SR-")
    assert run(pool, bookings.issue_ticket, b["id"]) is None


def test_failed_payment_frees_the_seat(pool):
    b = hold(pool)
    run(pool, bookings.start_payment, b["id"])
    run(pool, bookings.finish_payment, b["id"], False)
    assert seat_status(pool) == "free"
    assert hold(pool) is not None


def test_expired_hold_cannot_pay_and_is_released(pool):
    b = hold(pool, seconds=-1)
    assert not run(pool, bookings.start_payment, b["id"])
    assert run(pool, bookings.release_expired) >= 1
    assert seat_status(pool) == "free"


def test_paying_seat_never_expires(pool):
    b = hold(pool)
    run(pool, bookings.start_payment, b["id"])
    run(pool, bookings.release_expired)
    assert hold(pool) is None


def test_queue_retries_then_dead_letters(pool):
    q = queue.PostgresQueue(pool)
    q.send("test-q", {"n": 1})

    def broken(_):
        raise ValueError("boom")

    for _ in range(queue.MAX_ATTEMPTS):
        assert q.receive_one("test-q", broken)
        with pool.connection() as c:
            c.execute("UPDATE local_queue SET visible_at = now() WHERE queue = 'test-q'")
    assert not q.receive_one("test-q", broken)
    with pool.connection() as c:
        assert c.execute("SELECT count(*) AS n FROM local_queue WHERE queue = 'test-q-dead'").fetchone()["n"] == 1


def test_many_payments_with_a_tiny_pool(pool):
    """Regression: paying must not need a second connection, or the pool deadlocks under load."""
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    seats = [f"B{n}" for n in range(1, 21)]
    ids = []
    with pool.connection() as c:
        for seat in seats:
            c.execute("INSERT INTO seats (event_id, label) VALUES (%s, %s)", (EVENT, seat))
            ids.append(bookings.hold_seat(c, EVENT, seat, "tester")["id"])

    with ConnectionPool(pool.conninfo, min_size=1, max_size=2, timeout=5, kwargs={"row_factory": dict_row},
                        open=True) as small:
        q = queue.PostgresQueue(small)

        def pay(booking_id):
            with small.connection() as c:
                assert bookings.start_payment(c, booking_id)
                q.send("test-pay", {"booking_id": str(booking_id)}, conn=c)

        with ThreadPoolExecutor(max_workers=10) as ex:
            list(ex.map(pay, ids))
