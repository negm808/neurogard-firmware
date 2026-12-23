# Assistant Database Package Contract and Provenance

## Recovery result

The current application imports a top-level Python package named `database` from the project `app/` directory. The engineer's original package could not be found in the related Desktop folders, and the documented `D:\dev_cache\backups\Alzheimer_Assistant_with_streamlit_20261129_125119` backup is unavailable because D: is not mounted. A user-provided package was subsequently integrated into `app/database/`; its own source explicitly says it was newly authored from this contract, not recovered from the engineer. It passed current import/model-field checks and allowed Assistant Core initialization. Historical schema/migration compatibility is still unknown.

An older copy is present at `C:\Users\alnour\Desktop\alzheimers_bracelet_backend_v0.1\alzheimers_bracelet_backend`. It contains `app/database.py` and `app/models.py`, not `app/database/db.py` and `app/database/models.py`. Its ORM describes patient/device telemetry, geofence, alerts, face events and voice sessions. It does not define the assistant's `Person`, `FaceEmbedding`, `Memory`, or `Reminder` models, or the required `session_scope`. Its database module imports `app.config.settings` and builds that backend's database. Although it uses SQLAlchemy 2 style, it is a different application schema and is not compatible with the current assistant imports. No files from it were copied.

Other inspected Desktop project folders (`bachend code`, `Cap-App`, `Cap-App-React`, and `CAP`) contained no matching model classes or database implementation. No database files or user data were changed or deleted.

## Exact files to request from the engineer

Please provide the original, mutually compatible source files from the version of the assistant that produced the current `app/memory/`, `app/reminders/`, and `backend/app/assistant_api.py` code:

1. `app/database/__init__.py`
2. `app/database/db.py`
3. `app/database/models.py`
4. Every migration/revision file and migration configuration used by this package (for example, its Alembic environment/configuration, if applicable).
5. Any schema initialization, bootstrap, or upgrade scripts invoked by the original app, plus any documented migration order.
6. The original database schema/version documentation and a description of the expected SQLite file location and upgrade behavior.

The source must preserve/use the existing assistant database at `app/data/database/assistant.db` as configured in `app/config/settings.py`. Do not replace it with a new blank database or overwrite it during restoration.

## Required runtime API

Current production code requires:

- `database.db.init_db()` for normal assistant startup.
- `database.db.init_db(":memory:")` for the existing app/backend test fixtures; a filesystem path argument may also be passed by the original package's documented API.
- `database.db._engine`, which `AssistantCore.ensure()` inspects to decide whether to call `init_db()`.
- `database.db.session_scope()` as a context manager yielding a SQLAlchemy ORM session used for queries, `get`, `add`, `flush`, and deletes. Its actual transaction and rollback semantics must come from the original implementation.

The production backend appends the current `app/` directory to `sys.path` and then imports `database.db`; the package directory must therefore be exactly `app/database/` with `__init__.py` so `database.db` and `database.models` resolve without shadowing `backend/app/`.

## Required ORM models and fields used by current code

These are the attributes directly required by current call sites. The list does not claim to be the complete original schema.

### `Person`

- Integer-like `id`, `name`, `relationship_`, `description`, `announcement`, and `created_at`.
- `relationship_` is the current Python attribute name used by the managers and serializers; the mobile API exposes it as `relationship`.
- A person deletion must remove that person's face embeddings and associated memories. Existing application tests assert this cascade behavior.

### `FaceEmbedding`

- Integer-like `id`, `person_id`, `embedding` (serialized as a 512-element `float32` byte blob by `app/memory/embeddings_manager.py`), and optional `image_path`.
- Queries use `person_id`; the photo route orders rows by `id`.
- Deleting a person must cascade to its embedding rows.

### `Memory`

- Integer-like `id`, nullable `person_id`, `title`, `content`, `verified`, `created_at`, and `updated_at`.
- Managers filter by `person_id`/`verified` and order by `updated_at`.
- Existing application tests expect a person's memories to be removed when that person is deleted.

### `Reminder`

- Integer-like `id`, `title`, `description`, `scheduled_time`, `recurrence`, `enabled`, `voice_message`, and nullable `last_fired_at`.
- Current recurrence values are `once`, `daily`, and `weekly`. Reminder changes to schedule or recurrence re-arm `last_fired_at`; one-time reminders are disabled after firing.

The exact SQL column names, indexes, constraints, foreign keys, relationship declarations, defaults, timestamps/time zones, and migration strategy must be taken from the engineer's source. The attributes above are not permission to create a replacement schema.

## Import locations found

| Current source | Import or dependency |
|---|---|
| `backend/app/assistant_api.py` | `import database.db as app_db`; calls `app_db._engine` and `app_db.init_db()`. Photo route imports `session_scope` and `FaceEmbedding`. |
| `app/memory/people_manager.py` | `session_scope`, `FaceEmbedding`, `Person` |
| `app/memory/embeddings_manager.py` | `session_scope`, `FaceEmbedding` |
| `app/memory/memory_manager.py` | `session_scope`, `Memory`, `Person` |
| `app/reminders/reminder_manager.py` | `session_scope`, `Reminder` |
| `app/scripts/enroll_from_camera.py` | `init_db` |
| `app/scripts/voice_cli.py` | `init_db` |
| `app/tests/conftest.py` | `init_db(":memory:")` |
| `backend/tests/test_assistant_api.py` | `init_db(":memory:")` |

The project specifies SQLAlchemy `>=2.0` in `app/requirements.txt`; the restored package must support that version range and the project's Python 3.11 target.

## Current service status

After integration and a graceful backend restart, authenticated `GET /api/v1/assistant/health` returned `core: true`; people and reminder list endpoints returned HTTP 200. `REMINDER_SCHEDULER=1`, and app startup completed through the scheduler initialization path. The new assistant SQLite database contains `people`, `face_embeddings`, `memories`, and `reminders`. These checks establish initial startup and read access, not migration compatibility, writes, reminder firing/delivery, or full mobile UI behavior. No pytest, Flutter tests, or static analysis were run.

## Package integration record (2026-12-02)

The initially supplied Downloads path did not exist. The user then provided the actual source at `C:\Users\alnour\Desktop\Alzheimer_Assistant\assistant_database_package\assistant_database_package\app\database\`. Its three files were inspected and copied to the then-absent target `app/database/`; nothing was overwritten. The configured assistant DB file did not exist before startup, so no backup was needed. The prior backend was gracefully stopped and one fresh instance was started. Assistant health returned `core: true`; read-only people and reminders requests returned HTTP 200. The new file was initialized on that first startup. See current service status above; package provenance and limitations remain important.
