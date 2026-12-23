"""Database package for the Alzheimer Assistant application.

This is a newly authored implementation based on the interfaces and model
attributes documented in MISSING_DATABASE_FILES.md. It is not the engineer's
original database package or a verified replacement for its historical schema.
"""

from .db import Base, init_db, session_scope
from .models import FaceEmbedding, Memory, Person, Reminder

__all__ = [
    "Base",
    "FaceEmbedding",
    "Memory",
    "Person",
    "Reminder",
    "init_db",
    "session_scope",
]
