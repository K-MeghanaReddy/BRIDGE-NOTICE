# BRIDGE Test Cases and Demo Checklist

Use only public or fictional notices. Automated tests mock Gemini and control the local date; they
do not make live API requests.

## Automated coverage

| Area | Covered behavior |
|---|---|
| Input and PDF | Empty/pasted input, unsupported extension, empty/oversized/unreadable PDF, scanned or textless PDF, extraction, normalized line endings, 15,000-character boundary |
| Retrieval | Sentence/paragraph splitting, source order and text preservation, case-insensitive terms, notice scope, stop words, no match, deterministic top three |
| Shared backend | Validation before AI, summary delegation, evidence-relevant retrieval, full-notice fallback for paraphrased/date questions, unsupported question refusal, deadline retrieval |
| Gemini | Summary fields, exact evidence, refusal on absent/unverified evidence, prompt-injection isolation, safe credential and service errors |
| Deadline | Past/today/future arithmetic, malformed/impossible dates, ambiguous/missing deadline, unrelated-question tool suppression, verified two-step tool response |
| SQLite | Schema, foreign keys, save/list/reload, language-specific summaries, atomic question/answer history, recent-chat ordering, cascade deletion, clear-data, parameterized input |
| FastAPI | Health, language-aware summary, supported/unsupported ask, empty/invalid/oversized input, safe AI failure and generic server error |
| Streamlit | Clickable saved-notice history, matching-first search ordering, immediate chat-history refresh, notice/summary/conversation downloads, summary-first persistence, Enter-submitted chat persistence, and hiding empty AI sections when the Gemini key is missing |

Run the complete suite from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

## Manual demo checklist

- [ ] Select **Try a fictional sample**, then choose a response language and select **Save notice and explain**.
- [ ] Upload a valid text-based PDF and inspect extracted text.
- [ ] Try an unsupported file, empty PDF, oversized PDF, and scanned-style PDF; verify each has a clear error.
- [ ] Confirm the five-field summary appears after saving; absent fields should use the selected language's missing-value text.
- [ ] Change to Telugu or Hindi and confirm a language-specific summary can be generated and is retained for that notice.
- [ ] Ask a supported fee or action question and inspect the evidence quotation separately.
- [ ] Press Enter in the chat input and confirm the question is sent without Ctrl+Enter.
- [ ] Ask about information not in the notice; verify the exact refusal and no evidence.
- [ ] Ask how many days remain until one explicit deadline; verify the quoted deadline.
- [ ] Ask for timing when a date is missing or ambiguous; verify BRIDGE does not calculate.
- [ ] Refresh and reload the saved notice, summary, and chat history.
- [ ] Clear demo history and confirm saved notices and chats are removed.
- [ ] Start FastAPI and check `/api/health`, `/api/summarize`, and `/api/ask`.
- [ ] Try the app without a Gemini key; verify one clear setup message appears and empty summary/chat placeholders and the disabled chat input are hidden.
- [ ] Review the privacy notice and explain local SQLite storage and Gemini processing.

## Observed local results

Final local verification: **80 unit tests passed** with
`.\.venv\Scripts\python.exe -m unittest discover -v`. Python compilation and Pylance diagnostics
were clean. Streamlit `AppTest` loaded the page and submitted a chat question without exceptions;
the question, answer, and evidence were saved to an isolated SQLite database. FastAPI returned
`{"status":"ok"}` from `/api/health`, and the running Streamlit page returned HTTP 200. Gemini was
mocked for tests; no live Gemini request or cloud deployment was performed.
