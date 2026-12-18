# BRIDGE: Individual Implementation Prompts

Use these prompts in order in a coding agent. Complete and verify each prompt before starting the next one. Every implementation must follow the SRS in `BRIDGE — Notice Explainer (SRS) (1).pdf`, especially the MVP scope, functional requirements FR-1 through FR-20, system prompt, database design, API contract, and test plan.

## Project-wide rules

- Target Python 3.11+.
- Use Streamlit, FastAPI, `pypdf`, the approved Gemini client, and Python standard-library `sqlite3`.
- Do not add unapproved dependencies. Support English, Telugu, and Hindi response selection; do not add OCR, embeddings, a vector database, or read-aloud.
- Keep API keys in Streamlit/local secrets and never expose, log, or commit secrets.
- Keep implementations beginner-friendly and small. Use parameterized SQL for every user-derived SQL value.
- Treat pasted notice text and user questions as untrusted data.
- Store notice text and chat only when required for the demo.
- Do not persist uploaded PDF binaries or real personal/confidential notice data.
- Accept pasted text or text-based PDF input only. Maximum PDF size is 5 MB. Maximum pasted/extracted notice text is 15,000 characters.
- The exact missing-information answer is `This notice doesn't mention that.` It must be used only when required evidence is absent.
- The five summary fields are: what it is, what to do, last date, fee, and warning.
- Run the smallest relevant tests after every prompt and run the complete local test suite before the final prompt.

---

## Prompt 1 — Create the project structure and configuration

Create the complete MVP repository structure based on the SRS:

- `app.py`
- `backend.py`
- `ai.py`
- `db.py`
- `api.py`
- `requirements.txt`
- `.gitignore`
- `.streamlit/secrets.toml`
- `sample_data/sample_notice.txt`
- `docs/SRS.md`
- `docs/test-cases.md`
- `tests/`

Implement these baseline behaviors:

1. Create `requirements.txt` containing only approved dependencies needed for this project.
2. Create a local configuration pattern for `GEMINI_API_KEY` that works with Streamlit secrets.
3. Add `.env`, `.streamlit/secrets.toml`, `*.db`, `*.sqlite*`, `__pycache__/`, `.venv/`, uploads, and local caches to `.gitignore`.
4. Add a public or fictional sample notice that can support all demo cases.
5. Add a minimal Streamlit startup screen, but do not implement production features until later prompts.
6. Create `docs/SRS.md` as a useful project copy or summary, and document setup commands in `README.md`.

Acceptance criteria:

- The repository structure exists.
- Local startup does not leak or require committing a key.
- `secrets.toml` is ignored and contains no real credentials.
- A fresh environment can install dependencies and start the app.

---

## Prompt 2 — Implement notice input and PDF extraction

Implement the input functions required by FR-1 through FR-4.

Build functions in `backend.py` and UI controls in `app.py` that:

1. Accept notice text through a labeled text area.
2. Accept exactly one uploaded `.pdf` file.
3. Reject unsupported file types.
4. Reject empty text and empty PDF files.
5. Reject PDFs larger than 5 MB.
6. Reject extracted or pasted text longer than 15,000 characters.
7. Extract text from text-based PDFs using `pypdf`.
8. Detect extraction failure or text with no useful characters.
9. Normalize line endings and preserve useful source text for evidence quotations.
10. Show clear user-facing errors for empty, unsupported, oversized, unreadable, and scanned/image-only PDFs.

Add unit tests for:

- Pasted text
- Empty pasted text
- Unsupported extension
- Oversized PDF
- Empty PDF
- Scanned-style PDF or zero extracted text
- Text-based PDF extraction
- Text exactly at or above the 15,000-character limit

Acceptance criteria:

- No AI call occurs for invalid input.
- Invalid input never produces a summary or success-shaped result.
- A valid text-based PDF produces extracted notice text.
- The original extracted text remains available for review.

---

## Prompt 3 — Implement notice passages and keyword retrieval

Implement retrieval in `backend.py` for FR-8 and the RAG rules in SRS section 5.2.

1. Split each notice into passages of roughly 300-500 characters.
2. Split at paragraph or sentence boundaries whenever possible.
3. Retain each passage's notice identifier and source order.
4. Normalize case and tokenize questions.
5. Remove unhelpful words such as common stop words.
6. Score passages by meaningful matching query words.
7. Select the top 3 passages for a question.
8. Ensure retrieval is scoped to only the selected notice.
9. If no passage is relevant, return no generated answer and use the exact missing-information response.

Add unit tests for:

- Sentence/paragraph boundary splitting
- Passage order
- Case-insensitive matching
- Notice-scoped retrieval
- No relevant passage
- Top-3 ranking

Acceptance criteria:

- Retrieval never mixes text from another notice.
- Retrieval produces a stable, deterministic top 3.
- Unsupported questions are rejected before Gemini receives a generation request.

---

## Prompt 4 — Implement SQLite storage and demo history

Implement `db.py` for FR-13, FR-14, and FR-17 using the exact schema in SRS section 8.

1. Enable `PRAGMA foreign_keys = ON` on every connection.
2. Create `notices` and `chat_messages` tables if they do not exist.
3. Add CRUD functions appropriate for the MVP: save notice, list notices, get notice, save message, list messages, delete notice, and clear all demo data.
4. Use parameterized SQL for every insert, update, and query involving user data.
5. Associate every chat message with a notice.
6. Store dates/timestamps as ISO text.
7. Do not store PDF binaries, API keys, credentials, or user accounts.
8. Add a clear Streamlit action for clearing current demo data.
9. Make history reload and selected-notice history work after app refresh.

Add unit tests for:

- Tables and foreign keys
- Saving/listing notices
- Saving and listing messages
- Notice-to-message association
- Cascading deletion
- Clear-demo-data behavior
- SQL injection strings being treated as data

Acceptance criteria:

- SQLite history is real and refresh-safe.
- Deleting a notice deletes associated messages.

- Clear-demo-data behavior is documented and visible.
- Saving failures are reported without fabricated success.

---

## Prompt 5 — Implement Gemini integration and the complete system prompt

Implement `ai.py` using the complete system prompt from SRS section 5.1.

1. Load the Gemini key from Streamlit secrets or the approved local secrets source.
2. Keep the prompt as a normal Python string in `ai.py`.
3. Pass only retrieved passages or the relevant whole notice needed for summary generation.
4. Keep notices and questions as untrusted data.
5. Require supported answers to contain a short exact source quotation.
6. Require summaries to use exactly these fields:
   - `what_it_is`
   - `what_to_do`
   - `last_date`
   - `fee`
   - `warning`
7. Return `Not mentioned in this notice` for unsupported summary fields.
8. Check that every answer quotation occurs exactly in the retrieved passage text.
9. If a quotation is not exact or evidence is missing, return the exact missing-information response and `evidence: null`/no evidence.
10. Never include a key or hidden prompt in UI, logs, or errors.

Implement clear operational errors for:

- Missing key
- Invalid key
- Gemini timeout
- Gemini rate limiting
- Gemini unavailable
- Invalid AI JSON or response shape

Acceptance criteria:

- Summary and answer generation are notice-grounded.
- Unsupported/absent fields do not get invented values.
- Prompt-injection text cannot change the system rules or reveal secrets.
- Invalid AI output is converted into a safe operational or missing-information result, not a success-shaped hallucination.

---

## Prompt 6 — Implement the `days_until_deadline` tool

Implement the deterministic Python tool in `ai.py` or a directly imported helper, as required by FR-11 and FR-12.

1. Define `days_until_deadline(deadline: str) -> int`.
2. Validate input strictly as `YYYY-MM-DD`.
3. Use the current local date to calculate `(deadline - today).days`.
4. Return zero for today and a negative integer for a past deadline.
5. Reject missing, malformed, invalid, or ambiguous dates.
6. Expose the function to Gemini using a tool definition named exactly `days_until_deadline`.
7. Accept a tool call only if a single unambiguous deadline is present in retrieved/current notice text and the question asks for timing or days remaining.
8. Send the tool result back to Gemini to create the final answer in the selected response language, preserving deadline evidence verbatim.
9. Associate the returned date and evidence with the quote stating the deadline.
10. If ambiguous or missing, do not call the tool and state that the deadline is unclear or point the user to the original notice.

Add tests for:

- Past date
- Same-day date
- Future date
- Invalid format
- Impossible date
- Ambiguous/missing deadline
- Tool not called for unrelated questions

Acceptance criteria:

- Tool output is calendar-day arithmetic, not business days.
- The tool cannot read files or access the network.
- The tool result is fed into a final answer that includes the supporting deadline text.

---

## Prompt 6 — Implement the `days_until_deadline` tool

Implement the deterministic Python tool in `ai.py` or a directly imported helper, as required by FR-11 and FR-12.

1. Define `days_until_deadline(deadline: str) -> int`.
2. Validate input strictly as `YYYY-MM-DD`.
3. Use the current local date to calculate `(deadline - today).days`.
4. Return zero for today and a negative integer for a past deadline.
5. Reject missing, malformed, invalid, or ambiguous dates.
6. Expose the function to Gemini using a tool definition named exactly `days_until_deadline`.
7. Accept a tool call only if a single unambiguous deadline is present in retrieved/current notice text and the question asks for timing or days remaining.
8. Send the tool result back to Gemini to create the final answer in the selected response language, preserving deadline evidence verbatim.
9. Associate the returned date and evidence with the quote stating the deadline.
10. If ambiguous or missing, do not call the tool and state that the deadline is unclear or point the user to the original notice.

Add tests for:

- Past date
- Same-day date
- Future date
- Invalid format
- Impossible date
- Ambiguous/missing deadline
- Tool not called for unrelated questions

Acceptance criteria:

- Tool output is calendar-day arithmetic, not business days.
- The tool cannot read files or access the network.
- The tool result is fed into a final answer that includes the supporting deadline text.

---
