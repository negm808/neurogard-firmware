from datetime import datetime, timedelta

import pytest

from reminders import reminder_manager as rm
from reminders.scheduler import ReminderScheduler

T0 = datetime(2026, 11, 22, 8, 0)


def test_crud_and_validation():
    rid = rm.add_reminder("Lunch", T0, "daily", voice_message="Time for lunch.")
    assert rm.get_reminder(rid).voice_message == "Time for lunch."
    rm.update_reminder(rid, title="Late lunch")
    assert rm.get_reminder(rid).title == "Late lunch"
    with pytest.raises(ValueError):
        rm.add_reminder("", T0)
    with pytest.raises(ValueError):
        rm.add_reminder("x", T0, "monthly")
    assert rm.delete_reminder(rid) and rm.get_reminder(rid) is None


def test_once_fires_once_then_disables():
    rid = rm.add_reminder("Appointment", T0)
    s = ReminderScheduler()
    assert s.tick(T0 - timedelta(minutes=1)) == []
    assert s.tick(T0 + timedelta(seconds=5)) == [rid]
    assert s.tick(T0 + timedelta(seconds=20)) == []          # no duplicate
    assert rm.get_reminder(rid).enabled is False


def test_daily_fires_each_day_once():
    rid = rm.add_reminder("Water", T0, "daily")
    s = ReminderScheduler()
    fired = 0
    for day in range(3):
        base = T0 + timedelta(days=day)
        for sec in (0, 15, 30, 45):                       # repeated polling inside the same minute
            fired += len(s.tick(base + timedelta(seconds=sec)))
    assert fired == 3


def test_weekly_next_occurrence():
    rid = rm.add_reminder("Family visit", T0, "weekly")
    r = rm.get_reminder(rid)
    assert rm.next_occurrence(r, T0 + timedelta(days=2)) == T0 + timedelta(days=7)


def test_missed_beyond_grace_is_not_spoken():
    rid = rm.add_reminder("Pill time (caregiver text)", T0)
    s = ReminderScheduler()
    assert s.tick(T0 + timedelta(hours=3)) == []              # app was off; stale alert suppressed
    assert s.tick(T0 + timedelta(hours=3, seconds=15)) == []  # and it is not retried


def test_persistence_across_scheduler_instances():
    rid = rm.add_reminder("Meal", T0, "daily")
    assert ReminderScheduler().tick(T0) == [rid]
    assert ReminderScheduler().tick(T0 + timedelta(seconds=15)) == []   # "restarted" app, same DB


def test_disabled_never_fires_and_edit_rearms():
    rid = rm.add_reminder("Walk", T0, enabled=False)
    s = ReminderScheduler()
    assert s.tick(T0) == []
    rm.update_reminder(rid, enabled=True)
    assert s.tick(T0 + timedelta(seconds=5)) == [rid]


def test_callback_receives_voice_message():
    got = []
    rm.add_reminder("Tea", T0, voice_message="Have some tea.")
    ReminderScheduler(on_fire=lambda msg, rid: got.append(msg)).tick(T0)
    assert got == ["Have some tea."]


def test_upcoming_sorted():
    rm.add_reminder("B", T0 + timedelta(hours=2))
    rm.add_reminder("A", T0 + timedelta(hours=1))
    assert [r.title for _, r in rm.upcoming(T0)] == ["A", "B"]
