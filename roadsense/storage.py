import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime


class Store:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS detections(
                    id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL,
                    device_id TEXT, prediction TEXT NOT NULL,
                    pothole_probability REAL NOT NULL,
                    not_pothole_probability REAL NOT NULL,
                    latitude REAL, longitude REAL
                );
                CREATE TABLE IF NOT EXISTS buffers(
                    device_id TEXT PRIMARY KEY, samples TEXT NOT NULL
                );
            """)

    def process(self, payload, predict, device=None):
        with self.connect() as db:
            samples = payload.samples
            if device is not None:
                # Serialize read/append/consume across concurrent workers.
                db.execute("BEGIN IMMEDIATE")
                previous = db.execute(
                    "SELECT samples FROM buffers WHERE device_id=?", (device,)
                ).fetchone()
                if previous:
                    samples = json.loads(previous[0]) + samples
            count, remainder = divmod(len(samples), 100)
            results = []
            for i in range(count):
                record = predict(samples[i * 100 : (i + 1) * 100])
                record.update(
                    timestamp=datetime.now(UTC).isoformat(),
                    device_id=device,
                    latitude=payload.latitude,
                    longitude=payload.longitude,
                )
                record["id"] = db.execute(
                    """
                    INSERT INTO detections(timestamp, device_id, prediction, pothole_probability,
                        not_pothole_probability, latitude, longitude)
                    VALUES (:timestamp,:device_id,:prediction,:pothole_probability,
                        :not_pothole_probability,:latitude,:longitude)
                """,
                    record,
                ).lastrowid
                results.append(record)
            if device is not None:
                if remainder:
                    db.execute(
                        "INSERT OR REPLACE INTO buffers VALUES (?,?)",
                        (device, json.dumps(samples[count * 100 :])),
                    )
                else:
                    db.execute("DELETE FROM buffers WHERE device_id=?", (device,))
            return results, remainder

    def history(self, limit, offset):
        with self.connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM detections ORDER BY id DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                )
            ]

    def statistics(self):
        with self.connect() as db:
            return dict(
                db.execute("""SELECT count(*) AS predictions,
                count(*) FILTER (WHERE prediction='POTHOLE') AS pothole_detections FROM detections""").fetchone()
            )
