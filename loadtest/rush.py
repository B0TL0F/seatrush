#!/usr/bin/env python3
"""A ticket sale opens: many buyers at once. Standard library only.

    python loadtest/rush.py --buyers 300
    python loadtest/rush.py --one-seat        # everyone wants the same seat
"""
import argparse
import json
import random
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor


def call(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}
    except OSError:
        return 0, {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8090")
    ap.add_argument("--event", type=int, default=3)
    ap.add_argument("--buyers", type=int, default=200)
    ap.add_argument("--threads", type=int, default=50)
    ap.add_argument("--one-seat", action="store_true")
    args = ap.parse_args()

    status, seats = call(f"{args.url}/api/events/{args.event}/seats")
    if status != 200:
        raise SystemExit(f"cannot read seats (HTTP {status})")
    free = [s["label"] for s in seats if s["status"] == "free"]
    if not free:
        raise SystemExit("no free seats left: docker compose down -v resets the data")
    target = free[0]

    def buyer(n):
        seat = target if args.one_seat else random.choice(free)
        code, booking = call(f"{args.url}/api/bookings",
                             {"event_id": args.event, "seat": seat, "customer": f"buyer-{n}"})
        if code != 201:
            return "seat taken" if code == 409 else f"error {code}"
        code, _ = call(f"{args.url}/api/bookings/{booking['id']}/pay", {})
        return "payment started" if code == 202 else f"error {code}"

    start = time.time()
    with ThreadPoolExecutor(args.threads) as ex:
        result = Counter(ex.map(buyer, range(args.buyers)))
    print(f"{args.buyers} buyers in {time.time() - start:.1f}s")
    for k, v in result.most_common():
        print(f"  {k}: {v}")
    if args.one_seat:
        print("PASS: exactly one buyer got the seat" if result["payment started"] == 1 else "FAIL")


if __name__ == "__main__":
    main()
