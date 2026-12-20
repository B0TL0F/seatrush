"""booking-api: hold a seat, start the payment, report the booking."""
import os
import uuid

import uvicorn
from fastapi import HTTPException
from prometheus_client import Counter
from pydantic import BaseModel, Field

from common import bookings, queue, web

HOLDS = Counter("seat_holds_total", "Attempts to hold a seat", ["result"])
state = {}
app = web.create_app("SeatRush booking API", state,
                     on_start=lambda: state.update(queue=queue.make_queue(state["pool"])))


class NewBooking(BaseModel):
    event_id: int
    seat: str = Field(pattern=r"^[A-Z][0-9]{1,2}$")
    customer: str = Field(min_length=1, max_length=80)


@app.post("/api/bookings", status_code=201)
def create(new: NewBooking):
    seconds = int(os.getenv("HOLD_SECONDS", bookings.HOLD_SECONDS))
    with state["pool"].connection() as c:
        booking = bookings.hold_seat(c, new.event_id, new.seat, new.customer, seconds)
    if not booking:
        HOLDS.labels("taken").inc()
        raise HTTPException(409, "that seat is not available")
    HOLDS.labels("held").inc()
    return booking


@app.get("/api/bookings/{booking_id}")
def read(booking_id: uuid.UUID):
    with state["pool"].connection() as c:
        booking = bookings.get_booking(c, booking_id)
    if not booking:
        raise HTTPException(404, "no such booking")
    return booking


@app.post("/api/bookings/{booking_id}/pay", status_code=202)
def pay(booking_id: uuid.UUID):
    # one transaction: if the message cannot be sent, the booking stays 'held'
    with state["pool"].connection() as c:
        if not bookings.start_payment(c, booking_id):
            raise HTTPException(409, "this booking cannot be paid (expired, paid or unknown)")
        state["queue"].send("payments", {"booking_id": str(booking_id)}, conn=c)
    return {"status": "paying"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False)
