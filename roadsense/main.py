import json
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from .inference import Predictor
from .storage import Store

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("uvicorn.error")
Reading = Annotated[list[FiniteFloat], Field(min_length=6, max_length=6)]


class Location(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    latitude: FiniteFloat | None = Field(None, ge=-90, le=90)
    longitude: FiniteFloat | None = Field(None, ge=-180, le=180)

    @model_validator(mode="after")
    def paired(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Supply both coordinates or omit both")
        return self


class Window(Location):
    samples: list[Reading] = Field(min_length=100, max_length=100)


class Batch(Location):
    device_id: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,64}$")
    samples: list[Reading] = Field(min_length=1, max_length=1000)


class Detection(Location):
    id: int
    timestamp: str
    device_id: str | None
    prediction: Literal["POTHOLE", "NOT_POTHOLE"]
    pothole_probability: float
    not_pothole_probability: float


class BatchResult(BaseModel):
    buffered_samples: int
    results: list[Detection]


def create_app(model_dir=None, db_path=None):
    directory = Path(model_dir or os.getenv("ROADSENSE_MODEL_DIR", ROOT / "models"))
    store = Store(
        Path(db_path or os.getenv("ROADSENSE_DB", ROOT / "data" / "roadsense.sqlite3"))
    )

    @asynccontextmanager
    async def lifespan(app):
        store.initialize()
        with store.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS telemetry(
                device_id TEXT PRIMARY KEY, timestamp TEXT, samples TEXT)""")
        app.state.predictor = None
        try:
            app.state.predictor = Predictor(directory)
        except FileNotFoundError as exc:
            log.warning("Missing RoadSense artifact %s", exc.filename)
        except Exception:
            log.exception("Failed to validate RoadSense artifacts")
        yield

    app = FastAPI(title="RoadSense", version="1.0.0", lifespan=lifespan)
    origins = os.getenv(
        "ROADSENSE_ORIGINS",
        "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[x.strip() for x in origins.split(",")],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()[:10]
                ]
            },
        )

    @app.exception_handler(sqlite3.Error)
    async def database_error(request, exc):
        log.exception("SQLite operation failed")
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})

    def infer(samples):
        try:
            return app.state.predictor.predict(samples)
        except (FloatingPointError, OverflowError):
            raise HTTPException(422, "Sensor values exceed numeric range")
        except Exception:
            log.exception("Inference failed")
            raise HTTPException(500, "Inference failed")

    def process(payload, device=None):
        if app.state.predictor is None:
            raise HTTPException(
                503, "Model unavailable. Check both Joblib files and restart."
            )
        return store.process(payload, infer, device)

    @app.get("/health")
    def health():
        return {"status": "running", "model_loaded": app.state.predictor is not None}

    @app.post("/api/predict")
    def predict(payload: Window) -> Detection:
        results, _ = process(payload)
        return results[0]

    @app.post("/api/sensor-data")
    def ingest(payload: Batch) -> BatchResult:
        results, remaining = process(payload, payload.device_id)
        return {"results": results, "buffered_samples": remaining}

    @app.get("/api/history")
    def history(
        limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)
    ) -> list[Detection]:
        return store.history(limit, offset)

    @app.get("/api/statistics")
    def statistics() -> dict[str, int]:
        return store.statistics()

    @app.post("/api/telemetry")
    def record(payload: Batch):
        """Store a rolling preview independently of prediction windows."""
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute(
                "SELECT samples FROM telemetry WHERE device_id=?", (payload.device_id,)
            ).fetchone()
            rows = ((json.loads(prior[0]) if prior else []) + payload.samples)[-100:]
            db.execute(
                "INSERT OR REPLACE INTO telemetry VALUES (?,?,?)",
                (payload.device_id, datetime.now(UTC).isoformat(), json.dumps(rows)),
            )
        return {"accepted": len(payload.samples), "stored": len(rows)}

    @app.get("/api/telemetry")
    def latest():
        with store.connect() as db:
            row = db.execute(
                "SELECT * FROM telemetry ORDER BY timestamp DESC LIMIT 1"
            ).fetchone()
            if row:
                return {**dict(row), "samples": json.loads(row["samples"])}
        return None

    app.mount(
        "/", StaticFiles(directory=ROOT / "frontend", html=True), name="dashboard"
    )
    return app


app = create_app()
