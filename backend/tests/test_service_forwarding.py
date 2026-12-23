import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Database
from app.main import create_app


def test_camera_frame_forwarding_contract(tmp_path):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["content_type"] = request.headers["content-type"]
        seen["body"] = request.read()
        return httpx.Response(200, json={"overall_status": "unknown", "faces": []})

    settings = Settings(database_path=tmp_path / "integration.sqlite3", device_token="device", admin_token="admin",
                        face_service_url="http://face.test", voice_service_url="http://voice.test")
    app = create_app(settings, Database(settings.database_path))
    app.state.services.transport = httpx.MockTransport(handler)
    with TestClient(app) as client:
        result = client.post("/api/v1/camera/frame", headers={"X-Device-Token": "device"},
                             files={"image": ("capture.jpg", b"jpeg-test-frame", "image/jpeg")})
    assert result.status_code == 200
    assert result.json()["overall_status"] == "unknown"
    assert seen["url"] == "http://face.test/api/face/recognize"
    assert "name=\"image\"" in seen["body"].decode("latin1")
    assert b"jpeg-test-frame" in seen["body"]


def test_personalized_guidance_forwarding_contract(tmp_path):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["payload"] = request.read().decode()
        return httpx.Response(200, json={"response_text": "أنا معاك.", "audio_base64": "dGVzdA==", "conversation_id": "c1"})

    settings = Settings(database_path=tmp_path / "voice.sqlite3", device_token="device", admin_token="admin",
                        voice_service_url="http://voice.test")
    app = create_app(settings, Database(settings.database_path))
    app.state.services.transport = httpx.MockTransport(handler)
    with TestClient(app) as client:
        client.put("/api/v1/profile", headers={"X-Admin-Token": "admin"},
                   json={"display_name": "Patient", "familiar_places": ["Home"], "caregiver_name": "Caregiver"})
        client.post("/api/v1/gps", headers={"X-Device-Token": "device"}, json={
            "device_id": "pico-01", "latitude": 30.0, "longitude": 31.0, "fix_valid": True,
            "satellites": 8, "hdop": 1.1
        })
        result = client.post("/api/v1/guidance/turn", headers={"X-Admin-Token": "admin"})
    assert result.status_code == 200
    assert seen["url"] == "http://voice.test/v1/text/turn"
    assert "Patient" in seen["payload"] and "Caregiver" in seen["payload"]


def test_admin_routes_reject_device_token_and_keep_profile_private(tmp_path):
    settings = Settings(database_path=tmp_path / "auth.sqlite3", device_token="device", admin_token="admin")
    app = create_app(settings, Database(settings.database_path))
    with TestClient(app) as client:
        assert client.get("/api/v1/profile", headers={"X-Device-Token": "device"}).status_code == 401
        assert client.get("/api/v1/profile", headers={"X-Admin-Token": "admin"}).status_code == 200
