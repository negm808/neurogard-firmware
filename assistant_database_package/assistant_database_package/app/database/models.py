"""SQLAlchemy ORM models for the assistant's local SQLite database.

IMPORTANT: The original engineer schema was not available. These models are a
best-effort implementation of the fields and relationships explicitly listed
in MISSING_DATABASE_FILES.md. Review them against all application call sites
before using this package with valuable existing data.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for assistant ORM models."""


class Person(Base):
    __tablename__ = "people"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    # The Python attribute is relationship_ because `relationship` is also the
    # SQLAlchemy ORM function name. The database column remains `relationship`.
    relationship_: Mapped[Optional[str]] = mapped_column(
        "relationship", String(120), nullable=True, default=""
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default="")
    announcement: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    face_embeddings: Mapped[list["FaceEmbedding"]] = relationship(
        back_populates="person",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    memories: Mapped[list["Memory"]] = relationship(
        back_populates="person",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class FaceEmbedding(Base):
    __tablename__ = "face_embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(
        ForeignKey("people.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Application code stores a serialized float32 embedding as bytes.
    embedding: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    image_path: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    person: Mapped[Person] = relationship(back_populates="face_embeddings")


class Memory(Base):
    __tablename__ = "memories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    person_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("people.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    person: Mapped[Optional[Person]] = relationship(back_populates="memories")


class Reminder(Base):
    __tablename__ = "reminders"
    __table_args__ = (
        CheckConstraint(
            "recurrence IN ('once', 'daily', 'weekly')",
            name="ck_reminders_recurrence",
        ),
        Index("ix_reminders_enabled_scheduled_time", "enabled", "scheduled_time"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default="")
    scheduled_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recurrence: Mapped[str] = mapped_column(String(20), nullable=False, default="once")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    voice_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_fired_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
