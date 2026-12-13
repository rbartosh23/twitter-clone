from pathlib import Path
import sqlite3
from contextlib import closing


def initialize_database(database_path="social.db"):
    """Create a missing database at this path; preserve an existing one."""
    database = Path(database_path)
    if not database.exists():
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        with closing(sqlite3.connect(database)) as connection:
            connection.executescript(schema)

    with closing(sqlite3.connect(database)) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS profiles (
                user_id INTEGER PRIMARY KEY REFERENCES users(id),
                description TEXT NOT NULL DEFAULT ''
            )
        """)
        columns = [row[1] for row in connection.execute("PRAGMA table_info(messages)")]
        if "edited" not in columns:
            connection.execute(
                "ALTER TABLE messages ADD COLUMN edited INTEGER NOT NULL DEFAULT 0"
            )
        connection.commit()

if __name__ == "__main__":
    initialize_database()
