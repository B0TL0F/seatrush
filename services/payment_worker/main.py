"""payment-worker: pretend to charge the card. No real money, no card data."""
import logging
import os
import random
import signal
import time

from prometheus_client import Counter, Histogram, start_http_server

from common import bookings, db, queue

PAYMENTS = Counter("payments_total", "Processed payments", ["result"])
DURATION = Histogram("payment_duration_seconds", "Time to process a payment")
running = True


def stop(*_):
    global running
    running = False  # finish the current message, then exit


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, stop)
    pool = db.connect()
    q = queue.make_queue(pool)
    start_http_server(9000)
    delay = float(os.getenv("PAYMENT_DELAY_SECONDS", "1"))
    fail_rate = float(os.getenv("PAYMENT_FAIL_RATE", "0.05"))

    def handle(message):
        booking_id = message["booking_id"]
        with DURATION.time():
            time.sleep(delay)  # stands for the call to a payment company
            success = random.random() >= fail_rate
            with pool.connection() as c:
                changed = bookings.finish_payment(c, booking_id, success)
                current = bookings.get_booking(c, booking_id)
            # sent again on a retry if it failed last time; the ticket worker ignores duplicates
            if current and current["status"] == "confirmed" and not current["ticket_code"]:
                q.send("tickets", message)
        if changed:
            PAYMENTS.labels("success" if success else "failed").inc()
            logging.info("payment %s for booking %s", "ok" if success else "FAILED", booking_id)

    logging.info("payment worker started")
    while running:
        try:
            if not q.receive_one("payments", handle):
                time.sleep(1)
        except Exception:
            logging.exception("queue error")
            time.sleep(5)


if __name__ == "__main__":
    main()
