"""event-api: what is on, and which seats are free. Read only."""
import uvicorn
from fastapi import HTTPException

from common import web

state = {}
app = web.create_app("SeatRush event API", state)


@app.get("/api/events")
def events():
    with state["pool"].connection() as c:
        return c.execute(
            "SELECT e.*, count(*) FILTER (WHERE s.status = 'free' OR (s.status = 'held' AND s.held_until < now())) "
            "AS free_seats, count(*) AS total_seats FROM events e JOIN seats s ON s.event_id = e.id "
            "WHERE e.id < 900 GROUP BY e.id ORDER BY e.id").fetchall()


@app.get("/api/events/{event_id}/seats")
def seats(event_id: int):
    with state["pool"].connection() as c:
        rows = c.execute(
            "SELECT label, CASE WHEN status = 'held' AND held_until < now() THEN 'free' ELSE status END AS status "
            "FROM seats WHERE event_id = %s ORDER BY left(label, 1), substr(label, 2)::int", (event_id,)).fetchall()
    if not rows:
        raise HTTPException(404, "no such event")
    return rows


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False)
