import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "vocab.db"


def column_info(cursor, table_name):
    return cursor.execute(f"PRAGMA table_info({table_name})").fetchall()


def column_names(cursor, table_name):
    return {row[1] for row in column_info(cursor, table_name)}


def table_exists(cursor, table_name):
    return cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone() is not None


def create_review_sessions(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS review_sessions (
            id INTEGER NOT NULL,
            chapter_id INTEGER NOT NULL,
            started_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            completed_at DATETIME,
            total_count INTEGER,
            correct_count INTEGER,
            wrong_count INTEGER,
            selected_word_ids TEXT,
            PRIMARY KEY (id),
            FOREIGN KEY(chapter_id) REFERENCES chapters (id)
        )
        """
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS ix_review_sessions_id ON review_sessions (id)"
    )


def add_review_log_session_id(cursor):
    if not table_exists(cursor, "review_logs"):
        cursor.execute(
            """
            CREATE TABLE review_logs (
                id INTEGER NOT NULL,
                session_id INTEGER,
                word_id INTEGER NOT NULL,
                chapter_id INTEGER NOT NULL,
                user_answer TEXT,
                correct_answer TEXT,
                is_correct BOOLEAN NOT NULL,
                reviewed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (id),
                FOREIGN KEY(session_id) REFERENCES review_sessions (id),
                FOREIGN KEY(word_id) REFERENCES words (id),
                FOREIGN KEY(chapter_id) REFERENCES chapters (id)
            )
            """
        )
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_review_logs_id ON review_logs (id)")
        return

    if "session_id" not in column_names(cursor, "review_logs"):
        cursor.execute("ALTER TABLE review_logs ADD COLUMN session_id INTEGER")


def migrate_words_familiarity_to_float(cursor):
    if not table_exists(cursor, "words"):
        return False

    columns = column_info(cursor, "words")
    familiarity_column = next((row for row in columns if row[1] == "familiarity"), None)

    if familiarity_column and familiarity_column[2].upper() in {"FLOAT", "REAL"}:
        return False

    cursor.execute("DROP TABLE IF EXISTS words_new")
    cursor.execute(
        """
        CREATE TABLE words_new (
            id INTEGER NOT NULL,
            word VARCHAR NOT NULL,
            part_of_speech VARCHAR,
            chinese_meaning TEXT,
            phonetic VARCHAR,
            source_url TEXT,
            familiarity FLOAT,
            correct_count INTEGER,
            wrong_count INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id)
        )
        """
    )
    cursor.execute(
        """
        INSERT INTO words_new (
            id,
            word,
            part_of_speech,
            chinese_meaning,
            phonetic,
            source_url,
            familiarity,
            correct_count,
            wrong_count,
            created_at
        )
        SELECT
            id,
            word,
            part_of_speech,
            chinese_meaning,
            phonetic,
            source_url,
            CAST(COALESCE(familiarity, 0.0) AS REAL),
            COALESCE(correct_count, 0),
            COALESCE(wrong_count, 0),
            created_at
        FROM words
        """
    )
    cursor.execute("DROP TABLE words")
    cursor.execute("ALTER TABLE words_new RENAME TO words")
    cursor.execute("CREATE INDEX IF NOT EXISTS ix_words_id ON words (id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS ix_words_word ON words (word)")
    return True


def main():
    if not DB_PATH.exists():
        raise SystemExit(f"Database not found: {DB_PATH}")

    backup_path = DB_PATH.with_name(
        f"{DB_PATH.name}.bak_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    )
    shutil.copy2(DB_PATH, backup_path)

    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = OFF")
        cursor.execute("BEGIN")

        create_review_sessions(cursor)
        add_review_log_session_id(cursor)
        migrated_words = migrate_words_familiarity_to_float(cursor)

        conn.commit()
        cursor.execute("PRAGMA foreign_keys = ON")

        print(f"Backup created: {backup_path}")
        print("review_sessions table: ready")
        print("review_logs.session_id: ready")
        print(
            "words.familiarity: migrated to FLOAT"
            if migrated_words
            else "words.familiarity: already FLOAT/REAL"
        )
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
