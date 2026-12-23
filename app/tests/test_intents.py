"""Intent routing on transcripts written the way HuBERT outputs them (no diacritics)."""
import pytest

from assistant.intents import IntentName as I
from assistant.intents import recognize_intent

PEOPLE = [(1, "سارة"), (2, "أحمد علي"), (3, "Ahmed")]


@pytest.mark.parametrize("text,expected", [
    ("مين ده", I.IDENTIFY_PERSON),
    ("مين اللي قدامي", I.IDENTIFY_PERSON),
    ("مين ساره", I.PERSON_INFO),
    ("ساره تقربلي ايه", I.PERSON_INFO),
    ("احكيلي عن احمد", I.MEMORIES),
    ("افتكر ايه عن ساره", I.MEMORIES),
    ("عندي ايه النهارده", I.REMINDERS),
    ("فكرني بالدوا", I.REMINDERS),
    ("امتي معاد الدكتور", I.APPOINTMENTS),
    ("مين جاي يزورني", I.APPOINTMENTS),
    ("كلم ساره", I.CONTACT_CAREGIVER),
    ("عايز اكلم بنتي", I.CONTACT_CAREGIVER),
    ("ينفع اخد الدوا مرتين", I.MEDICAL_QUESTION),
    ("انا تعبان", I.MEDICAL_QUESTION),
    ("الساعه كام", I.TIME),
    ("صباح الخير", I.GREETING),
    ("شكرا", I.THANKS),
    ("البطاطس الحمرا", I.UNKNOWN),
    ("", I.UNKNOWN),
])
def test_routing(text, expected):
    assert recognize_intent(text, PEOPLE).name is expected


def test_person_entities():
    it = recognize_intent("مين ساره", PEOPLE)
    assert it.entities["person_ids"] == [1]


def test_diacritized_and_hamza_text_matches():
    assert recognize_intent("مَين أَحمد؟", PEOPLE).entities["person_ids"] == [2]


def test_symptom_has_priority_over_contact():
    assert recognize_intent("انا تعبان كلم بنتي", PEOPLE).name is I.MEDICAL_QUESTION
