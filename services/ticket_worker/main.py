"""ticket-worker: issue ticket codes, and free seats that were held but never paid."""
import logging
import signal
import time

from prometheus_client import Counter, Gauge, start_http_server

from common import bookings, db, queue

TICKETS = Counter("tickets_issued_total", "Tickets issued")
EXPIRED = Counter("holds_expired_total", "Holds released because nobody paid")
STUCK = Gauge("bookings_stuck_paying", "Bookings waiting for payment for more than 2 minutes after the hold ended")
running = True


def stop(*_):
    global running
    running = False


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, stop)
    pool = db.connect()
    q = queue.make_queue(pool)
    start_http_server(9000)

    def handle(message):
        with pool.connection() as c:
            code = bookings.issue_ticket(c, message["booking_id"])
        if code:
            TICKETS.inc()
            logging.info("ticket %s issued for booking %s", code, message["booking_id"])

    logging.info("ticket worker started")
    last_sweep = 0.0
    while running:
        try:
            if time.monotonic() - last_sweep > 15:
                last_sweep = time.monotonic()
                with pool.connection() as c:
                    released = bookings.release_expired(c)
                    STUCK.set(c.execute(
                        "SELECT count(*) AS n FROM bookings WHERE status = 'paying' "
                        "AND created_at < now() - make_interval(secs => %s)", (bookings.HOLD_SECONDS + 120,)).fetchone()["n"])
                if released:
                    EXPIRED.inc(released)
                    logging.info("released %s expired holds", released)
            if not q.receive_one("tickets", handle):
                time.sleep(1)
        except Exception:
            logging.exception("worker error")
            time.sleep(5)


if __name__ == "__main__":
    main()
