from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Database
from app.geofencing import GeofenceTracker, haversine_meters
from app.main import create_app


def make_client(tmp_path):
    settings = Settings(database_path=tmp_path / "test.sqlite3", device_token="test-token", admin_token="admin-token", geofence_debounce_count=2)
    app = create_app(settings, Database(settings.database_path))
    return TestClient(app), settings


def test_haversine_and_geofence_hysteresis():
    assert 110_000 < haversine_meters(0, 0, 1, 0) < 112_000
    tracker = GeofenceTracker(debounce_count=2)
    assert tracker.observe(100, 100, 10) is None
    assert tracker.observe(100, 100, 10) is None  # first fix establishes baseline
    assert tracker.observe(120, 100, 10) is None
    assert tracker.observe(120, 100, 10) == "exited"
    assert tracker.observe(80, 100, 10) is None
    assert tracker.observe(80, 100, 10) == "entered"


def test_sensor_auth_validation_and_latest(tmp_path):
    client, _ = make_client(tmp_path)
    admin = {"X-Admin-Token": "admin-token"}
    payload = {"device_id": "pico-01", "sequence": 7, "timestamp": datetime.now(timezone.utc).isoformat(),
               "heart_rate_bpm": 72, "spo2_percent": 97, "valid": {"heart_rate": True}}
    assert client.post("/api/v1/sensors/measurements", json=payload).status_code == 401
    result = client.post("/api/v1/sensors/measurements", json=payload, headers={"X-Device-Token": "test-token"})
    assert result.status_code == 200 and result.json()["accepted"]
    assert client.get("/api/v1/sensors/latest", headers=admin).json()["reading"]["sequence"] == 7
    payload["spo2_percent"] = 500
    assert client.post("/api/v1/sensors/measurements", json=payload, headers={"X-Device-Token": "test-token"}).status_code == 422


def test_safe_zone_alert_dedup_and_acknowledgment(tmp_path):
    client, _ = make_client(tmp_path)
    headers = {"X-Device-Token": "test-token"}
    admin = {"X-Admin-Token": "admin-token"}
    assert client.put("/api/v1/config/safe-zone", json={"latitude": 0, "longitude": 0, "radius_meters": 100, "hysteresis_meters": 1}, headers=admin).status_code == 200
    def gps(lat):
        return {"device_id": "pico-01", "timestamp": datetime.now(timezone.utc).isoformat(), "latitude": lat,
                "longitude": 0, "fix_valid": True, "satellites": 8}
    client.post("/api/v1/gps", json=gps(0), headers=headers)
    first = client.post("/api/v1/gps", json=gps(0), headers=headers).json()
    assert first["geofence_event"] is None
    client.post("/api/v1/gps", json=gps(0.002), headers=headers)
    exited = client.post("/api/v1/gps", json=gps(0.002), headers=headers).json()
    assert exited["geofence_event"] == "exited"
    alerts = client.get("/api/v1/alerts", headers=admin).json()["alerts"]
    assert len(alerts) == 1
    assert client.post(f"/api/v1/alerts/{alerts[0]['id']}/acknowledge", json={"acknowledged_by": "caregiver"}, headers=admin).json()["acknowledged"]


def test_event_idempotency_profile_and_devices(tmp_path):
    client, _ = make_client(tmp_path)
    headers = {"X-Device-Token": "test-token"}
    admin = {"X-Admin-Token": "admin-token"}
    event = {"device_id": "pico-01", "event_id": "event-1", "event_type": "possible_fall", "details": {"confidence": 0.6}}
    assert client.post("/api/v1/events/movement", json=event, headers=headers).json() == {"accepted": True, "duplicate": False}
    assert client.post("/api/v1/events/movement", json=event, headers=headers).json() == {"accepted": False, "duplicate": True}
    profile = {"display_name": "Test", "familiar_places": ["Home"], "caregiver_name": "Caregiver"}
    assert client.put("/api/v1/profile", json=profile, headers=admin).status_code == 200
    assert client.get("/api/v1/profile", headers=admin).json()["display_name"] == "Test"
    status = {"device_id": "cam-01", "component": "camera", "connected": True, "details": {"ready": True}}
    assert client.post("/api/v1/devices/status", json=status, headers=headers).status_code == 200
    assert client.get("/api/v1/devices", headers=admin).json()["devices"][0]["device_id"] == "cam-01"
