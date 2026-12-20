"""Things both APIs share: health checks, metrics and logging."""
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from common import db

REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "HTTP request time", ["method", "path"])


def create_app(title: str, state: dict, on_start=None) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    @asynccontextmanager
    async def lifespan(_):
        state["pool"] = db.connect()
        if on_start:
            on_start()
        yield
        state["pool"].close()

    app = FastAPI(title=title, lifespan=lifespan)

    @app.middleware("http")
    async def measure(request: Request, call_next):
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = route.path if route else "unknown"  # the template, so IDs do not create new series
            REQUESTS.labels(request.method, path, str(status)).inc()
            LATENCY.labels(request.method, path).observe(time.perf_counter() - start)

    @app.get("/healthz")
    def healthz():
        return {"status": "ok", "version": os.getenv("APP_VERSION", "dev"), "env": os.getenv("APP_ENV", "local")}

    @app.get("/readyz")
    def readyz():
        try:
            with state["pool"].connection(timeout=3) as c:
                c.execute("SELECT 1")
        except Exception as exc:
            raise HTTPException(503, "database not reachable") from exc
        return {"db": "ok"}

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app
