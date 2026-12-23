from __future__ import annotations

import httpx
from datetime import datetime, timezone

from .config import Settings
from .database import Database
from .geofencing import GeofenceTracker, haversine_meters


class DeviceServices:
    def __init__(self, db: Database, settings: Settings, transport=None):
        self.db, self.settings = db, settings
        self.transport = transport
        self.geofence = GeofenceTracker(settings.geofence_debounce_count)

    def receive_gps(self, payload: dict):
        self.db.save_gps(payload)
        zone = self.db.get_setting("safe_zone")
        result = {"stored": True, "geofence_event": None, "distance_meters": None}
        if (not payload.get("fix_valid") or payload.get("latitude") is None or
                payload.get("longitude") is None or not zone):
            return result
        if payload.get("hdop") is not None and payload["hdop"] > self.settings.gps_max_hdop:
            result["quality_rejected"] = "hdop_too_high"
            return result
        distance = haversine_meters(payload["latitude"], payload["longitude"], zone["latitude"], zone["longitude"])
        result["distance_meters"] = round(distance, 1)
        event = self.geofence.observe(distance, zone["radius_meters"], zone.get("hysteresis_meters", 15))
        if event:
            result["geofence_event"] = event
            key = f"geofence_{event}"
            message = "A confirmed safe-zone exit was detected." if event == "exited" else "The device returned to the configured safe zone."
            result["new_alert"] = self.db.add_alert(key, "geofence", message, self.settings.alert_dedupe_seconds)
        return result

    async def request_voice(self, text: str, conversation_id: str | None = None):
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds, transport=self.transport) as client:
            response = await client.post(f"{self.settings.voice_service_url}/v1/text/turn",
                                         json={"text": text, "conversation_id": conversation_id})
            response.raise_for_status()
            return response.json()

    async def recognize_image(self, image: bytes, filename: str, content_type: str):
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds, transport=self.transport) as client:
            response = await client.post(f"{self.settings.face_service_url}/api/face/recognize",
                                         files={"image": (filename, image, content_type)})
            response.raise_for_status()
            return response.json()

    def guidance_prompt(self):
        profile = self.db.get_setting("patient_profile") or {}
        gps = self.db.latest_gps()
        name = profile.get("display_name") or ""
        greeting = f"خاطب المريض باسم {name}. " if name else ""
        gps_fresh = False
        if gps and gps.get("received_at"):
            try:
                received = datetime.fromisoformat(gps["received_at"])
                gps_fresh = (datetime.now(timezone.utc) - received).total_seconds() <= self.settings.gps_max_age_seconds
            except (TypeError, ValueError):
                gps_fresh = False
        if (not gps or not gps["fix_valid"] or gps["latitude"] is None or gps["longitude"] is None or
                not gps_fresh or (gps.get("hdop") is not None and gps["hdop"] > self.settings.gps_max_hdop)):
            return greeting + "قدّم رسالة هادئة باللهجة المصرية تطلب منه التوقف في مكان آمن وطلب المساعدة من مقدم الرعاية. لا تدّع معرفة موقعه ولا تخترع اتجاهات."
        familiar = profile.get("familiar_places") or []
        caregiver = profile.get("caregiver_name") or ""
        facts = []
        if familiar:
            facts.append("أماكن مألوفة مسجلة: " + "، ".join(familiar))
        if caregiver:
            facts.append("مقدم الرعاية المسجل: " + caregiver)
        context = "؛ ".join(facts)
        return greeting + f"تم تأكيد خروج من النطاق الآمن. إحداثيات GPS الحالية {gps['latitude']:.5f}, {gps['longitude']:.5f}. " + (context + ". " if context else "") + "قدّم كلامًا هادئًا باللهجة المصرية. لا تخترع اسم مكان أو اتجاهات؛ اذكر الإحداثيات فقط إذا كانت مفيدة، واطلب التواصل مع مقدم الرعاية المسجل عند الحاجة."
