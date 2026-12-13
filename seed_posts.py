import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from db_create import initialize_database

DATABASE = "social.db"

initialize_database(DATABASE)

with closing(sqlite3.connect(DATABASE)) as db:
    count = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    if count >= 101:
        print(f"Already {count} posts. Nothing added.")
    else:
        author_id = db.execute(
            "SELECT id FROM users WHERE username = ?", ["roman"]
        ).fetchone()[0]
        start = datetime(2026, 11, 1, 8, 0, 0)
        with db:
            for number in range(1, 121):
                when = start + timedelta(hours=number)
                db.execute(
                    "INSERT INTO messages (sender_id, message, created_at) VALUES (?, ?, ?)",
                    [author_id, f"Sample post number {number}", when.strftime("%Y-%m-%d %H:%M:%S")],
                )
        print("Added 120 sample posts.")
