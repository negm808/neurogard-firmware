"""APScheduler polling job. State lives in SQLite, so reminders persist across restarts."""
from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import datetime
from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler

from reminders import reminder_manager as rm

log = logging.getLogger(__name__)


class ReminderScheduler:
    def __init__(self, on_fire: Callable[[str, int], None] | None = None, interval_s: int = 15) -> None:
        self.on_fire = on_fire
        self.interval_s = interval_s
        self._lock = threading.Lock()
        self.fired: deque[tuple[datetime, int, str]] = deque(maxlen=50)   # (time, id, voice message)
        self._sched = BackgroundScheduler(daemon=True)

    def tick(self, now: datetime | None = None) -> list[int]:
        """Fire everything due. Safe to call concurrently; returns ids that were spoken."""
        now = now or datetime.now()
        spoken: list[int] = []
        with self._lock:
            for r, speak in rm.due_now(now):
                rm.mark_fired(r.id, now)               # mark first: a crash can't cause a repeat
                if not speak:
                    log.info("Reminder %s missed (outside grace window).", r.id)
                    continue
                self.fired.append((now, r.id, r.voice_message))
                spoken.append(r.id)
                if self.on_fire:
                    try:
                        self.on_fire(r.voice_message, r.id)
                    except Exception:
                        log.exception("Reminder callback failed")
        return spoken

    def start(self) -> None:
        if not self._sched.running:
            self._sched.add_job(self.tick, "interval", seconds=self.interval_s, id="reminder_tick",
                                replace_existing=True, max_instances=1, coalesce=True)
            self._sched.start()

    def stop(self) -> None:
        if self._sched.running:
            self._sched.shutdown(wait=False)
