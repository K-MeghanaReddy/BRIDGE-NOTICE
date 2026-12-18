"""Stateless FastAPI endpoints for notice summaries and questions."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import ai
import backend


class SummarizeRequest(BaseModel):
    notice_text: str
    response_language: ai.ResponseLanguage = "English"


class AskRequest(BaseModel):
    notice_text: str
    question: str
    response_language: ai.ResponseLanguage = "English"


app = FastAPI(title="BRIDGE Notice Explainer API", version="1.0.0")


@app.exception_handler(backend.NoticeTooLargeError)
async def notice_too_large_handler(
    request: Request,
    error: backend.NoticeTooLargeError,
) -> JSONResponse:
    del request
    return JSONResponse(status_code=413, content={"error": str(error)})


@app.exception_handler(backend.NoticeInputError)
async def invalid_input_handler(
    request: Request,
    error: backend.NoticeInputError,
) -> JSONResponse:
    del request
    return JSONResponse(status_code=400, content={"error": str(error)})


@app.exception_handler(ai.AIError)
async def ai_failure_handler(request: Request, error: ai.AIError) -> JSONResponse:
    del request
    return JSONResponse(status_code=502, content={"error": str(error)})


@app.exception_handler(RequestValidationError)
async def request_validation_handler(
    request: Request,
    error: RequestValidationError,
) -> JSONResponse:
    del request, error
    return JSONResponse(
        status_code=400,
        content={"error": "Request body must contain the required text fields."},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(
    request: Request,
    error: Exception,
) -> JSONResponse:
    del request, error
    return JSONResponse(
        status_code=500,
        content={"error": "An unexpected server error occurred."},
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report API process health without requiring Gemini credentials."""
    return {"status": "ok"}


@app.post("/api/summarize")
def summarize(request: SummarizeRequest) -> dict[str, object]:
    """Summarize a notice through the shared validation and AI workflow."""
    return {
        "summary": backend.summarize_notice(
            request.notice_text,
            language=request.response_language,
        )
    }


@app.post("/api/ask")
def ask(request: AskRequest) -> ai.AnswerResult:
    """Answer from retrieved passages in only the supplied notice."""
    return backend.ask_notice(
        request.notice_text,
        request.question,
        language=request.response_language,
    )
