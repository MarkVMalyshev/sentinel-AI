from sqlalchemy import text
from sqlalchemy.engine import Engine


MIGRATIONS: list[tuple[str, str]] = [
    (
        "0001_initial_indexes",
        """
        CREATE INDEX IF NOT EXISTS idx_raw_events_event_type_ts
        ON raw_events(event_type, timestamp);
        CREATE INDEX IF NOT EXISTS idx_behavioral_states_ts
        ON behavioral_states(timestamp);
        CREATE INDEX IF NOT EXISTS idx_trajectory_updates_ts
        ON trajectory_updates(timestamp);
        """,
    ),
]


def run_migrations(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  migration_id TEXT UNIQUE NOT NULL,
                  applied_at INTEGER NOT NULL
                )
                """
            )
        )
        applied = {
            row[0]
            for row in conn.execute(text("SELECT migration_id FROM schema_migrations")).fetchall()
        }

        for migration_id, sql in MIGRATIONS:
            if migration_id in applied:
                continue
            for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
                conn.execute(text(stmt))
            conn.execute(
                text(
                    "INSERT INTO schema_migrations (migration_id, applied_at) VALUES (:mid, strftime('%s','now'))"
                ),
                {"mid": migration_id},
            )
