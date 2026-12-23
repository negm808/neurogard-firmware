# Assistant database package (new implementation)

This package was authored from the documented interface contract in the
project's `MISSING_DATABASE_FILES.md` report. It is **not** the engineer's
original database source and its complete historical schema has not been
verified against the project source tree.

## Files

Copy `app/database/` into the project's `app/` directory, producing:

```text
Alzheimer_Assistant/
  app/
    database/
      __init__.py
      db.py
      models.py
```

The runtime interface provided is:

- `database.db.init_db()`
- `database.db.init_db(":memory:")`
- `database.db._engine`
- `database.db.session_scope()`
- ORM models `Person`, `FaceEmbedding`, `Memory`, and `Reminder`

The default persistent SQLite path is `app/data/database/assistant.db`, as
specified in the recovery report. `ASSISTANT_DATABASE_PATH` can override it.

## Important limitations and safe installation

1. The model fields and relationships are based on the recovery report, not on
the engineer's unavailable original schema. Additional fields or different
column names may be required by call sites not represented in that report.
2. `Base.metadata.create_all()` creates missing tables but does not migrate
existing tables. This package includes no guessed migration for existing data.
3. Before the first backend start, make a separate backup copy of any existing
`app/data/database/assistant.db`. Do not delete or overwrite the original file.
4. After copying, ask the coding agent to inspect every current call site in
`app/memory/`, `app/reminders/`, `backend/app/assistant_api.py`, and relevant
serializers before starting the backend. Resolve missing attributes or schema
mismatches based on actual source code.
5. This package is for the laptop-hosted Python backend. **Do not upload it to
the Raspberry Pi Pico W and do not use Thonny for it.**
6. Requires SQLAlchemy 2.x, already declared by the project according to the
audit report.

## Timestamp note

SQLite does not preserve timezone metadata consistently. The models use
UTC-aware Python defaults, but application code should normalize/interpret
stored timestamps consistently, especially for reminder scheduling.
