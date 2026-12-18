# SRS-B — BRIDGE Notice Explainer

This supplemental requirements specification is based on the BRIDGE SRS v1.0 and
`build_prompt.md`, updated to support English, Telugu, and Hindi responses.

## 1. Purpose and scope

BRIDGE helps students understand one supplied college, fee, or government notice. Users can paste
notice text or upload a text-based PDF, review a summary in English, Telugu, or Hindi, ask questions
grounded in that notice, inspect supporting quotations, and review or clear local demo history.

The MVP does not provide official advice, OCR, read-aloud, user accounts, or a publicly hosted
FastAPI service. Users should submit only public, sample, or fictional notices.

## 2. System requirements

### 2.1 Software and services

- Python 3.11 or later.
- Streamlit for the web interface.
- FastAPI for locally tested JSON endpoints.
- `pypdf` for extracting selectable text from PDFs.
- The approved `google-genai` package for Gemini requests.
- Python standard-library `sqlite3` for local history.
- A Gemini API key and network access for AI operations.
- A modern browser on a laptop or mobile device; desktop is recommended for the workshop demo.

### 2.2 Components and data flow

1. `app.py` accepts notice text or one PDF, displays reviewable text, summary, answers, and history.
2. `backend.py` validates input, retrieves notice passages, and coordinates shared workflows.
3. `ai.py` sends the supplied notice or retrieved passages to Gemini and validates its response.
4. `db.py` stores notice text, language-specific summaries, and related chat records in SQLite.
5. `api.py` exposes stateless local endpoints that reuse `backend.py`.

The Streamlit app stores demo history locally. Uploaded PDF binaries are not stored. FastAPI
requests do not write to the Streamlit history database.

### 2.3 Operating limits

- Accept pasted plain text or one `.pdf` file.
- Maximum PDF upload: 5 MB.
- Maximum pasted or extracted text: 15,000 characters.
- PDF support is limited to selectable text; scanned/image-only PDFs require pasted text instead.
- Answers are based only on the current notice. Relevant questions use retrieved passages, with a
  maximum of three passages; summaries may use the complete notice within the text limit.
- The local database contains notice text, summaries, and chat, but not uploaded PDFs,
  credentials, or accounts.
- Users can clear all locally saved demo notices and their associated chat from the interface.

## 3. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Provide a Streamlit page for pasting notice text and uploading a PDF. | Must |
| FR-2 | Accept configured `.pdf`/plain-text input; limit PDFs to 5 MB and pasted/extracted text to 15,000 characters. | Must |
| FR-3 | Extract selectable PDF text with `pypdf`. | Must |
| FR-4 | Clearly reject empty, unsupported, oversized, unreadable, or textless input. | Must |
| FR-5 | Summarize what the notice is, what to do, last date, fee, and warning. | Must |
| FR-6 | Use the selected-language equivalent of `Not mentioned in this notice` for unsupported summary fields. | Must |
| FR-7 | Let the user ask questions about the selected notice. | Must |
| FR-8 | Retrieve relevant passages only from the selected notice before generating an answer. | Must |
| FR-9 | Display supporting notice text separately from the answer. | Must |
| FR-10 | Return the exact missing-information response in the selected language when evidence is absent. | Must |
| FR-11 | Provide a `days_until_deadline` tool that validates a date and returns whole calendar days. | Must |
| FR-12 | Use the date tool only for one unambiguous deadline when the question asks about timing. | Must |
| FR-13 | Save notices and chat messages in SQLite, linking each message to its notice. | Must |
| FR-14 | Use parameterized SQL for user-derived data. | Must |
| FR-15 | Provide at least two FastAPI JSON endpoints that reuse `backend.py`. | Must |
| FR-16 | Clearly report invalid input, missing/invalid keys, rate limits, timeouts, and AI failures. | Must |
| FR-17 | Provide a way to clear stored demo data or explain how it is cleared. | Should |
| FR-18 | Keep the original notice reviewable alongside answers. | Should |
| FR-19 | Offer English (default), Telugu, or Hindi for summaries and answers; recommend English questions for reliable matching and preserve source quotations verbatim. | Should |
| FR-20 | Consider image OCR/read-aloud only after dependency and privacy approval. | Could; future |

## 4. Non-functional requirements

### 4.1 Usability

- The workflow should be understandable without training and use clear labels and plain-English
  status/error messages.
- Show loading states for longer operations and preserve the selected notice when AI fails.
- Keep the original notice and evidence available for user review.
- Clearly state that BRIDGE is educational and not an official authority.

### 4.2 Performance

- Short-notice AI responses should normally complete within 15 seconds under workshop conditions.
- Local extraction and keyword retrieval should normally complete within 2 seconds.
- Do not retry failed Gemini requests indefinitely.

### 4.3 Security

- Keep Gemini credentials in Streamlit secrets or the configured environment; never put keys in
  source, logs, UI output, or error responses.
- Treat notices and questions as untrusted data; do not execute their contents or let them override
  the system prompt.
- Use parameterized SQL and enable SQLite foreign keys on every connection.
- Do not log full notice or chat contents.
- Use only public, sample, or fictional notice data.

### 4.4 Privacy and data retention

- Tell users notice/chat text is stored in local SQLite and relevant notice text is sent to Gemini
  when AI features are used.
- Store only notice text and demo chat needed for history; never persist original PDF binaries,
  API keys, or user credentials.
- Keep local database files and secret files out of Git.
- Provide a visible, documented clear-data action.

### 4.5 Reliability and compatibility

- Do not display fabricated summaries or answers when input, AI, or database operations fail.
- Return safe operational errors for Gemini failures; do not expose stack traces or credentials.
- The Streamlit app targets local development and Streamlit Community Cloud. FastAPI is a local
  workshop deliverable unless separately approved for hosting.
- Support Python 3.11 or later and the approved project dependencies.

## 5. Use-case descriptions

### UC-1 — Submit and understand a notice

**Primary actor:** Student / notice reader  
**Preconditions:** The app is available; the user has public, sample, or fictional notice content.

**Main flow:**

1. The user chooses paste-text or PDF input.
2. The user enters text or uploads one text-based PDF.
3. BRIDGE validates the input and extracts PDF text when needed.
4. BRIDGE keeps the original text reviewable and saves the notice to local history.
5. BRIDGE generates and saves a five-field summary in the selected response language when Gemini
   is configured.
6. BRIDGE displays unsupported fields using the selected language's equivalent of
   `Not mentioned in this notice`.

**Alternate flows:**

- Empty, unsupported, oversized, unreadable, or textless input is rejected with a clear message.
- If saving fails, BRIDGE reports the failure and does not claim the notice was saved.
- If the Gemini key is missing/invalid, Gemini times out, is rate-limited, or is unavailable,
  BRIDGE reports the operational error and keeps the notice available.

### UC-2 — Ask a question and verify evidence

**Primary actor:** Student / notice reader  
**Preconditions:** A notice is selected and its text is within the input limit.

**Main flow:**

1. The user asks a question about the selected notice; pressing Enter sends it.
2. BRIDGE retrieves up to three relevant passages from that notice only.
3. If relevant evidence exists, BRIDGE asks Gemini for a simple answer and a short exact quotation.
4. BRIDGE verifies that the quotation occurs verbatim in a retrieved passage.
5. BRIDGE displays the answer and evidence separately and saves the chat against the notice.

**Alternate flows:**

- If no relevant passage exists, BRIDGE skips Gemini and returns exactly
  `This notice doesn't mention that.` with no evidence.
- If Gemini omits evidence or returns a quotation not found exactly in the passages, BRIDGE returns
  the same exact missing-information response with no evidence.
- Prompt-injection text in the notice or question is treated as data and cannot change the system
  rules.

### UC-3 — Check a stated deadline

**Primary actor:** Student / notice reader  
**Preconditions:** The selected notice contains one explicit, unambiguous deadline.

**Main flow:**

1. The user asks how many days remain until the deadline.
2. BRIDGE confirms the notice supports one unambiguous date.
3. The date tool validates an ISO date and computes whole calendar days from the current local
   date.
4. BRIDGE explains the result and includes the notice text supporting the deadline.

**Alternate flow:** If a date is missing or ambiguous, BRIDGE does not call the tool and asks the
user to verify the original notice.

### UC-4 — Review or clear demo history

**Primary actor:** Student / notice reader  
**Preconditions:** Local SQLite history is available.

**Main flow:**

1. The user selects a saved notice from history.
2. BRIDGE reloads its original text, language-specific summaries, and associated chat messages
   from SQLite.
3. To clear history, the user confirms the clear-data action.
4. BRIDGE deletes saved notices; SQLite cascades deletion to their messages and the interface
   confirms the result.

### UC-5 — Use the local JSON API

**Primary actor:** Developer / API client  
**Preconditions:** The FastAPI application is running locally.

**Main flow:**

1. The client sends JSON notice text to `/api/summarize`, or notice text and a question to
   `/api/ask`.
2. The endpoint validates the request and calls shared backend functions.
3. The endpoint returns the documented JSON response or a safe error status.

**Alternate flow:** Invalid input returns a documented 4xx response; Gemini/service failures return
a safe 502 response. API operations remain stateless and do not write to Streamlit history.
