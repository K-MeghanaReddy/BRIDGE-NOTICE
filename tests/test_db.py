"""Unit tests for SQLite notice and chat persistence."""

import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import db


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "test.db"
        db.initialize_database(self.database_path)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_tables_and_foreign_key_are_created(self) -> None:
        connection = db.get_connection(self.database_path)
        try:
            self.assertEqual(
                connection.execute("PRAGMA foreign_keys").fetchone()[0],
                1,
            )
            table_names = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = ?",
                    ("table",),
                )
            }
            self.assertIn("notices", table_names)
            self.assertIn("chat_messages", table_names)
            self.assertIn("notice_summaries", table_names)
            foreign_keys = connection.execute(
                "PRAGMA foreign_key_list(chat_messages)"
            ).fetchall()
            self.assertEqual(foreign_keys[0]["table"], "notices")
            self.assertEqual(foreign_keys[0]["on_delete"], "CASCADE")
        finally:
            connection.close()

    def test_save_list_and_get_notice(self) -> None:
        notice_id = db.save_notice(
            "The application deadline is 20 December.",
            "deadline.pdf",
            self.database_path,
        )

        notice = db.get_notice(notice_id, self.database_path)
        self.assertIsNotNone(notice)
        if notice is None:
            self.fail("Saved notice could not be retrieved.")
        self.assertEqual(notice["id"], notice_id)
        self.assertEqual(notice["filename"], "deadline.pdf")
        self.assertEqual(
            notice["notice_text"],
            "The application deadline is 20 December.",
        )
        datetime.fromisoformat(notice["created_at"])
        notices = db.list_notices(self.database_path)
        self.assertEqual([notice["id"] for notice in notices], [notice_id])
        self.assertIsNone(db.get_notice(notice_id + 1, self.database_path))

    def test_notice_and_summary_are_saved_together(self) -> None:
        summary = {
            "what_it_is": "A maintenance notice.",
            "what_to_do": "Attend classes online.",
            "last_date": "21 December 2026",
            "fee": "Not mentioned in this notice",
            "warning": "The building will be closed.",
        }

        notice_id = db.save_notice_with_summary(
            "The building will be closed.",
            "English",
            summary,
            filename="notice.png",
            db_path=self.database_path,
        )

        notice_record = db.get_notice(notice_id, self.database_path)
        self.assertIsNotNone(notice_record)
        self.assertEqual(notice_record["filename"], "notice.png")
        summary_record = db.get_summary(
            notice_id,
            "English",
            self.database_path,
        )
        self.assertEqual(
            summary_record["summary"],
            summary,
        )

    def test_invalid_summary_does_not_save_a_notice(self) -> None:
        with self.assertRaises(ValueError):
            db.save_notice_with_summary(
                "A notice.",
                "English",
                {"what_it_is": "Incomplete"},
                db_path=self.database_path,
            )

        self.assertEqual(db.list_notices(self.database_path), [])

    def test_messages_are_linked_to_and_listed_for_their_notice(self) -> None:
        first_notice_id = db.save_notice("First notice", db_path=self.database_path)
        second_notice_id = db.save_notice("Second notice", db_path=self.database_path)
        question_id = db.save_message(
            first_notice_id,
            "user",
            "When is the deadline?",
            db_path=self.database_path,
        )
        db.save_message(
            first_notice_id,
            "assistant",
            "20 December.",
            evidence="Submit by 20 December.",
            db_path=self.database_path,
        )
        db.save_message(
            second_notice_id,
            "user",
            "What is the fee?",
            db_path=self.database_path,
        )

        messages = db.list_messages(first_notice_id, self.database_path)
        self.assertEqual(
            [message["id"] for message in messages],
            [question_id, question_id + 1],
        )
        self.assertEqual(
            [message["notice_id"] for message in messages],
            [first_notice_id] * 2,
        )
        self.assertEqual(messages[1]["evidence"], "Submit by 20 December.")
        self.assertEqual(len(db.list_messages(second_notice_id, self.database_path)), 1)

    def test_chat_activity_moves_notice_to_top_of_history(self) -> None:
        older_notice_id = db.save_notice(
            "Older notice",
            db_path=self.database_path,
        )
        newer_notice_id = db.save_notice(
            "Newer notice",
            db_path=self.database_path,
        )

        db.save_exchange(
            older_notice_id,
            "Question",
            "Answer",
            db_path=self.database_path,
        )

        self.assertEqual(
            [notice["id"] for notice in db.list_notices(self.database_path)],
            [older_notice_id, newer_notice_id],
        )

    def test_summary_is_saved_per_notice_and_language(self) -> None:
        notice_id = db.save_notice("A notice", db_path=self.database_path)
        english_summary = {
            "what_it_is": "A notice.",
            "what_to_do": "Apply.",
            "last_date": "Not mentioned in this notice",
            "fee": "Not mentioned in this notice",
            "warning": "Not mentioned in this notice",
        }
        telugu_summary = {
            "what_it_is": "నోటీసు.",
            "what_to_do": "దరఖాస్తు చేయండి.",
            "last_date": "ఈ నోటీసులో పేర్కొనలేదు",
            "fee": "ఈ నోటీసులో పేర్కొనలేదు",
            "warning": "ఈ నోటీసులో పేర్కొనలేదు",
        }
        hindi_summary = {
            "what_it_is": "एक सूचना।",
            "what_to_do": "आवेदन करें।",
            "last_date": "इस सूचना में उल्लेख नहीं है",
            "fee": "इस सूचना में उल्लेख नहीं है",
            "warning": "इस सूचना में उल्लेख नहीं है",
        }

        db.save_summary(
            notice_id,
            "English",
            english_summary,
            self.database_path,
        )
        db.save_summary(
            notice_id,
            "Telugu",
            telugu_summary,
            self.database_path,
        )
        db.save_summary(
            notice_id,
            "Hindi",
            hindi_summary,
            self.database_path,
        )

        self.assertEqual(
            db.get_summary(notice_id, "English", self.database_path)["summary"],
            english_summary,
        )
        self.assertEqual(
            db.get_summary(notice_id, "Telugu", self.database_path)["summary"],
            telugu_summary,
        )
        self.assertEqual(
            db.get_summary(notice_id, "Hindi", self.database_path)["summary"],
            hindi_summary,
        )

    def test_question_and_answer_can_be_saved_as_one_exchange(self) -> None:
        notice_id = db.save_notice("A notice", db_path=self.database_path)

        user_id, assistant_id = db.save_exchange(
            notice_id,
            "What is the deadline?",
            "Submit by Friday.",
            evidence="Submit by Friday.",
            db_path=self.database_path,
        )

        messages = db.list_messages(notice_id, self.database_path)
        self.assertEqual([message["id"] for message in messages], [user_id, assistant_id])
        self.assertEqual(
            [message["role"] for message in messages],
            ["user", "assistant"],
        )
        self.assertEqual(messages[1]["evidence"], "Submit by Friday.")

    def test_deleting_notice_cascades_to_messages(self) -> None:
        notice_id = db.save_notice("A notice", db_path=self.database_path)
        db.save_summary(
            notice_id,
            "English",
            {
                "what_it_is": "A notice.",
                "what_to_do": "Apply.",
                "last_date": "Not mentioned in this notice",
                "fee": "Not mentioned in this notice",
                "warning": "Not mentioned in this notice",
            },
            self.database_path,
        )
        db.save_message(notice_id, "user", "A question", db_path=self.database_path)

        self.assertTrue(db.delete_notice(notice_id, self.database_path))
        self.assertIsNone(db.get_notice(notice_id, self.database_path))
        self.assertEqual(db.list_messages(notice_id, self.database_path), [])
        self.assertIsNone(
            db.get_summary(notice_id, "English", self.database_path)
        )
        self.assertFalse(db.delete_notice(notice_id, self.database_path))

    def test_clear_demo_data_removes_notices_and_messages(self) -> None:
        first_notice_id = db.save_notice("First", db_path=self.database_path)
        second_notice_id = db.save_notice("Second", db_path=self.database_path)
        db.save_message(first_notice_id, "user", "Question", db_path=self.database_path)
        db.save_message(second_notice_id, "assistant", "Answer", db_path=self.database_path)

        self.assertEqual(db.clear_demo_data(self.database_path), 2)
        self.assertEqual(db.list_notices(self.database_path), [])
        self.assertEqual(db.list_messages(first_notice_id, self.database_path), [])
        self.assertEqual(db.clear_demo_data(self.database_path), 0)

    def test_sql_injection_strings_are_stored_as_data(self) -> None:
        injection = "'; DROP TABLE notices; --"
        notice_id = db.save_notice(
            injection,
            injection,
            self.database_path,
        )
        db.save_message(
            notice_id,
            "user",
            injection,
            evidence=injection,
            db_path=self.database_path,
        )

        notice = db.get_notice(notice_id, self.database_path)
        messages = db.list_messages(notice_id, self.database_path)
        self.assertEqual(notice["filename"], injection)
        self.assertEqual(notice["notice_text"], injection)
        self.assertEqual(messages[0]["content"], injection)
        self.assertEqual(messages[0]["evidence"], injection)
        self.assertEqual(len(db.list_notices(self.database_path)), 1)

    def test_message_for_unknown_notice_is_rejected(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            db.save_message(
                999,
                "user",
                "An orphan message",
                db_path=self.database_path,
            )


if __name__ == "__main__":
    unittest.main()
