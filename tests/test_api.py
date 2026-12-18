"""Tests for stateless FastAPI notice endpoints."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import ai
from api import app
from backend import MAX_NOTICE_CHARACTERS


class APITests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_health_does_not_need_gemini(self) -> None:
        with patch("ai._create_gemini_client") as create_client:
            response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        create_client.assert_not_called()

    def test_summarize_returns_the_five_field_summary(self) -> None:
        summary = {
            "what_it_is": "A fictional application notice.",
            "what_to_do": "Submit a form.",
            "last_date": "Not mentioned in this notice",
            "fee": "Not mentioned in this notice",
            "warning": "Not mentioned in this notice",
        }
        with patch("backend.summarize_notice", return_value=summary) as summarize:
            response = self.client.post(
                "/api/summarize",
                json={"notice_text": "Submit a form."},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"summary": summary})
        summarize.assert_called_once_with("Submit a form.", language="English")

    def test_ask_returns_answer_and_evidence_from_shared_backend(self) -> None:
        answer = {"answer": "Submit by Friday.", "evidence": "Submit by Friday."}
        with patch("backend.ask_notice", return_value=answer) as ask_notice:
            response = self.client.post(
                "/api/ask",
                json={
                    "notice_text": "Submit by Friday.",
                    "question": "When should I submit?",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), answer)
        ask_notice.assert_called_once_with(
            "Submit by Friday.",
            "When should I submit?",
            language="English",
        )

    def test_api_accepts_hindi_response_language(self) -> None:
        summary = {
            "what_it_is": "एक सूचना।",
            "what_to_do": "फॉर्म जमा करें।",
            "last_date": ai.HINDI_UNSUPPORTED_SUMMARY_VALUE,
            "fee": ai.HINDI_UNSUPPORTED_SUMMARY_VALUE,
            "warning": ai.HINDI_UNSUPPORTED_SUMMARY_VALUE,
        }
        with patch("backend.summarize_notice", return_value=summary) as summarize:
            response = self.client.post(
                "/api/summarize",
                json={
                    "notice_text": "Submit a form.",
                    "response_language": "Hindi",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"summary": summary})
        summarize.assert_called_once_with("Submit a form.", language="Hindi")

    def test_missing_evidence_uses_exact_refusal_and_null_evidence(self) -> None:
        refusal = {"answer": ai.MISSING_INFORMATION_RESPONSE, "evidence": None}
        with patch("backend.ask_notice", return_value=refusal):
            response = self.client.post(
                "/api/ask",
                json={
                    "notice_text": "This notice is about a meeting.",
                    "question": "What is the fee?",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), refusal)

    def test_empty_notice_and_question_are_bad_requests(self) -> None:
        for path, body in (
            ("/api/summarize", {"notice_text": " \r\n "}),
            (
                "/api/ask",
                {"notice_text": "A valid notice.", "question": " \n "},
            ),
        ):
            with self.subTest(path=path):
                response = self.client.post(path, json=body)
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.json())

    def test_oversized_input_returns_413(self) -> None:
        response = self.client.post(
            "/api/summarize",
            json={"notice_text": "a" * (MAX_NOTICE_CHARACTERS + 1)},
        )

        self.assertEqual(response.status_code, 413)
        self.assertIn("15,000", response.json()["error"])

    def test_invalid_request_shape_returns_safe_400(self) -> None:
        response = self.client.post("/api/ask", json={"notice_text": "Only notice"})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"error": "Request body must contain the required text fields."},
        )

    def test_ai_failure_returns_safe_502(self) -> None:
        with patch(
            "backend.summarize_notice",
            side_effect=ai.GeminiTimeoutError("Gemini request timed out."),
        ):
            response = self.client.post(
                "/api/summarize",
                json={"notice_text": "A valid notice."},
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json(), {"error": "Gemini request timed out."})

    def test_unexpected_error_is_generic_and_hides_internal_details(self) -> None:
        with patch(
            "backend.summarize_notice",
            side_effect=RuntimeError("secret-internal-detail"),
        ):
            response = self.client.post(
                "/api/summarize",
                json={"notice_text": "A valid notice."},
            )

        self.assertEqual(response.status_code, 500)
        self.assertNotIn("secret-internal-detail", response.text)


if __name__ == "__main__":
    unittest.main()
