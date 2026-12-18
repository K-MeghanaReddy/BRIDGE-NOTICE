"""Streamlit workflow tests using an isolated SQLite database."""

import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import ai
import backend
import db
from streamlit.testing.v1 import AppTest


class StreamlitWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "app-test.db"
        self.notice_id = db.save_notice(
            "The application fee is Rs. 100.",
            "Fictional test notice",
            self.database_path,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _use_test_database(self, function):
        def call(*args, **kwargs):
            kwargs["db_path"] = self.database_path
            return function(*args, **kwargs)

        return call

    def test_saved_notices_can_be_searched_by_notice_text(self) -> None:
        matching_notice_id = db.save_notice(
            "The Main Academic Building closes on 20 December.",
            "maintenance.txt",
            self.database_path,
        )
        db.save_notice(
            "The library opens on Friday.",
            "library.txt",
            self.database_path,
        )
        database_functions = (
            "initialize_database",
            "list_notices",
            "get_summary",
            "list_messages",
        )
        workspace_root = Path(__file__).resolve().parents[1]

        with ExitStack() as patches:
            patches.enter_context(
                patch.object(ai, "get_api_key", return_value="test-key")
            )
            for name in database_functions:
                function = getattr(db, name)
                patches.enter_context(
                    patch.object(
                        db,
                        name,
                        new=self._use_test_database(function),
                    )
                )

            app = AppTest.from_file(str(workspace_root / "app.py")).run(
                timeout=30
            )
            self.assertEqual(
                list(app.radio[0].options),
                ["Paste text", "Upload image"],
            )
            app.text_input[0].set_value("application building")
            next(
                button
                for button in app.button
                if button.label == "Search"
            ).click()
            app.run(timeout=30)
            matching_titles = [
                button.label
                for button in app.button
                if button.label
                in {"maintenance.txt", "Fictional test notice", "library.txt"}
            ]
            self.assertEqual(
                matching_titles,
                ["maintenance.txt", "Fictional test notice", "library.txt"],
            )
            next(
                button
                for button in app.button
                if button.label == "maintenance.txt"
            ).click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertEqual(
            app.text_area[-1].value,
            "The Main Academic Building closes on 20 December.",
        )

    def test_summary_is_generated_before_notice_is_saved(self) -> None:
        summary = {
            "what_it_is": "A test notice.",
            "what_to_do": "Read the notice.",
            "last_date": "Not mentioned in this notice",
            "fee": "Not mentioned in this notice",
            "warning": "Not mentioned in this notice",
        }
        database_functions = (
            "initialize_database",
            "list_notices",
            "get_summary",
            "list_messages",
            "save_notice_with_summary",
        )
        workspace_root = Path(__file__).resolve().parents[1]

        with ExitStack() as patches:
            patches.enter_context(
                patch.object(ai, "get_api_key", return_value="test-key")
            )
            summarize = patches.enter_context(
                patch.object(backend, "summarize_notice", return_value=summary)
            )
            for name in database_functions:
                function = getattr(db, name)
                patches.enter_context(
                    patch.object(
                        db,
                        name,
                        new=self._use_test_database(function),
                    )
                )

            app = AppTest.from_file(str(workspace_root / "app.py")).run(
                timeout=30
            )
            app.text_area[0].set_value("A new test notice.").run(timeout=30)
            next(
                button
                for button in app.button
                if button.label == "Generate notice summary"
            ).click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        summarize.assert_called_once_with(
            "A new test notice.",
            language="English",
        )
        saved = db.list_notices(db_path=self.database_path)
        self.assertEqual(len(saved), 2)
        self.assertEqual(saved[0]["notice_text"], "A new test notice.")
        self.assertEqual(
            db.get_summary(saved[0]["id"], "English", self.database_path)["summary"],
            summary,
        )

    def test_failed_summary_does_not_save_notice_to_history(self) -> None:
        database_functions = (
            "initialize_database",
            "list_notices",
            "get_summary",
            "list_messages",
            "save_notice_with_summary",
        )
        workspace_root = Path(__file__).resolve().parents[1]

        with ExitStack() as patches:
            patches.enter_context(
                patch.object(ai, "get_api_key", return_value="test-key")
            )
            summarize = patches.enter_context(
                patch.object(
                    backend,
                    "summarize_notice",
                    side_effect=ai.GeminiUnavailableError("Unavailable."),
                )
            )
            save_notice = patches.enter_context(
                patch.object(db, "save_notice_with_summary")
            )
            for name in database_functions:
                if name == "save_notice_with_summary":
                    continue
                function = getattr(db, name)
                patches.enter_context(
                    patch.object(
                        db,
                        name,
                        new=self._use_test_database(function),
                    )
                )

            app = AppTest.from_file(str(workspace_root / "app.py")).run(
                timeout=30
            )
            app.text_area[0].set_value("A notice that should not be saved.").run(
                timeout=30
            )
            next(
                button
                for button in app.button
                if button.label == "Generate notice summary"
            ).click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        summarize.assert_called_once()
        save_notice.assert_not_called()
        self.assertEqual(len(db.list_notices(db_path=self.database_path)), 1)
        self.assertTrue(
            any("could not generate a summary" in error.value for error in app.error)
        )

    def test_enter_submitted_chat_question_is_answered_and_saved(self) -> None:
        db.save_notice(
            "A different notice.",
            "another-notice.txt",
            self.database_path,
        )
        database_functions = (
            "initialize_database",
            "list_notices",
            "get_summary",
            "save_summary",
            "list_messages",
            "save_exchange",
            "clear_demo_data",
        )
        answer = {
            "answer": "The fee is 100 rupees.",
            "evidence": "The application fee is Rs. 100.",
        }
        workspace_root = Path(__file__).resolve().parents[1]

        with ExitStack() as patches:
            patches.enter_context(
                patch.object(ai, "get_api_key", return_value="test-key")
            )
            ask_notice = patches.enter_context(
                patch.object(backend, "ask_notice", return_value=answer)
            )
            for name in database_functions:
                function = getattr(db, name)
                patches.enter_context(
                    patch.object(
                        db,
                        name,
                        new=self._use_test_database(function),
                    )
                )

            app = AppTest.from_file(str(workspace_root / "app.py")).run(
                timeout=30
            )
            self.assertEqual(list(app.exception), [])
            next(
                button
                for button in app.button
                if button.label == "Fictional test notice"
            ).click().run(timeout=30)
            self.assertEqual(list(app.exception), [])
            self.assertEqual(len(app.chat_input), 1)

            app.chat_input[0].set_value("What is the application fee?").run(
                timeout=30
            )

            self.assertEqual(list(app.exception), [])
            ask_notice.assert_called_once_with(
                "The application fee is Rs. 100.",
                "What is the application fee?",
                notice_id=self.notice_id,
                language="English",
            )
            messages = db.list_messages(
                self.notice_id,
                db_path=self.database_path,
            )
            self.assertEqual(
                [message["role"] for message in messages],
                ["user", "assistant"],
            )
            self.assertEqual(messages[1]["evidence"], answer["evidence"])
            self.assertEqual(
                db.list_notices(db_path=self.database_path)[0]["id"],
                self.notice_id,
            )

    def test_missing_gemini_key_hides_empty_chat_and_shows_setup_message(self) -> None:
        database_functions = (
            "initialize_database",
            "list_notices",
            "get_summary",
            "list_messages",
        )
        workspace_root = Path(__file__).resolve().parents[1]

        with ExitStack() as patches:
            patches.enter_context(
                patch.object(
                    ai,
                    "get_api_key",
                    side_effect=ai.MissingAPIKeyError("Missing key."),
                )
            )
            for name in database_functions:
                function = getattr(db, name)
                patches.enter_context(
                    patch.object(
                        db,
                        name,
                        new=self._use_test_database(function),
                    )
                )

            app = AppTest.from_file(str(workspace_root / "app.py")).run(
                timeout=30
            )

        self.assertEqual(list(app.exception), [])
        self.assertEqual(len(app.chat_input), 0)
        self.assertEqual(len(app.warning), 1)
        self.assertIn("GEMINI_API_KEY", app.warning[0].value)
        self.assertEqual(len(app.info), 0)


if __name__ == "__main__":
    unittest.main()
