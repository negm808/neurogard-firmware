from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.initialize()

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def initialize(self):
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS sensor_readings(id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, sequence INTEGER,
                timestamp TEXT NOT NULL, received_at TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS readings_latest ON sensor_readings(timestamp DESC);
            CREATE TABLE IF NOT EXISTS gps_history(id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, timestamp TEXT NOT NULL,
                received_at TEXT NOT NULL, latitude REAL, longitude REAL, fix_valid INTEGER NOT NULL, satellites INTEGER, hdop REAL);
            CREATE INDEX IF NOT EXISTS gps_latest ON gps_history(timestamp DESC);
            CREATE TABLE IF NOT EXISTS events(event_id TEXT PRIMARY KEY, device_id TEXT NOT NULL, event_type TEXT NOT NULL,
                timestamp TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, event_key TEXT NOT NULL, category TEXT NOT NULL,
                message TEXT NOT NULL, created_at TEXT NOT NULL, acknowledged_at TEXT, acknowledged_by TEXT);
            CREATE INDEX IF NOT EXISTS alerts_latest ON alerts(created_at DESC);
            CREATE TABLE IF NOT EXISTS devices(device_id TEXT NOT NULL, component TEXT NOT NULL, connected INTEGER NOT NULL,
                details TEXT NOT NULL, timestamp TEXT NOT NULL, PRIMARY KEY(device_id,component));
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)
            gps_columns = {row[1] for row in db.execute("PRAGMA table_info(gps_history)")}
            if "hdop" not in gps_columns:
                db.execute("ALTER TABLE gps_history ADD COLUMN hdop REAL")

    def save_reading(self, payload: dict[str, Any]):
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self.connect() as db:
            db.execute("INSERT INTO sensor_readings(device_id,sequence,timestamp,received_at,payload) VALUES(?,?,?,?,?)",
                       (payload["device_id"], payload.get("sequence"), payload["timestamp"], now, json.dumps(payload)))

    def latest_reading(self):
        with self.connect() as db:
            row = db.execute("SELECT payload,received_at FROM sensor_readings ORDER BY id DESC LIMIT 1").fetchone()
        return {"reading": json.loads(row["payload"]), "received_at": row["received_at"]} if row else None

    def save_gps(self, payload: dict[str, Any]):
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self.connect() as db:
            db.execute("INSERT INTO gps_history(device_id,timestamp,received_at,latitude,longitude,fix_valid,satellites,hdop) VALUES(?,?,?,?,?,?,?,?)",
                       (payload["device_id"], payload["timestamp"], now, payload.get("latitude"), payload.get("longitude"),
                        int(payload["fix_valid"]), payload.get("satellites"), payload.get("hdop")))

    def latest_gps(self):
        with self.connect() as db:
            row = db.execute("SELECT * FROM gps_history ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def latest_valid_gps(self):
        """Return the newest GPS fix containing real coordinates, even after fix loss."""
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM gps_history WHERE fix_valid=1 AND latitude IS NOT NULL "
                "AND longitude IS NOT NULL ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def add_event(self, event_id: str, device_id: str, event_type: str, timestamp: str, payload: dict[str, Any]) -> bool:
        with self._lock, self.connect() as db:
            cur = db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?,?)",
                             (event_id, device_id, event_type, timestamp, json.dumps(payload)))
        return cur.rowcount == 1

    def add_alert(self, key: str, category: str, message: str, dedupe_seconds: int) -> bool:
        now = datetime.now(timezone.utc)
        cutoff = (now - timedelta(seconds=dedupe_seconds)).isoformat()
        with self._lock, self.connect() as db:
            if db.execute("SELECT 1 FROM alerts WHERE event_key=? AND created_at>=?", (key, cutoff)).fetchone():
                return False
            db.execute("INSERT INTO alerts(event_key,category,message,created_at) VALUES(?,?,?,?)",
                       (key, category, message, now.isoformat()))
        return True

    def list_alerts(self, limit: int = 100):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,))]

    def acknowledge_alert(self, alert_id: int, by: str):
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self.connect() as db:
            cur = db.execute("UPDATE alerts SET acknowledged_at=?,acknowledged_by=? WHERE id=? AND acknowledged_at IS NULL",
                             (now, by, alert_id))
        return cur.rowcount == 1

    def save_device(self, payload: dict[str, Any]):
        with self._lock, self.connect() as db:
            db.execute("INSERT INTO devices VALUES(?,?,?,?,?) ON CONFLICT(device_id,component) DO UPDATE SET connected=excluded.connected,details=excluded.details,timestamp=excluded.timestamp",
                       (payload["device_id"], payload["component"], int(payload["connected"]),
                        json.dumps(payload["details"]), payload["timestamp"]))

    def list_devices(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM devices ORDER BY device_id,component")]

    def put_setting(self, key: str, value: dict[str, Any]):
        with self._lock, self.connect() as db:
            db.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (key, json.dumps(value, ensure_ascii=False)))

    def get_setting(self, key: str):
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None
