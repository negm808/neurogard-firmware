"""Reminder CRUD and recurrence logic. Content is caregiver-provided only; the app
never suggests medications or dosages."""
from __future__ import annotations

from datetime import datetime, timedelta

from database.db import session_scope
from database.models import Reminder

RECURRENCES = ("once", "daily", "weekly")
GRACE = timedelta(minutes=15)   # a reminder missed by longer than this (app was off) is not spoken late


def add_reminder(title: str, scheduled_time: datetime, recurrence: str = "once",
                 description: str = "", voice_message: str = "", enabled: bool = True) -> int:
    if not title.strip():
        raise ValueError("Title is required.")
    if recurrence not in RECURRENCES:
        raise ValueError(f"Recurrence must be one of {RECURRENCES}.")
    with session_scope() as s:
        r = Reminder(title=title.strip(), description=description.strip(), scheduled_time=scheduled_time,
                     recurrence=recurrence, enabled=enabled,
                     voice_message=(voice_message.strip() or title.strip()))
        s.add(r)
        s.flush()
        return r.id


def get_reminder(rid: int) -> Reminder | None:
    with session_scope() as s:
        return s.get(Reminder, rid)


def list_reminders() -> list[Reminder]:
    with session_scope() as s:
        return s.query(Reminder).order_by(Reminder.scheduled_time).all()


def update_reminder(rid: int, **fields) -> None:
    allowed = {"title", "description", "scheduled_time", "recurrence", "enabled", "voice_message"}
    with session_scope() as s:
        r = s.get(Reminder, rid)
        if r is None:
            raise KeyError(f"Reminder {rid} not found.")
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(f"Unknown field {k}")
            if k == "recurrence" and v not in RECURRENCES:
                raise ValueError("Invalid recurrence.")
            setattr(r, k, v)
        if "scheduled_time" in fields or "recurrence" in fields:
            r.last_fired_at = None     # re-arm after the caregiver edits the schedule


def delete_reminder(rid: int) -> bool:
    with session_scope() as s:
        r = s.get(Reminder, rid)
        if r is None:
            return False
        s.delete(r)
        return True


def latest_occurrence(r: Reminder, now: datetime) -> datetime | None:
    """Most recent scheduled occurrence <= now, or None if the first one is in the future."""
    first = r.scheduled_time
    if first > now:
        return None
    if r.recurrence == "once":
        return first
    step = timedelta(days=1 if r.recurrence == "daily" else 7)
    n = (now - first) // step
    return first + n * step


def next_occurrence(r: Reminder, now: datetime) -> datetime | None:
    if not r.enabled:
        return None
    if r.scheduled_time > now:
        return r.scheduled_time
    if r.recurrence == "once":
        return None
    step = timedelta(days=1 if r.recurrence == "daily" else 7)
    return latest_occurrence(r, now) + step


def upcoming(now: datetime | None = None, limit: int = 10) -> list[tuple[datetime, Reminder]]:
    now = now or datetime.now()
    out = [(n, r) for r in list_reminders() if (n := next_occurrence(r, now)) is not None]
    return sorted(out, key=lambda t: t[0])[:limit]


def due_now(now: datetime) -> list[tuple[Reminder, bool]]:
    """Reminders whose latest occurrence has not fired yet. Returns (reminder, speak) where
    speak is False for occurrences missed beyond GRACE. Caller must call mark_fired()."""
    out = []
    for r in list_reminders():
        if not r.enabled:
            continue
        occ = latest_occurrence(r, now)
        if occ is None or (r.last_fired_at is not None and r.last_fired_at >= occ):
            continue                                   # not due, or already handled -> no duplicates
        out.append((r, now - occ <= GRACE))
    return out


def mark_fired(rid: int, occurrence_handled_at: datetime) -> None:
    with session_scope() as s:
        r = s.get(Reminder, rid)
        if r is None:
            return
        r.last_fired_at = occurrence_handled_at
        if r.recurrence == "once":
            r.enabled = False
