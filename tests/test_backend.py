"""Unit tests for notice input validation and PDF extraction."""

import unittest
from unittest.mock import Mock, patch

from backend import (
    MAX_IMAGE_SIZE_BYTES,
    MAX_QUESTION_CHARACTERS,
    MAX_NOTICE_CHARACTERS,
    MAX_PDF_SIZE_BYTES,
    NoticeInputError,
    NoticeTooLargeError,
    ask_notice,
    extract_pdf_text,
    process_image,
    retrieve_passages,
    split_notice_into_passages,
    summarize_notice,
    validate_notice_text,
    validate_pasted_text,
)


def make_pdf(text: str = "") -> bytes:
    """Build a minimal one-page PDF with selectable Helvetica text."""
    escaped_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = (
        f"BT\n/F1 12 Tf\n20 100 Td\n({escaped_text}) Tj\nET\n".encode("ascii")
        if text
        else b""
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
        + stream
        + b"endstream",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for object_number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{object_number} 0 obj\n".encode("ascii"))
        pdf.extend(body + b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)


class NoticeInputTests(unittest.TestCase):
    def test_image_notice_is_extracted_and_validated(self) -> None:
        image = Mock()
        image.name = "notice.png"
        image.getvalue.return_value = b"fake-png"
        with patch(
            "backend.ai.extract_notice_text_from_image",
            return_value="Submit the form.\r\nLast date: 20 December 2026.",
        ) as extract:
            result = process_image(image)

        self.assertEqual(
            result,
            "Submit the form.\nLast date: 20 December 2026.",
        )
        extract.assert_called_once_with(b"fake-png", "image/png")

    def test_oversized_image_is_rejected(self) -> None:
        image = Mock()
        image.name = "notice.jpg"
        image.getvalue.return_value = b"x" * (MAX_IMAGE_SIZE_BYTES + 1)
        with self.assertRaisesRegex(NoticeTooLargeError, "10 MB"):
            process_image(image)

    def test_unsupported_image_extension_is_rejected(self) -> None:
        image = Mock()
        image.name = "notice.gif"
        image.getvalue.return_value = b"gif"
        with self.assertRaisesRegex(NoticeInputError, "JPEG, PNG, or WebP"):
            process_image(image)

    def test_pasted_text_normalizes_line_endings_and_preserves_content(self) -> None:
        self.assertEqual(
            validate_pasted_text("  First line\r\nSecond line\rThird line  "),
            "  First line\nSecond line\nThird line  ",
        )

    def test_empty_pasted_text_is_rejected(self) -> None:
        with self.assertRaisesRegex(NoticeInputError, "Enter notice text"):
            validate_pasted_text(" \r\n\t")

    def test_pasted_text_at_limit_is_accepted(self) -> None:
        text = "a" * MAX_NOTICE_CHARACTERS
        self.assertEqual(validate_pasted_text(text), text)

    def test_pasted_text_above_limit_is_rejected(self) -> None:
        with self.assertRaisesRegex(NoticeInputError, "15,000"):
            validate_pasted_text("a" * (MAX_NOTICE_CHARACTERS + 1))

    def test_unsupported_extension_is_rejected(self) -> None:
        with self.assertRaisesRegex(NoticeInputError, "Unsupported file type"):
            extract_pdf_text("notice.txt", b"not a pdf")

    def test_oversized_pdf_is_rejected(self) -> None:
        with self.assertRaisesRegex(NoticeInputError, "larger than the 5 MB"):
            extract_pdf_text("notice.pdf", b"x" * (MAX_PDF_SIZE_BYTES + 1))

    def test_empty_pdf_is_rejected(self) -> None:
        with self.assertRaisesRegex(NoticeInputError, "PDF is empty"):
            extract_pdf_text("notice.pdf", b"")

    def test_scanned_style_pdf_with_no_text_is_rejected(self) -> None:
        with self.assertRaisesRegex(NoticeInputError, "No selectable text"):
            extract_pdf_text("scanned.pdf", make_pdf())

    def test_pdf_text_without_useful_characters_is_rejected(self) -> None:
        page = Mock()
        page.extract_text.return_value = " !@#$ \n"
        reader = Mock()
        reader.pages = [page]
        with patch("backend.PdfReader", return_value=reader):
            with self.assertRaisesRegex(NoticeInputError, "No selectable text"):
                extract_pdf_text("symbols.pdf", b"pdf bytes")

    def test_text_based_pdf_is_extracted(self) -> None:
        extracted = extract_pdf_text(
            "notice.pdf",
            make_pdf("Notice deadline: 30 June 2027."),
        )
        self.assertIn("Notice deadline: 30 June 2027.", extracted)

    def test_extracted_pdf_line_endings_are_normalized(self) -> None:
        page = Mock()
        page.extract_text.return_value = "Notice\rdeadline"
        reader = Mock()
        reader.pages = [page]
        with patch("backend.PdfReader", return_value=reader):
            extracted = extract_pdf_text("notice.pdf", b"pdf bytes")
        self.assertEqual(extracted, "Notice\ndeadline")

    def test_extracted_text_at_limit_is_accepted(self) -> None:
        page = Mock()
        page.extract_text.return_value = "a" * MAX_NOTICE_CHARACTERS
        reader = Mock()
        reader.pages = [page]
        with patch("backend.PdfReader", return_value=reader):
            extracted = extract_pdf_text("notice.pdf", b"pdf bytes")
        self.assertEqual(len(extracted), MAX_NOTICE_CHARACTERS)

    def test_extracted_text_above_limit_is_rejected(self) -> None:
        page = Mock()
        page.extract_text.return_value = "a" * (MAX_NOTICE_CHARACTERS + 1)
        reader = Mock()
        reader.pages = [page]
        with patch("backend.PdfReader", return_value=reader):
            with self.assertRaisesRegex(NoticeInputError, "15,000"):
                extract_pdf_text("notice.pdf", b"pdf bytes")

    def test_unreadable_pdf_is_rejected(self) -> None:
        with self.assertLogs("pypdf._reader", level="WARNING"):
            with self.assertRaisesRegex(NoticeInputError, "could not be read"):
                extract_pdf_text("broken.pdf", b"not a PDF document")


class NoticeRetrievalTests(unittest.TestCase):
    def test_splits_at_sentence_and_paragraph_boundaries_in_source_order(self) -> None:
        sentences = [
            f"Section {index} " + ("source wording " * 12) + f"ends {index}."
            for index in range(1, 8)
        ]
        notice_text = "\n\n".join(sentences)

        passages = split_notice_into_passages(notice_text, notice_id=42)

        self.assertGreater(len(passages), 1)
        self.assertEqual(
            [passage["source_order"] for passage in passages],
            list(range(len(passages))),
        )
        self.assertTrue(all(passage["notice_id"] == 42 for passage in passages))
        self.assertTrue(
            all(len(passage["text"]) <= 500 for passage in passages)
        )
        self.assertEqual(
            "".join(passage["text"] for passage in passages),
            notice_text,
        )

    def test_splits_a_long_sentence_without_rewriting_source_text(self) -> None:
        notice_text = " ".join(f"word{index}" for index in range(100))
        passages = split_notice_into_passages(notice_text)

        self.assertGreater(len(passages), 1)
        self.assertTrue(all(len(passage["text"]) <= 500 for passage in passages))
        self.assertTrue(all(passage["text"] in notice_text for passage in passages))
        self.assertEqual(
            "".join(passage["text"] for passage in passages),
            notice_text,
        )

    def test_retrieval_matches_without_case_sensitivity_and_keeps_source_order(self) -> None:
        notice_text = (
            "The application is online; "
            + "source wording " * 15
            + "\n\nApplicants must SUBMIT the form by Friday; "
            + "source wording " * 15
            + "\n\nLate forms are not accepted; "
            + "source wording " * 15
        )

        passages = retrieve_passages(
            notice_text,
            "submit APPLICATION",
            notice_id="notice-a",
        )

        self.assertEqual(len(passages), 2)
        self.assertEqual(
            [passage["source_order"] for passage in passages],
            [0, 1],
        )
        self.assertTrue(all(passage["notice_id"] == "notice-a" for passage in passages))
        self.assertIn("application is online", passages[0]["text"].casefold())
        self.assertIn("SUBMIT the form", passages[1]["text"])

    def test_retrieval_is_scoped_to_the_supplied_notice(self) -> None:
        first_notice = "The fee is Rs. 100."
        second_notice = "The fee is Rs. 900."

        first_results = retrieve_passages(first_notice, "fee", notice_id=1)
        second_results = retrieve_passages(second_notice, "fee", notice_id=2)

        self.assertEqual(first_results[0]["notice_id"], 1)
        self.assertEqual(second_results[0]["notice_id"], 2)
        self.assertIn("Rs. 100", first_results[0]["text"])
        self.assertNotIn("Rs. 900", first_results[0]["text"])

    def test_no_meaningful_match_returns_no_passages(self) -> None:
        self.assertEqual(
            retrieve_passages("The fee is Rs. 100.", "and the"),
            [],
        )
        self.assertEqual(
            retrieve_passages("The fee is Rs. 100.", "unrelated deadline"),
            [],
        )

    def test_top_three_are_ranked_by_score_then_source_order(self) -> None:
        notice_text = "\n\n".join(
            f"{content} {'filler ' * 60}"
            for content in (
                "Alpha only.",
                "Alpha beta.",
                "Alpha beta gamma.",
                "Alpha beta gamma delta.",
                "Alpha beta gamma delta again.",
            )
        )

        passages = retrieve_passages(notice_text, "alpha beta gamma delta")

        self.assertEqual(len(passages), 3)
        self.assertEqual(
            [passage["source_order"] for passage in passages],
            [3, 4, 2],
        )

    def test_backend_validates_before_calling_ai(self) -> None:
        with patch("backend.ai.generate_summary") as generate_summary:
            with self.assertRaises(NoticeInputError):
                summarize_notice("  \r\n ")
        generate_summary.assert_not_called()

        with patch("backend.ai.answer_question") as answer_question:
            with self.assertRaises(NoticeInputError):
                ask_notice("A valid notice.", " \n")
        answer_question.assert_not_called()

    def test_notice_and_question_size_limits_are_explicit(self) -> None:
        with self.assertRaises(NoticeTooLargeError):
            validate_notice_text("x" * (MAX_NOTICE_CHARACTERS + 1))
        with self.assertRaises(NoticeTooLargeError):
            retrieve_passages(
                "A valid notice.",
                "x" * (MAX_QUESTION_CHARACTERS + 1),
            )

    def test_summary_workflow_calls_ai_with_validated_notice_text(self) -> None:
        expected = {
            "what_it_is": "A notice.",
            "what_to_do": "Apply.",
            "last_date": "Not mentioned in this notice",
            "fee": "Not mentioned in this notice",
            "warning": "Not mentioned in this notice",
        }
        with patch("backend.ai.generate_summary", return_value=expected) as generate:
            self.assertEqual(summarize_notice(" A notice. \r\n"), expected)
        generate.assert_called_once_with(" A notice. \n", language="English")

    def test_summary_workflow_forwards_selected_language(self) -> None:
        expected = {
            "what_it_is": "నోటీసు.",
            "what_to_do": "దరఖాస్తు చేయండి.",
            "last_date": "ఈ నోటీసులో పేర్కొనలేదు",
            "fee": "ఈ నోటీసులో పేర్కొనలేదు",
            "warning": "ఈ నోటీసులో పేర్కొనలేదు",
        }
        with patch("backend.ai.generate_summary", return_value=expected) as generate:
            result = summarize_notice("A notice.", language="Telugu")

        self.assertEqual(result, expected)
        generate.assert_called_once_with("A notice.", language="Telugu")

    def test_no_keyword_match_falls_back_to_the_selected_notice(self) -> None:
        notice_text = (
            "NOTICE Date: 18 December 2026. The Main Academic Building will "
            "remain closed on 20 December 2026 due to maintenance. Normal "
            "operations will resume on 21 December 2026."
        )
        question = "When will everything start over from this notice?"
        expected = {
            "answer": "Normal operations resume on 21 December 2026.",
            "evidence": "Normal operations will resume on 21 December 2026.",
        }
        with patch("backend.ai.answer_question", return_value=expected) as answer:
            result = ask_notice(notice_text, question)

        self.assertEqual(result, expected)
        answer.assert_called_once_with(
            question,
            [notice_text],
            language="English",
        )

    def test_date_and_paraphrased_time_questions_use_the_complete_notice(self) -> None:
        notice_text = (
            "NOTICE\nDate: 18 December 2026\n"
            "The Main Academic Building will remain closed on 20 December "
            "2026 due to scheduled electrical maintenance. All classes will "
            "be conducted online. Normal operations will resume on "
            "21 December 2026."
        )
        questions = (
            "What is the last date?",
            "When will everything start over from this notice?",
        )
        expected = {
            "answer": "Normal operations will resume on 21 December 2026.",
            "evidence": "Normal operations will resume on 21 December 2026.",
        }

        for question in questions:
            with self.subTest(question=question):
                with patch(
                    "backend.ai.answer_question",
                    return_value=expected,
                ) as answer:
                    result = ask_notice(notice_text, question)

                self.assertEqual(result, expected)
                answer.assert_called_once_with(
                    question,
                    [notice_text],
                    language="English",
                )

    def test_unrelated_question_uses_full_notice_for_grounded_refusal(self) -> None:
        notice_text = "The fee is Rs. 100."
        question = "What is the deadline?"
        expected = {
            "answer": "This notice doesn't mention that.",
            "evidence": None,
        }
        with patch("backend.ai.answer_question", return_value=expected) as answer:
            result = ask_notice(notice_text, question)

        self.assertEqual(result, expected)
        answer.assert_called_once_with(
            question,
            [notice_text],
            language="English",
        )

    def test_general_explanation_question_uses_full_notice_as_evidence(self) -> None:
        notice_text = (
            "Submit the completed form by 20 December 2026. "
            "The application fee is Rs. 100."
        )
        question = "in few words explain this"
        expected = {
            "answer": "Submit the form by the date and pay the stated fee.",
            "evidence": "Submit the completed form by 20 December 2026.",
        }

        with patch("backend.ai.answer_question", return_value=expected) as answer:
            result = ask_notice(notice_text, question)

        self.assertEqual(result, expected)
        answer.assert_called_once_with(
            question,
            [notice_text],
            language="English",
        )

    def test_deadline_question_retrieves_deadline_even_without_query_word_overlap(self) -> None:
        deadline_sentence = "Submit the form by 2026-12-20."
        expected = {
            "answer": "There are 3 days left.",
            "evidence": deadline_sentence,
        }
        with patch("backend.ai.answer_question", return_value=expected) as answer:
            result = ask_notice(
                deadline_sentence,
                "How many days are left?",
                notice_id=7,
            )

        self.assertEqual(result, expected)
        answer.assert_called_once_with(
            "How many days are left?",
            [deadline_sentence],
            language="English",
        )

    def test_telugu_deadline_question_retrieves_english_notice_evidence(self) -> None:
        deadline_sentence = "Submit the form by 2026-12-20."
        expected = {
            "answer": "గడువుకు ఇంకా 3 రోజులు ఉన్నాయి.",
            "evidence": deadline_sentence,
        }
        with patch("backend.ai.answer_question", return_value=expected) as answer:
            result = ask_notice(
                deadline_sentence,
                "ఇంకా ఎన్ని రోజులు మిగిలి ఉన్నాయి?",
                language="Telugu",
            )

        self.assertEqual(result, expected)
        answer.assert_called_once_with(
            "ఇంకా ఎన్ని రోజులు మిగిలి ఉన్నాయి?",
            [deadline_sentence],
            language="Telugu",
        )

    def test_question_workflow_forwards_selected_language(self) -> None:
        passage = "The fee is Rs. 100."
        expected = {
            "answer": "ఫీజు రూ. 100.",
            "evidence": passage,
        }
        with patch("backend.ai.answer_question", return_value=expected) as answer:
            result = ask_notice(
                passage,
                "What is the fee?",
                language="Telugu",
            )

        self.assertEqual(result, expected)
        answer.assert_called_once_with(
            "What is the fee?",
            [passage],
            language="Telugu",
        )

    def test_missing_deadline_question_returns_unclear_without_ai(self) -> None:
        with patch("ai._create_gemini_client") as create_client:
            result = ask_notice(
                "This notice describes the application process.",
                "How many days are left?",
            )

        self.assertEqual(
            result,
            {"answer": "The notice does not state one clear deadline. "
                       "Please check the original notice.", "evidence": None},
        )

        telugu_result = ask_notice(
            "This notice describes the application process.",
            "ఇంకా ఎన్ని రోజులు మిగిలి ఉన్నాయి?",
            language="Telugu",
        )
        self.assertEqual(
            telugu_result,
            {
                "answer": "ఈ నోటీసులో స్పష్టమైన గడువు తేదీ లేదు. "
                          "దయచేసి అసలు నోటీసును పరిశీలించండి.",
                "evidence": None,
            },
        )
        create_client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
