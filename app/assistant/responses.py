"""Short Egyptian Arabic replies built ONLY from caregiver-entered data.

Rules enforced here:
- Only verified memories are used; nothing is invented or paraphrased.
- Missing information is said to be unknown.
- No diagnosis, no medication or dosage advice; health questions are referred to the
  caregiver / doctor.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from assistant.intents import Intent, IntentName
from audio.arabic_text import datetime_to_words, has_arabic, time_to_words
from memory import memory_manager as mm
from memory import people_manager as pm
from reminders import reminder_manager as rm

UNKNOWN_INFO = "معنديش معلومة عن ده. ممكن تسأل اللي بيراعيك."
NOT_UNDERSTOOD = "معلش، مفهمتش. ممكن تقول تاني بالراحة؟"
MEDICAL_DEFLECT = ("أنا مقدرش أنصحك في الدوا أو العلاج. لازم تسأل الدكتور أو اللي بيراعيك.")
SYMPTOM_REPLY = "سلامتك. خليك قاعد ومرتاح، وأنا بلغت اللي بيراعيك."
SYMPTOM_NO_ALERT = "سلامتك. خليك قاعد ومرتاح، واطلب من حد جنبك يكلم اللي بيراعيك أو الدكتور."
APPOINTMENT_TAGS = ("[Appointment]", "[Family visit]")


def _person_names(ids: list[int]) -> list[str]:
    return [p.name for i in ids if (p := pm.get_person(i)) is not None]


def person_info(person_ids: list[int]) -> str:
    if not person_ids:
        return UNKNOWN_INFO
    if len(person_ids) > 1:
        names = " ولا ".join(_person_names(person_ids))
        return f"تقصد مين؟ {names}؟"
    return mm.build_person_message_ar(person_ids[0], max_memories=0)


def memories(person_ids: list[int], limit: int = 2) -> str:
    if len(person_ids) > 1:
        return person_info(person_ids)
    pid = person_ids[0] if person_ids else None
    items = [m.content for m in mm.list_memories(pid, verified_only=True) if has_arabic(m.content)]
    if pid is None:
        items = [m.content for m in mm.list_memories(verified_only=True)
                 if m.person_id is None and has_arabic(m.content)]
    if not items:
        who = _person_names([pid])[0] if pid else None
        return f"معنديش ذكريات متسجلة عن {who}." if who else "معنديش ذكريات متسجلة دلوقتي."
    return " ".join(items[:limit])


def _reminder_text(r) -> str:
    msg = r.voice_message or r.title
    return msg if has_arabic(msg) else ""


def reminders(now: datetime | None = None, horizon_h: int = 24, limit: int = 3) -> str:
    now = now or datetime.now()
    soon = [(n, r) for n, r in rm.upcoming(now, limit=20)
            if n - now <= timedelta(hours=horizon_h) and not r.description.startswith(APPOINTMENT_TAGS)]
    if not soon:
        return "مفيش تفكير متسجل في اليوم الجاي."
    lines = []
    for n, r in soon[:limit]:
        txt = _reminder_text(r)
        lines.append(f"{datetime_to_words(n, now)}: {txt}" if txt else datetime_to_words(n, now))
    return "عندك: " + "، و".join(lines) + "."


def appointments(now: datetime | None = None, limit: int = 2) -> str:
    now = now or datetime.now()
    appts = [(n, r) for n, r in rm.upcoming(now, limit=50) if r.description.startswith(APPOINTMENT_TAGS)]
    if not appts:
        return "مفيش مواعيد متسجلة جاية."
    lines = []
    for n, r in appts[:limit]:
        txt = _reminder_text(r)
        lines.append(f"{txt}، {datetime_to_words(n, now)}" if txt else f"عندك معاد {datetime_to_words(n, now)}")
    return " و".join(lines) + "."


def current_time(now: datetime | None = None) -> str:
    now = now or datetime.now()
    return f"الساعة دلوقتي {time_to_words(now.hour, now.minute)}."


FACE_UNCLEAR = "مش شايف الوش كويس. ممكن تقرب من الكاميرا وتبص لها؟"


def identify_reply(person_id: int | None, faces_seen: int, camera_ok: bool,
                   usable_faces: int | None = None) -> str:
    if not camera_ok:
        return "الكاميرا مش متوصلة دلوقتي، فمش قادر أشوف مين قدامك."
    if faces_seen == 0:
        return "مش شايف حد قدام الكاميرا دلوقتي."
    if usable_faces == 0:
        return FACE_UNCLEAR
    if person_id is None:
        return "مش عارف الشخص ده. ممكن تسأله عن اسمه، أو تسأل اللي بيراعيك."
    return mm.build_person_message_ar(person_id, max_memories=1)


def caregiver_reply(alert_sent: bool, target: str | None = None) -> str:
    if alert_sent:
        who = f"ل{target}" if target else "للي بيراعيك"
        return f"تمام، بعت تنبيه {who} على شاشة المتابعة."
    return "مقدرش أكلم حد دلوقتي. اطلب من حد جنبك يساعدك."


def simple_reply(intent: Intent) -> str | None:
    if intent.name is IntentName.GREETING:
        return "أهلًا بيك. أنا معاك، تحب تسأل عن إيه؟"
    if intent.name is IntentName.THANKS:
        return "العفو، أنا موجود لو احتجت حاجة."
    if intent.name is IntentName.TIME:
        return current_time()
    if intent.name is IntentName.PERSON_INFO:
        return person_info(intent.entities.get("person_ids", []))
    if intent.name is IntentName.MEMORIES:
        return memories(intent.entities.get("person_ids", []))
    if intent.name is IntentName.REMINDERS:
        return reminders()
    if intent.name is IntentName.APPOINTMENTS:
        return appointments()
    if intent.name is IntentName.UNKNOWN:
        return NOT_UNDERSTOOD
    return None
