"""The booking rules. Every function takes an open database connection (one transaction)."""
import secrets
import uuid

HOLD_SECONDS = 300


def hold_seat(c, event_id: int, seat: str, customer: str, hold_seconds: int = HOLD_SECONDS):
    """Reserve a seat. One UPDATE decides the winner, so two people can never both get it."""
    booking_id = uuid.uuid4()
    won = c.execute(
        "UPDATE seats SET status = 'held', booking_id = %s, held_until = now() + make_interval(secs => %s) "
        "WHERE event_id = %s AND label = %s "
        "AND (status = 'free' OR (status = 'held' AND held_until < now())) RETURNING label",
        (booking_id, hold_seconds, event_id, seat)).fetchone()
    if not won:
        return None
    return c.execute(
        "INSERT INTO bookings (id, event_id, seat, customer, status) VALUES (%s, %s, %s, %s, 'held') "
        "RETURNING *", (booking_id, event_id, seat, customer)).fetchone()


def get_booking(c, booking_id, lock: bool = False):
    sql = "SELECT * FROM bookings WHERE id = %s" + (" FOR UPDATE" if lock else "")
    return c.execute(sql, (booking_id,)).fetchone()


def start_payment(c, booking_id) -> bool:
    """Move held -> paying, only while the hold is still ours. A paying seat no longer expires."""
    booking = get_booking(c, booking_id, lock=True)
    if not booking or booking["status"] != "held":
        return False
    mine = c.execute(
        "UPDATE seats SET held_until = NULL WHERE event_id = %s AND label = %s AND booking_id = %s "
        "AND held_until >= now() RETURNING label",
        (booking["event_id"], booking["seat"], booking_id)).fetchone()
    if not mine:
        return False
    c.execute("UPDATE bookings SET status = 'paying' WHERE id = %s", (booking_id,))
    return True


def finish_payment(c, booking_id, success: bool) -> bool:
    """Apply the payment result once. A repeated message changes nothing."""
    booking = get_booking(c, booking_id, lock=True)
    if not booking or booking["status"] != "paying":
        return False
    if success:
        c.execute("UPDATE seats SET status = 'sold' WHERE booking_id = %s", (booking_id,))
        c.execute("UPDATE bookings SET status = 'confirmed' WHERE id = %s", (booking_id,))
    else:
        c.execute("UPDATE seats SET status = 'free', booking_id = NULL, held_until = NULL WHERE booking_id = %s",
                  (booking_id,))
        c.execute("UPDATE bookings SET status = 'failed' WHERE id = %s", (booking_id,))
    return True


def issue_ticket(c, booking_id):
    """Give a confirmed booking its code, once."""
    row = c.execute(
        "UPDATE bookings SET ticket_code = %s WHERE id = %s AND status = 'confirmed' AND ticket_code IS NULL "
        "RETURNING ticket_code", ("SR-" + secrets.token_hex(4).upper(), booking_id)).fetchone()
    return row["ticket_code"] if row else None


def release_expired(c) -> int:
    """Free seats whose holder never paid."""
    rows = c.execute(
        "WITH gone AS (UPDATE seats SET status = 'free', held_until = NULL "
        "              WHERE status = 'held' AND held_until < now() RETURNING booking_id) "
        "UPDATE bookings SET status = 'expired' WHERE id IN (SELECT booking_id FROM gone) AND status = 'held' "
        "RETURNING id").fetchall()
    return len(rows)
