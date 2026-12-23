"""Replies use only stored caregiver data; unknowns are said to be unknown; no medical advice."""
from datetime import datetime, timedelta

from assistant import responses as R
from assistant.intents import recognize_intent
from assistant.voice_assistant import VoiceAssistant
from memory import memory_manager as mm
from memory import people_manager as pm
from reminders import reminder_manager as rm


def ask(text, **kw):
    return VoiceAssistant(**kw).handle_text(text, speak=False)


def test_person_info_arabic_relationship():
    pm.add_person("سارة", "Daughter")
    assert ask("مين ساره").reply_text == "دي سارة، بنتك."


def test_unknown_relationship_neutral_phrase():
    pm.add_person("كريم", "Other")
    assert ask("مين كريم").reply_text == "اللي قدامك كريم."


def test_unverified_memory_never_spoken():
    pid = pm.add_person("سارة", "Daughter")
    mm.add_memory("t", "سارة بتحب الورد", pid, verified=False)
    assert "الورد" not in ask("احكيلي عن ساره").reply_text
    mm.add_memory("t", "سارة بتزورك كل جمعة", pid, verified=True)
    assert ask("احكيلي عن ساره").reply_text == "سارة بتزورك كل جمعة"


def test_no_memories_says_unknown():
    pm.add_person("سارة", "Daughter")
    assert "معنديش" in ask("احكيلي عن ساره").reply_text


def test_unknown_question():
    assert ask("البطاطس الحمرا").reply_text == R.NOT_UNDERSTOOD


def test_medication_advice_deflected():
    rm.add_reminder("دوا", datetime.now() + timedelta(hours=1), voice_message="خد دوا الضغط")
    r = ask("ينفع اخد الدوا مرتين").reply_text
    assert r == R.MEDICAL_DEFLECT


def test_reminders_and_appointments_separated():
    now = datetime.now()
    rm.add_reminder("غدا", now + timedelta(hours=2), description="[Meal]", voice_message="معاد الغدا")
    rm.add_reminder("دكتور", now + timedelta(days=1), description="[Appointment] cardio",
                    voice_message="معاد دكتور القلب")
    rem = ask("عندي ايه النهارده").reply_text
    appt = ask("امتي معاد الدكتور").reply_text
    assert "الغدا" in rem and "القلب" not in rem
    assert "القلب" in appt and "الغدا" not in appt
    assert not any(c.isdigit() for c in rem + appt)


def test_no_reminders():
    assert ask("عندي ايه النهارده").reply_text.startswith("مفيش")


def test_identify_without_camera_is_honest():
    assert "الكاميرا مش متوصلة" in ask("مين ده").reply_text


def test_identify_unknown_and_known_face():
    pid = pm.add_person("سارة", "Daughter")
    frame = object()
    unknown = ask("مين ده", frame_provider=lambda: frame, recognizer=lambda f: (None, 1)).reply_text
    known = ask("مين ده", frame_provider=lambda: frame, recognizer=lambda f: (pid, 1)).reply_text
    nobody = ask("مين ده", frame_provider=lambda: frame, recognizer=lambda f: (None, 0)).reply_text
    assert "مش عارف" in unknown and known.startswith("دي سارة") and "مش شايف" in nobody


def test_contact_caregiver_only_claims_what_happened():
    sent = []
    ok = ask("كلم ساره", notify_caregiver=lambda m: sent.append(m) or True).reply_text
    assert sent and "بعت تنبيه" in ok
    no = ask("كلم ساره").reply_text
    assert "مقدرش" in no


def test_symptom_alerts_caregiver():
    sent = []
    r = ask("انا دايخ", notify_caregiver=lambda m: sent.append(m) or True).reply_text
    assert sent and r == R.SYMPTOM_REPLY


def test_english_memory_not_mixed_into_arabic_reply():
    pid = pm.add_person("Ahmed", "Son")
    mm.add_memory("t", "Ahmed lives in Cairo", pid, verified=True)
    assert "Cairo" not in mm.build_person_message_ar(pid)
    assert recognize_intent("مين ده").name.value == "identify_person"


def test_unclear_face_asks_to_come_closer_instead_of_unknown():
    frame = object()
    r = ask("مين ده", frame_provider=lambda: frame, recognizer=lambda f: (None, 1, 0)).reply_text
    assert r == R.FACE_UNCLEAR


def test_recognize_largest_known_counts_unusable_faces():
    from types import SimpleNamespace as NS
    from assistant.voice_assistant import recognize_largest_known
    poor = NS(match=None)
    known = NS(match=NS(person_id=7, is_known=True))
    assert recognize_largest_known(NS(analyze=lambda f, gallery: [poor]), dict)(None) == (None, 1, 0)
    assert recognize_largest_known(NS(analyze=lambda f, gallery: [poor, known]), dict)(None) == (7, 2, 1)
    assert recognize_largest_known(NS(analyze=lambda f, gallery: []), dict)(None) == (None, 0, 0)
