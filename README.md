<<<<<<< HEAD
# BRIDGE — Notice Explainer

BRIDGE is an educational notice explainer. Users can paste a notice or upload one text-based PDF,
review a five-field summary, ask questions grounded in retrieved passages, and check a clearly
stated deadline. Users can choose English, Telugu, or Hindi for AI-generated summaries and
answers; supporting notice quotations remain verbatim in the source language. Questions are best
asked in English for reliable passage matching. The app keeps the original notice reviewable and
stores notices, summaries, and chat history locally. The full source specification is `BRIDGE — Notice Explainer
(SRS) (1).pdf`, with a project summary in
[`docs/SRS.md`](docs/SRS.md) and a supplemental requirements document in
[`docs/SRSb.md`](docs/SRSb.md).

## Requirements

- Python 3.11 or later
- The approved dependencies listed in `requirements.txt`

The project uses Streamlit, FastAPI, `pypdf`, and the approved `google-genai` Gemini client.

## Setup on Windows PowerShell

From the project directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Gemini credentials

The app's AI functions read `GEMINI_API_KEY` from Streamlit secrets, or
`GEMINI_APL_KEY` from the environment:

```toml
GEMINI_API_KEY = "your-key"
```

The local `.streamlit/secrets.toml` is ignored by Git. Never commit a real key, paste it into source
or example files, or print it in logs. Configure the key in Streamlit Community Cloud app secrets
for deployment.

## Run the Streamlit app

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

In the app, choose a response language, paste a notice, or upload a JPEG, PNG, or WebP image, then
select **Generate notice summary**. BRIDGE creates the summary first and saves the notice and
summary together only after generation succeeds. Gemini extracts image text and generates
explanations. Click a clearly labeled saved notice in the sidebar to open it or
continue its conversation. Search saved notices by entering one or more title/notice words and
pressing Enter or **Search**; matching notices appear first, with the rest of history below.
Recently active notices move to the top after a chat exchange. Download the original notice,
summary, or conversation as text files. Enter sends a chat question; the answer and supporting
quote are saved with that notice.

The app accepts PDFs up to 5 MB, images up to 10 MB, and notice text up to 15,000 characters.
Scanned/image-only PDFs are not supported, but scanned notices can be submitted as JPEG, PNG, or
WebP images for Gemini Vision extraction. Gemini and Streamlit provider limits still apply; BRIDGE
does not guarantee unlimited requests or response time. Saved notice text, summaries, and chat
messages are stored in the local `bridge.db` SQLite database; uploaded PDF and image binaries are
not stored. Use **Clear all local demo data** in the sidebar to remove saved notices and their chat
history. Database and secrets files are excluded from Git.

## Run tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

Tests use mocked Gemini responses and controlled dates. They do not make live Gemini requests.

## Run the local FastAPI workshop API

Start the API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

Example summary request:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/summarize `
  -ContentType "application/json" `
  -Body '{"notice_text":"Submit the application by 20 December 2026."}'
```

Example question request:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/ask `
  -ContentType "application/json" `
  -Body '{"notice_text":"The fee is Rs. 100.","question":"What is the fee?"}'
```

The API is stateless and does not write requests to the Streamlit SQLite history. Errors use the
JSON shape `{"error":"..."}`. It returns `400` for invalid requests, `413` for oversized text,
`502` for safe Gemini failures, and a generic `500` for unexpected server errors. See the app's
OpenAPI page at `http://127.0.0.1:8000/docs`.

## Project files

- `app.py` — Streamlit entry point
- `backend.py` — shared application logic
- `ai.py` — AI prompt and Gemini integration
- `db.py` — SQLite storage
- `api.py` — FastAPI endpoints
- `sample_data/sample_notice.txt` — fictional demo notice
- `docs/test-cases.md` — acceptance and demo cases

Use only public, sample, or fictional notices. The application sends relevant notice text to Gemini
and stores demo notices and chat locally; do not use real personal or confidential data.

## Deployment

The Streamlit app can be deployed to Streamlit Community Cloud. Push the project to a Git provider,
connect that repository, select `app.py` as the entry point, and configure `GEMINI_API_KEY` in the
app's Secrets settings. This workspace currently has no Git repository configured, so deployment
must wait until a repository and cloud account are available. Do not commit
`.streamlit/secrets.toml`, API keys, or the local database. The FastAPI service remains a local
workshop API unless separately approved for hosting.
=======
# BRIDGE-NOTICE
BRIDGE is an AI-powered notice explainer that turns pasted or image-based notices into simple summaries. Users can ask questions and get clear answers in English, Hindi, or Telugu, grounded in the notice. Summaries and conversations are saved so they can be revisited later.
>>>>>>> c63af8e586d427a1acaa71979e976a924d6e981b
