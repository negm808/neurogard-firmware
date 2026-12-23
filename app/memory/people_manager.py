"""People CRUD. Deleting a person cascades to their embeddings and memories;
stored enrollment images are removed from disk too."""
from __future__ import annotations

import logging
from pathlib import Path

from database.db import session_scope
from database.models import FaceEmbedding, Person

log = logging.getLogger(__name__)


def add_person(name: str, relationship: str = "", description: str = "", announcement: str = "") -> int:
    name = name.strip()
    if not name:
        raise ValueError("Name is required.")
    with session_scope() as s:
        p = Person(name=name, relationship_=relationship.strip(),
                   description=description.strip(), announcement=announcement.strip())
        s.add(p)
        s.flush()
        return p.id


def get_person(person_id: int) -> Person | None:
    with session_scope() as s:
        return s.get(Person, person_id)


def list_people() -> list[Person]:
    with session_scope() as s:
        return s.query(Person).order_by(Person.name).all()


def update_person(person_id: int, **fields) -> None:
    allowed = {"name", "relationship", "description", "announcement"}
    with session_scope() as s:
        p = s.get(Person, person_id)
        if p is None:
            raise KeyError(f"Person {person_id} not found.")
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(f"Unknown field {k}")
            if k == "name" and not str(v).strip():
                raise ValueError("Name is required.")
            setattr(p, "relationship_" if k == "relationship" else k, str(v).strip())


def delete_person(person_id: int) -> bool:
    with session_scope() as s:
        p = s.get(Person, person_id)
        if p is None:
            return False
        paths = [e.image_path for e in s.query(FaceEmbedding).filter_by(person_id=person_id)
                 if e.image_path]
        s.delete(p)
    for path in paths:
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:
            log.warning("Could not delete an enrollment image file.")
    return True
