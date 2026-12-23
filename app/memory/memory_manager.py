"""Caregiver-verified memories and template-based responses (no LLM, nothing invented)."""
from __future__ import annotations

from database.db import session_scope
from database.models import Memory, Person


def add_memory(title: str, content: str, person_id: int | None = None, verified: bool = False) -> int:
    if not content.strip():
        raise ValueError("Content is required.")
    with session_scope() as s:
        m = Memory(person_id=person_id, title=title.strip(), content=content.strip(), verified=verified)
        s.add(m)
        s.flush()
        return m.id


def list_memories(person_id: int | None = None, verified_only: bool = False) -> list[Memory]:
    with session_scope() as s:
        q = s.query(Memory)
        if person_id is not None:
            q = q.filter(Memory.person_id == person_id)
        if verified_only:
            q = q.filter(Memory.verified.is_(True))
        return q.order_by(Memory.updated_at.desc()).all()


def update_memory(memory_id: int, **fields) -> None:
    allowed = {"title", "content", "verified", "person_id"}
    with session_scope() as s:
        m = s.get(Memory, memory_id)
        if m is None:
            raise KeyError(f"Memory {memory_id} not found.")
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(f"Unknown field {k}")
            setattr(m, k, v)


def delete_memory(memory_id: int) -> bool:
    with session_scope() as s:
        m = s.get(Memory, memory_id)
        if m is None:
            return False
        s.delete(m)
        return True


def build_person_message(person_id: int, max_memories: int = 1) -> str:
    """Concise message from stored data only. Unverified memories are never used."""
    with session_scope() as s:
        p = s.get(Person, person_id)
        if p is None:
            return "I don't recognise this person."
        if p.announcement:
            parts = [p.announcement]
        elif p.relationship_:
            parts = [f"This is {p.name}, your {p.relationship_.lower()}."]
        else:
            parts = [f"This is {p.name}."]
        if p.description and not p.announcement:
            parts.append(p.description)
        mems = (s.query(Memory).filter_by(person_id=person_id, verified=True)
                .order_by(Memory.updated_at.desc()).limit(max_memories).all())
        parts += [m.content for m in mems]
        return " ".join(parts)


# ---- Egyptian Arabic phrasing for the voice assistant -----------------------------
# Possessive forms addressed to the patient ("your son" -> ابنك). Unknown relationships
# are spoken as stored, never re-interpreted.
RELATIONSHIP_AR = {
    "son": "ابنك", "daughter": "بنتك", "wife": "مراتك", "husband": "جوزك",
    "brother": "أخوك", "sister": "أختك", "grandson": "حفيدك", "granddaughter": "حفيدتك",
    "friend": "صاحبك", "caregiver": "اللي بيراعيك", "mother": "مامتك", "father": "باباك",
    "nephew": "ابن أخوك", "niece": "بنت أخوك", "neighbor": "جارك", "neighbour": "جارك",
    "doctor": "دكتورك", "nurse": "الممرضة بتاعتك",
}


FEMALE_REL = {"daughter", "wife", "sister", "granddaughter", "mother", "niece", "nurse",
              "بنتك", "مراتك", "أختك", "حفيدتك", "مامتك"}
MALE_REL = {"son", "husband", "brother", "grandson", "father", "nephew", "friend", "doctor",
            "ابنك", "جوزك", "أخوك", "حفيدك", "باباك"}


def demonstrative_ar(relationship: str) -> str:
    """ده / دي from the stored relationship; neutral phrasing when it doesn't say."""
    rel = (relationship or "").strip().lower()
    if rel in FEMALE_REL:
        return "دي"
    if rel in MALE_REL:
        return "ده"
    return "اللي قدامك"


def relationship_ar(relationship: str) -> str:
    from audio.arabic_text import has_arabic
    rel = (relationship or "").strip()
    if not rel or rel.lower() == "other":
        return ""
    if has_arabic(rel):
        return rel
    return RELATIONSHIP_AR.get(rel.lower(), "")


def build_person_message_ar(person_id: int, max_memories: int = 1) -> str:
    """Arabic counterpart of build_person_message: stored data only, verified memories only.
    Non-Arabic free text (description / memories) is not mixed into the spoken Arabic reply."""
    from audio.arabic_text import has_arabic
    with session_scope() as s:
        p = s.get(Person, person_id)
        if p is None:
            return "مش عارف الشخص ده."
        if p.announcement and has_arabic(p.announcement):
            parts = [p.announcement]
        else:
            rel = relationship_ar(p.relationship_)
            dem = demonstrative_ar(p.relationship_)
            parts = [f"{dem} {p.name}، {rel}." if rel else f"{dem} {p.name}."]
            if p.description and has_arabic(p.description):
                parts.append(p.description)
        mems = (s.query(Memory).filter_by(person_id=person_id, verified=True)
                .order_by(Memory.updated_at.desc()).all())
        parts += [m.content for m in mems if has_arabic(m.content)][:max_memories]
        return " ".join(parts)
