from __future__ import annotations

import asyncio
import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect

from .config import Settings
from .database import Database
from .schemas import AcknowledgeAlert, DeviceStatus, GPSUpdate, MovementEvent, PatientProfile, SafeZone, SensorReading, utc_now
from .services import DeviceServices

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, database: Database | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    db = database or Database(settings.database_path)
    services = DeviceServices(db, settings)
    clients: set[WebSocket] = set()
    background_tasks: set[asyncio.Task] = set()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.database, app.state.services = db, services
        yield
        for task in tuple(background_tasks):
            task.cancel()
        clients.clear()

    app = FastAPI(title="Alzheimer Assistant Backend", version="0.1.0", lifespan=lifespan)
    app.state.database, app.state.services = db, services

    async def require_device_token(x_device_token: str | None = Header(default=None)):
        if not settings.device_token:
            raise HTTPException(503, "Device authentication is not configured")
        if not x_device_token or not hmac.compare_digest(x_device_token, settings.device_token):
            raise HTTPException(401, "Invalid device credentials")

    async def require_admin_token(x_admin_token: str | None = Header(default=None)):
        if not settings.admin_token:
            raise HTTPException(503, "Local admin authentication is not configured")
        if not x_admin_token or not hmac.compare_digest(x_admin_token, settings.admin_token):
            raise HTTPException(401, "Invalid local admin credentials")

    async def broadcast(message: dict):
        failed = []
        for socket in clients:
            try:
                await socket.send_json(message)
            except Exception:
                failed.append(socket)
        for socket in failed:
            clients.discard(socket)

    async def create_exit_guidance():
        try:
            result = await services.request_voice(services.guidance_prompt())
            await broadcast({"type": "personalized_guidance", "response_text": result.get("response_text"),
                             "conversation_id": result.get("conversation_id"),
                             "audio_generated": bool(result.get("audio_base64")),
                             "audio_hardware": "not configured"})
        except httpx.HTTPError as exc:
            logger.warning("Personalized geofence guidance failed: %s", type(exc).__name__)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "backend", "device_auth_configured": bool(settings.device_token)}

    @app.post("/api/v1/sensors/measurements", dependencies=[Depends(require_device_token)])
    async def sensor_measurements(reading: SensorReading):
        payload = reading.model_dump(mode="json")
        if payload["timestamp"] is None:
            payload["timestamp"] = utc_now().isoformat()
        db.save_reading(payload)
        await broadcast({"type": "sensor_reading", "data": payload})
        return {"accepted": True, "sequence": reading.sequence}

    @app.get("/api/v1/sensors/latest")
    async def latest_reading(_: None = Depends(require_admin_token)):
        return db.latest_reading() or {"reading": None}

    @app.post("/api/v1/gps", dependencies=[Depends(require_device_token)])
    async def gps_update(update: GPSUpdate):
        payload = update.model_dump(mode="json")
        if payload["timestamp"] is None:
            payload["timestamp"] = utc_now().isoformat()
        result = services.receive_gps(payload)
        await broadcast({"type": "gps_update", "data": payload, **result})
        if result["geofence_event"] == "exited":
            await broadcast({"type": "alert", "category": "geofence_exit", "timestamp": payload["timestamp"]})
            if result.get("new_alert"):
                task = asyncio.create_task(create_exit_guidance())
                background_tasks.add(task)
                task.add_done_callback(background_tasks.discard)
        return result

    @app.post("/api/v1/events/movement", dependencies=[Depends(require_device_token)])
    async def movement_event(event: MovementEvent):
        payload = event.model_dump(mode="json")
        inserted = db.add_event(event.event_id, event.device_id, event.event_type, event.timestamp.isoformat(), payload)
        if inserted and event.event_type in {"possible_fall", "unusual_movement", "button_press", "device_warning"}:
            db.add_alert(event.event_type, event.event_type, f"Device reported {event.event_type.replace('_', ' ')}.", settings.alert_dedupe_seconds)
            await broadcast({"type": "alert", "category": event.event_type, "event_id": event.event_id})
        return {"accepted": inserted, "duplicate": not inserted}

    @app.post("/api/v1/devices/status", dependencies=[Depends(require_device_token)])
    async def device_status(status: DeviceStatus):
        db.save_device(status.model_dump(mode="json"))
        return {"updated": True}

    @app.get("/api/v1/devices", dependencies=[Depends(require_admin_token)])
    async def devices():
        return {"devices": db.list_devices()}

    @app.put("/api/v1/config/safe-zone", dependencies=[Depends(require_admin_token)])
    async def configure_safe_zone(zone: SafeZone):
        value = zone.model_dump()
        db.put_setting("safe_zone", value)
        services.geofence.state = "unknown"
        services.geofence.candidate = None
        return {"updated": True, "safe_zone": value}

    @app.get("/api/v1/config/safe-zone", dependencies=[Depends(require_admin_token)])
    async def get_safe_zone():
        return db.get_setting("safe_zone") or {"configured": False}

    @app.put("/api/v1/profile", dependencies=[Depends(require_admin_token)])
    async def update_profile(profile: PatientProfile):
        db.put_setting("patient_profile", profile.model_dump())
        return {"updated": True}

    @app.get("/api/v1/profile", dependencies=[Depends(require_admin_token)])
    async def patient_profile():
        return db.get_setting("patient_profile") or PatientProfile().model_dump()

    @app.get("/api/v1/alerts", dependencies=[Depends(require_admin_token)])
    async def alerts(limit: int = 100):
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be between 1 and 500")
        return {"alerts": db.list_alerts(limit)}

    @app.post("/api/v1/alerts/{alert_id}/acknowledge", dependencies=[Depends(require_admin_token)])
    async def acknowledge(alert_id: int, request: AcknowledgeAlert):
        if not db.acknowledge_alert(alert_id, request.acknowledged_by):
            raise HTTPException(404, "Alert not found or already acknowledged")
        return {"acknowledged": True}

    @app.post("/api/v1/guidance/turn", dependencies=[Depends(require_admin_token)])
    async def guidance_turn(conversation_id: str | None = None):
        try:
            response = await services.request_voice(services.guidance_prompt(), conversation_id)
            return {"voice_assistant": response, "gps": db.latest_gps()}
        except httpx.HTTPError as exc:
            logger.warning("Voice Assistant request failed: %s", type(exc).__name__)
            raise HTTPException(503, "Voice Assistant service is unavailable") from exc

    @app.post("/api/v1/camera/frame", dependencies=[Depends(require_device_token)])
    async def camera_frame(request: Request, image: UploadFile = File(...)):
        if image.content_type not in {"image/jpeg", "image/png", "image/webp", "image/bmp"}:
            raise HTTPException(415, "Unsupported image type")
        data = await image.read(settings.max_camera_image_bytes + 1)
        if not data or len(data) > settings.max_camera_image_bytes:
            raise HTTPException(413, "Image is empty or exceeds configured size limit")
        try:
            result = await services.recognize_image(data, image.filename or "frame.jpg", image.content_type)
        except httpx.HTTPError as exc:
            logger.warning("Face Recognition request failed: %s", type(exc).__name__)
            raise HTTPException(503, "Face Recognition service is unavailable") from exc
        await broadcast({"type": "face_recognition", "data": result})
        return result

    @app.websocket("/api/v1/live")
    async def live_updates(socket: WebSocket):
        if not settings.admin_token or not hmac.compare_digest(socket.headers.get("x-admin-token", ""), settings.admin_token):
            await socket.close(code=1008)
            return
        await socket.accept()
        clients.add(socket)
        try:
            await socket.send_json({"type": "connected"})
            while True:
                await socket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            clients.discard(socket)

    # Additive mobile/assistant API (Flutter). Existing routes above are unchanged.
    from .assistant_api import build_assistant_router
    assistant_router = build_assistant_router(settings, db, broadcast, require_admin_token)
    app.include_router(assistant_router)
    app.state.assistant_router = assistant_router
    app.state.reminder_scheduler = assistant_router.start_scheduler()   # REMINDER_SCHEDULER=0 disables

    return app


app = create_app()
