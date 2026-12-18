"""Shared notice validation, retrieval, and AI workflows."""

import re
from io import BytesIO
from typing import Protocol, TypedDict

import ai
from pypdf import PdfReader
from pypdf.errors import PyPdfError


MAX_PDF_SIZE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024
MAX_NOTICE_CHARACTERS = 15_000
MAX_QUESTION_CHARACTERS = 1_000
PASSAGE_TARGET_CHARACTERS = 400
PASSAGE_MAX_CHARACTERS = 500
MAX_RETRIEVED_PASSAGES = 3
TOKEN_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
WHOLE_NOTICE_QUESTION_PATTERN = re.compile(
    r"\b(?:explain|explanation|summari[sz]e|summary|overview|describe|"
    r"when|date|dates|deadline|due\s+date|last\s+date|time|resume|resumes|"
    r"resumed|resuming|reopen|reopens|reopened|restart|restarts|restarted|"
    r"start|starts|started|begin|begins|began|close|closes|closed|closure)\b",
    re.IGNORECASE,
)
SENTENCE_BOUNDARY = re.compile(
    r"(?<=[!?])\s+|(?<!Rs\.)(?<=[.])\s+(?=[A-Z0-9])",
    re.IGNORECASE,
)
STOP_WORDS = frozenset(
    """
    a about above after again against all am an and any are as at be because been
    before being below between both but by can could did do does doing down during
    each few for from further had has have having he her here hers herself him
    himself his how i if in into is it its itself just me more most my myself no
    nor not of off on once only or other our ours ourselves out over own same she
    should so some such than that the their theirs them themselves then there
    these they this those through to too under until up very was we were what when
    where which while who whom why will with would you your yours yourself
    yourselves notice notices
    """.split()
)


class NoticeInputError(ValueError):
    """Raised when notice input is invalid or cannot be extracted."""


class NoticeTooLargeError(NoticeInputError):
    """Raised when notice text or an uploaded PDF exceeds its size limit."""


class PDFUpload(Protocol):
    name: str

    def getvalue(self) -> bytes: ...


class ImageUpload(Protocol):
    name: str
    type: str

    def getvalue(self) -> bytes: ...


class NoticePassage(TypedDict):
    text: str
    notice_id: int | str | None
    source_order: int


def normalize_notice_text(text: str) -> str:
    """Normalize line endings without changing the source wording."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def validate_pasted_text(text: str) -> str:
    """Validate and return pasted notice text, preserving its useful content."""
    if not isinstance(text, str):
        raise NoticeInputError("Notice text must be plain text.")
    normalized_text = normalize_notice_text(text)
    if not normalized_text.strip():
        raise NoticeInputError("Enter notice text before continuing.")
    if len(normalized_text) > MAX_NOTICE_CHARACTERS:
        raise NoticeTooLargeError(
            f"Notice text must be {MAX_NOTICE_CHARACTERS:,} characters or fewer."
        )
    return normalized_text


def validate_notice_text(notice_text: str) -> str:
    """Validate notice text before retrieval, AI, or persistence."""
    return validate_pasted_text(notice_text)


def validate_question(question: str) -> str:
    """Validate a question without changing its wording."""
    if not isinstance(question, str) or not question.strip():
        raise NoticeInputError("Enter a question about the notice.")
    if len(question) > MAX_QUESTION_CHARACTERS:
        raise NoticeTooLargeError(
            f"Question text must be {MAX_QUESTION_CHARACTERS:,} "
            "characters or fewer."
        )
    return question


def extract_pdf_text(file_name: str, pdf_bytes: bytes) -> str:
    """Validate a PDF upload and return its extracted, reviewable text."""
    if not file_name.lower().endswith(".pdf"):
        raise NoticeInputError("Unsupported file type. Upload a .pdf file.")
    if not pdf_bytes:
        raise NoticeInputError("The uploaded PDF is empty.")
    if len(pdf_bytes) > MAX_PDF_SIZE_BYTES:
        raise NoticeTooLargeError("The PDF is larger than the 5 MB limit.")

    try:
        reader = PdfReader(BytesIO(pdf_bytes))
        extracted_text = "\n".join(
            page.extract_text() or "" for page in reader.pages
        )
    except (PyPdfError, OSError, ValueError) as error:
        raise NoticeInputError(
            "The PDF could not be read. Upload a valid, unprotected PDF."
        ) from error

    normalized_text = normalize_notice_text(extracted_text)
    if not normalized_text.strip() or not any(
        character.isalnum() for character in normalized_text
    ):
        raise NoticeInputError(
            "No selectable text was found in this PDF. It may be scanned or "
            "image-only; paste the notice text or upload a text-based PDF."
        )
    if len(normalized_text) > MAX_NOTICE_CHARACTERS:
        raise NoticeTooLargeError(
            f"Extracted notice text must be {MAX_NOTICE_CHARACTERS:,} "
            "characters or fewer."
        )
    return normalized_text


def process_pdf(file: PDFUpload) -> str:
    """Extract and validate one uploaded PDF without retaining its bytes."""
    return extract_pdf_text(file.name, file.getvalue())


def process_image(file: ImageUpload) -> str:
    """Extract notice text from an uploaded image using Gemini Vision."""
    extension = file.name.rsplit(".", 1)[-1].casefold() if "." in file.name else ""
    supported_extensions = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    mime_type = supported_extensions.get(extension)
    if mime_type is None:
        raise NoticeInputError(
            "Unsupported image type. Upload a JPEG, PNG, or WebP image."
        )

    image_bytes = file.getvalue()
    if not image_bytes:
        raise NoticeInputError("The uploaded notice image is empty.")
    if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise NoticeTooLargeError(
            "The image is larger than the 10 MB limit."
        )

    extracted_text = ai.extract_notice_text_from_image(
        image_bytes,
        mime_type,
    )
    return validate_pasted_text(extracted_text)


def _passage_boundaries(notice_text: str) -> list[int]:
    boundaries = {
        match.start()
        for match in SENTENCE_BOUNDARY.finditer(notice_text)
    }
    boundaries.update(
        match.end()
        for match in re.finditer(r"\n\s*\n", notice_text)
    )
    return sorted(boundary for boundary in boundaries if 0 < boundary < len(notice_text))


def _hard_boundary(notice_text: str, start: int) -> int:
    limit = min(start + PASSAGE_MAX_CHARACTERS, len(notice_text))
    if limit == len(notice_text):
        return limit
    boundary = notice_text.rfind(" ", start + 1, limit)
    if boundary <= start:
        return limit
    return boundary + 1


def split_notice_into_passages(
    notice_text: str,
    notice_id: int | str | None = None,
) -> list[NoticePassage]:
    """Split notice text into ordered passages near 400 characters."""
    normalized_text = validate_notice_text(notice_text)
    passage_texts: list[str] = []
    boundaries = _passage_boundaries(normalized_text)
    start = 0
    while len(normalized_text) - start > PASSAGE_MAX_CHARACTERS:
        lower_bound = start + max(1, PASSAGE_TARGET_CHARACTERS - 150)
        upper_bound = start + PASSAGE_MAX_CHARACTERS
        preferred = [
            boundary
            for boundary in boundaries
            if lower_bound <= boundary <= upper_bound
        ]
        if preferred:
            end = min(
                preferred,
                key=lambda boundary: abs(
                    boundary - (start + PASSAGE_TARGET_CHARACTERS)
                ),
            )
        else:
            end = _hard_boundary(normalized_text, start)
        if end <= start:
            end = min(start + PASSAGE_MAX_CHARACTERS, len(normalized_text))
        passage_text = normalized_text[start:end]
        if passage_text.strip():
            passage_texts.append(passage_text)
        start = end
    remainder = normalized_text[start:]
    if remainder.strip():
        passage_texts.append(remainder)

    return [
        {
            "text": passage,
            "notice_id": notice_id,
            "source_order": source_order,
        }
        for source_order, passage in enumerate(passage_texts)
    ]


def _meaningful_tokens(text: str) -> set[str]:
    return {
        token
        for token in TOKEN_PATTERN.findall(text.casefold())
        if token not in STOP_WORDS
    }


def retrieve_passages(
    notice_text: str,
    question: str,
    notice_id: int | str | None = None,
) -> list[NoticePassage]:
    """Return up to three deterministic, relevant passages from one notice."""
    validated_notice = validate_notice_text(notice_text)
    validated_question = validate_question(question)
    query_tokens = _meaningful_tokens(validated_question)
    if not query_tokens:
        return []

    ranked: list[tuple[int, int, NoticePassage]] = []
    for passage in split_notice_into_passages(validated_notice, notice_id):
        score = len(query_tokens & _meaningful_tokens(passage["text"]))
        if score:
            ranked.append((score, passage["source_order"], passage))
    ranked.sort(key=lambda result: (-result[0], result[1]))
    return [passage for _, _, passage in ranked[:MAX_RETRIEVED_PASSAGES]]


def summarize_notice(
    notice_text: str,
    language: ai.ResponseLanguage = "English",
) -> ai.SummaryResult:
    """Validate and summarize a complete notice through the shared AI module."""
    language = ai.validate_response_language(language)
    return ai.generate_summary(
        validate_notice_text(notice_text),
        language=language,
    )


def ask_notice(
    notice_text: str,
    question: str,
    notice_id: int | str | None = None,
    language: ai.ResponseLanguage = "English",
) -> ai.AnswerResult:
    """Retrieve evidence from one notice and request a verified answer."""
    language = ai.validate_response_language(language)
    validated_notice = validate_notice_text(notice_text)
    validated_question = validate_question(question)
    if WHOLE_NOTICE_QUESTION_PATTERN.search(validated_question):
        return ai.answer_question(
            validated_question,
            [validated_notice],
            language=language,
        )

    retrieval_question = validated_question
    if ai.needs_day_count(validated_question):
        retrieval_question = (
            f"{validated_question} deadline due date closing closes "
            "submit application apply last"
        )
    passages = retrieve_passages(
        validated_notice,
        retrieval_question,
        notice_id,
    )
    if not passages and ai.needs_day_count(validated_question):
        return {
            "answer": ai.deadline_unclear_response(language),
            "evidence": None,
        }
    evidence_passages = (
        [passage["text"] for passage in passages]
        if passages
        else [validated_notice]
    )
    return ai.answer_question(
        validated_question,
        evidence_passages,
        language=language,
    )
