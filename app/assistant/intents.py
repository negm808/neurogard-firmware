"""Rule-based intent recognition for short Egyptian Arabic requests.

Matching runs on `normalize_for_matching` text, which removes the spelling variance of
HuBERT output (no diacritics, no hamza-on-alef, ة/ه and ى/ي merged). A rule router is
enough for this closed set of intents, is predictable, and never hallucinates.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from audio.arabic_text import normalize_for_matching


class IntentName(str, Enum):
    IDENTIFY_PERSON = "identify_person"       # "who is in front of me?"
    PERSON_INFO = "person_info"               # "who is Sara?" / "what is Sara to me?"
    MEMORIES = "memories"                     # "tell me about Sara" / "remind me of memories"
    REMINDERS = "reminders"                   # "what do I have today?"
    APPOINTMENTS = "appointments"             # "when is my doctor's appointment?"
    CONTACT_CAREGIVER = "contact_caregiver"   # "call my daughter"
    MEDICAL_QUESTION = "medical_question"     # advice / symptoms -> safe deflection
    TIME = "time"
    GREETING = "greeting"
    THANKS = "thanks"
    UNKNOWN = "unknown"


@dataclass
class Intent:
    name: IntentName
    confidence: float
    normalized_text: str = ""
    entities: dict = field(default_factory=dict)   # person_ids: list[int], matched: str


def _kw(*words: str) -> re.Pattern:
    """Whole-word-ish match; words are given already in normalised spelling. Allows the
    common clitics و/ف/ب/ل/ال before the keyword."""
    alts = "|".join(sorted((re.escape(w) for w in words), key=len, reverse=True))
    return re.compile(rf"(?:^|\s)(?:و|ف|ب|ل|ال|بال|وال)?(?:{alts})(?=\s|$)")


# Medication / dosage advice and symptom reports -> never answered, always deflected.
MED_WORDS = _kw("دوا", "الدوا", "دوايا", "علاج", "حبايه", "حباية", "برشام", "جرعه", "انسولين", "مسكن")
MED_ADVICE = _kw("ينفع", "اخد كام", "كام حبايه", "اغير", "ابطل", "ازود", "اقلل", "اخد ايه",
                 "اخده", "مضر", "اعمل ايه")
SYMPTOMS = _kw("تعبان", "تعبانه", "وجعني", "بيوجعني", "دايخ", "دايخه", "دوخه", "وجع", "مش قادر اتنفس",
               "صدري", "سخن", "سخنيه", "حراره", "بترجع", "وقعت")
CONTACT = _kw("كلم", "كلملي", "كلمي", "كلميلي", "اتصل", "اتصلي", "اتصل ب", "عايز اكلم", "عاوز اكلم",
              "عايزه اكلم", "نادي", "ناديلي", "ابعت", "ابعتلي", "رن", "رني")
IDENTIFY = re.compile(r"(?:^|\s)مين\s+(?:ده|دي|دا|دول|اللي\s+قدامي|قدامي|الراجل\s+ده|الست\s+دي|اللي\s+هنا)"
                      r"|(?:^|\s)(?:مين\s+اللي\s+جنبي|مين\s+جه|تعرف\s+ده|تعرف\s+دي|انت\s+شايف\s+مين)")
WHO = _kw("مين", "يبقي", "تبقي", "يقربلي", "تقربلي", "قرابه", "اسمه", "اسمها")
APPOINTMENT = _kw("معاد", "ميعاد", "مواعيد", "معادي", "ميعادي", "دكتور", "الدكتور", "الدكتوره", "كشف",
                  "زياره", "هيزورني", "جاي يزورني", "جايه تزورني", "حد جاي", "مستشفي", "عياده")
REMINDER = _kw("فكرني", "فكريني", "تفكير", "تذكير", "منبه", "عندي ايه", "هعمل ايه", "المفروض اعمل ايه",
               "ورايا ايه", "النهارده ايه", "برنامج")
MEMORY = _kw("افتكر", "فاكر", "فاكره", "ذكري", "ذكريات", "احكيلي", "احكي", "حكايه", "فكرني ب")
TIME = re.compile(r"(?:^|\s)(?:الساعه\s+كام|الساعه\s+كام\s+دلوقتي|احنا\s+في\s+يوم\s+ايه|النهارده\s+كام|"
                  r"النهارده\s+ايه\s+يوم|انهي\s+يوم)")
GREETING = _kw("صباح الخير", "صباح النور", "مساء الخير", "مسا الخير", "السلام عليكم", "اهلا", "ازيك",
               "عامل ايه", "عامله ايه", "هاي", "ازيكم")
THANKS = _kw("شكرا", "متشكر", "متشكره", "تسلم", "تسلمي", "ربنا يخليك")


def find_people(norm_text: str, people: list[tuple[int, str]]) -> list[int]:
    """people: (id, name). A person matches when their full normalised name, or their
    first name as a whole word, appears in the text."""
    hits: list[int] = []
    words = set(norm_text.split())
    for pid, name in people:
        n = normalize_for_matching(name)
        if not n:
            continue
        first = n.split()[0]
        if (f" {n} " in f" {norm_text} ") or (len(first) >= 2 and first in words):
            hits.append(pid)
    return hits


def recognize_intent(text: str, people: list[tuple[int, str]] | None = None) -> Intent:
    norm = normalize_for_matching(text)
    if not norm:
        return Intent(IntentName.UNKNOWN, 0.0, norm)
    people_ids = find_people(norm, people or [])
    ent = {"person_ids": people_ids}

    # Safety first: health/medication advice is never answered.
    if SYMPTOMS.search(norm):
        return Intent(IntentName.MEDICAL_QUESTION, 0.9, norm, {**ent, "kind": "symptom"})
    if MED_WORDS.search(norm) and MED_ADVICE.search(norm):
        return Intent(IntentName.MEDICAL_QUESTION, 0.85, norm, {**ent, "kind": "medication_advice"})

    if CONTACT.search(norm):
        return Intent(IntentName.CONTACT_CAREGIVER, 0.9, norm, ent)
    if IDENTIFY.search(norm) and not people_ids:
        return Intent(IntentName.IDENTIFY_PERSON, 0.9, norm, ent)
    if people_ids and MEMORY.search(norm):
        return Intent(IntentName.MEMORIES, 0.85, norm, ent)
    if people_ids:
        return Intent(IntentName.PERSON_INFO, 0.8 if WHO.search(norm) else 0.6, norm, ent)
    if MED_WORDS.search(norm):        # "when is my medicine?" -> caregiver's reminders only
        return Intent(IntentName.REMINDERS, 0.8, norm, {**ent, "kind": "medication"})
    if APPOINTMENT.search(norm):
        return Intent(IntentName.APPOINTMENTS, 0.85, norm, ent)
    if TIME.search(norm):
        return Intent(IntentName.TIME, 0.9, norm, ent)
    if REMINDER.search(norm):
        return Intent(IntentName.REMINDERS, 0.8, norm, ent)
    if MEMORY.search(norm):
        return Intent(IntentName.MEMORIES, 0.7, norm, ent)
    if IDENTIFY.search(norm):
        return Intent(IntentName.IDENTIFY_PERSON, 0.7, norm, ent)
    if THANKS.search(norm):
        return Intent(IntentName.THANKS, 0.8, norm, ent)
    if GREETING.search(norm):
        return Intent(IntentName.GREETING, 0.8, norm, ent)
    return Intent(IntentName.UNKNOWN, 0.0, norm, ent)
