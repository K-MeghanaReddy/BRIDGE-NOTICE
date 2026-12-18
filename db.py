"""SQLite persistence for notices and their chat history."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, Literal, TypedDict


DB_PATH = Path(__file__).resolve().with_name("bridge.db")
DatabasePath = str | Path
MessageRole = Literal["user", "assistant"]
SummaryLanguage = Literal["English", "Telugu", "Hindi"]


class NoticeRecord(TypedDict):
    id: int
    filename: str | None
    notice_text: str
    created_at: str


class SummaryFields(TypedDict):
    what_it_is: str
    what_to_do: str
    last_date: str
    fee: str
    warning: str


class SummaryRecord(TypedDict):
    notice_id: int
    language: SummaryLanguage
    summary: SummaryFields
    updated_at: str


class ChatMessageRecord(TypedDict):
    id: int
    notice_id: int
    role: MessageRole
    content: str
    evidence: str | None
    created_at: str


def get_connection(db_path: DatabasePath = DB_PATH) -> sqlite3.Connection:
    """Open a database connection with foreign-key enforcement enabled."""
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _create_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            notice_text TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            notice_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            evidence TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS notice_summaries (
            notice_id INTEGER NOT NULL,
            language TEXT NOT NULL CHECK (language IN ('English', 'Telugu', 'Hindi')),
            summary_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (notice_id, language),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE
        )
        """
    )


@contextmanager
def _database_connection(
    db_path: DatabasePath = DB_PATH,
) -> Generator[sqlite3.Connection, None, None]:
    connection = get_connection(db_path)
    try:
        _create_schema(connection)
        yield connection
        connection.commit()
    finally:
        connection.close()


def initialize_database(db_path: DatabasePath = DB_PATH) -> None:
    """Create the required tables if they do not already exist."""
    with _database_connection(db_path):
        pass


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _notice_record(row: sqlite3.Row) -> NoticeRecord:
    return {
        "id": row["id"],
        "filename": row["filename"],
        "notice_text": row["notice_text"],
        "created_at": row["created_at"],
    }


def _message_record(row: sqlite3.Row) -> ChatMessageRecord:
    return {
        "id": row["id"],
        "notice_id": row["notice_id"],
        "role": row["role"],
        "content": row["content"],
        "evidence": row["evidence"],
        "created_at": row["created_at"],
    }


def _summary_record(row: sqlite3.Row) -> SummaryRecord:
    summary = json.loads(row["summary_json"])
    expected_fields = {
        "what_it_is",
        "what_to_do",
        "last_date",
        "fee",
        "warning",
    }
    if (
        not isinstance(summary, dict)
        or set(summary) != expected_fields
        or any(not isinstance(value, str) for value in summary.values())
    ):
        raise ValueError("Stored notice summary has an invalid shape.")
    return {
        "notice_id": row["notice_id"],
        "language": row["language"],
        "summary": summary,
        "updated_at": row["updated_at"],
    }


def save_notice(
    notice_text: str,
    filename: str | None = None,
    db_path: DatabasePath = DB_PATH,
) -> int:
    """Save notice text and return its database ID."""
    with _database_connection(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO notices (filename, notice_text, created_at)
            VALUES (?, ?, ?)
            """,
            (filename, notice_text, _timestamp()),
        )
        return cursor.lastrowid


def _validated_summary_json(
    language: SummaryLanguage,
    summary: SummaryFields,
) -> str:
    expected_fields = {
        "what_it_is",
        "what_to_do",
        "last_date",
        "fee",
        "warning",
    }
    if (
        language not in ("English", "Telugu", "Hindi")
        or set(summary) != expected_fields
        or any(not isinstance(value, str) for value in summary.values())
    ):
        raise ValueError("Notice summary or response language is invalid.")
    return json.dumps(summary, ensure_ascii=False)


def save_notice_with_summary(
    notice_text: str,
    language: SummaryLanguage,
    summary: SummaryFields,
    filename: str | None = None,
    db_path: DatabasePath = DB_PATH,
) -> int:
    """Atomically save a notice and its generated language-specific summary."""
    summary_json = _validated_summary_json(language, summary)
    timestamp = _timestamp()
    with _database_connection(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO notices (filename, notice_text, created_at)
            VALUES (?, ?, ?)
            """,
            (filename, notice_text, timestamp),
        )
        notice_id = cursor.lastrowid
        connection.execute(
            """
            INSERT INTO notice_summaries
                (notice_id, language, summary_json, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (notice_id, language, summary_json, timestamp),
        )
        return notice_id


def list_notices(db_path: DatabasePath = DB_PATH) -> list[NoticeRecord]:
    """Return notices ordered by most recent save or chat activity."""
    with _database_connection(db_path) as connection:
        rows = connection.execute(
            """
            SELECT
                notices.id,
                notices.filename,
                notices.notice_text,
                notices.created_at
            FROM notices
            LEFT JOIN chat_messages
                ON chat_messages.notice_id = notices.id
            GROUP BY
                notices.id,
                notices.filename,
                notices.notice_text,
                notices.created_at
            ORDER BY
                COALESCE(MAX(chat_messages.created_at), notices.created_at) DESC,
                MAX(chat_messages.id) DESC,
                notices.id DESC
            """
        ).fetchall()
        return [_notice_record(row) for row in rows]


def get_notice(
    notice_id: int,
    db_path: DatabasePath = DB_PATH,
) -> NoticeRecord | None:
    """Return one notice or None when its ID does not exist."""
    with _database_connection(db_path) as connection:
        row = connection.execute(
            """
            SELECT id, filename, notice_text, created_at
            FROM notices
            WHERE id = ?
            """,
            (notice_id,),
        ).fetchone()
        return _notice_record(row) if row is not None else None


def save_message(
    notice_id: int,
    role: MessageRole,
    content: str,
    evidence: str | None = None,
    db_path: DatabasePath = DB_PATH,
) -> int:
    """Save a user or assistant message linked to a notice."""
    with _database_connection(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO chat_messages
                (notice_id, role, content, evidence, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (notice_id, role, content, evidence, _timestamp()),
        )
        return cursor.lastrowid


def list_messages(
    notice_id: int,
    db_path: DatabasePath = DB_PATH,
) -> list[ChatMessageRecord]:
    """Return a notice's messages in the order they were saved."""
    with _database_connection(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, notice_id, role, content, evidence, created_at
            FROM chat_messages
            WHERE notice_id = ?
            ORDER BY id
            """,
            (notice_id,),
        ).fetchall()
        return [_message_record(row) for row in rows]


def save_summary(
    notice_id: int,
    language: SummaryLanguage,
    summary: SummaryFields,
    db_path: DatabasePath = DB_PATH,
) -> None:
    """Save or replace one notice summary for the selected response language."""
    summary_json = _validated_summary_json(language, summary)

    with _database_connection(db_path) as connection:
        connection.execute(
            """
            INSERT INTO notice_summaries
                (notice_id, language, summary_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (notice_id, language) DO UPDATE SET
                summary_json = excluded.summary_json,
                updated_at = excluded.updated_at
            """,
            (
                notice_id,
                language,
                summary_json,
                _timestamp(),
            ),
        )


def get_summary(
    notice_id: int,
    language: SummaryLanguage,
    db_path: DatabasePath = DB_PATH,
) -> SummaryRecord | None:
    """Load a saved summary for a notice and response language."""
    with _database_connection(db_path) as connection:
        row = connection.execute(
            """
            SELECT notice_id, language, summary_json, updated_at
            FROM notice_summaries
            WHERE notice_id = ? AND language = ?
            """,
            (notice_id, language),
        ).fetchone()
        return _summary_record(row) if row is not None else None


def save_exchange(
    notice_id: int,
    question: str,
    answer: str,
    evidence: str | None = None,
    db_path: DatabasePath = DB_PATH,
) -> tuple[int, int]:
    """Save a question and its answer together in one database transaction."""
    timestamp = _timestamp()
    with _database_connection(db_path) as connection:
        user_cursor = connection.execute(
            """
            INSERT INTO chat_messages
                (notice_id, role, content, created_at)
            VALUES (?, 'user', ?, ?)
            """,
            (notice_id, question, timestamp),
        )
        assistant_cursor = connection.execute(
            """
            INSERT INTO chat_messages
                (notice_id, role, content, evidence, created_at)
            VALUES (?, 'assistant', ?, ?, ?)
            """,
            (notice_id, answer, evidence, timestamp),
        )
        return user_cursor.lastrowid, assistant_cursor.lastrowid


def delete_notice(
    notice_id: int,
    db_path: DatabasePath = DB_PATH,
) -> bool:
    """Delete a notice and its messages; return whether a notice was deleted."""
    with _database_connection(db_path) as connection:
        cursor = connection.execute(
            "DELETE FROM notices WHERE id = ?",
            (notice_id,),
        )
        return cursor.rowcount > 0


def clear_demo_data(db_path: DatabasePath = DB_PATH) -> int:
    """Delete all saved notices and cascading messages; return notice count."""
    with _database_connection(db_path) as connection:
        cursor = connection.execute("DELETE FROM notices")
        return cursor.rowcount
