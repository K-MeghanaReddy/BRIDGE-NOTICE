"""Streamlit interface for the BRIDGE notice explainer."""

import re
import sqlite3
from pathlib import Path

import streamlit as st

import ai
import backend
import db


st.set_page_config(
    page_title="BRIDGE — Notice Explainer",
    page_icon="📄",
    layout="wide",
)

if "bridge_view_initialized" not in st.session_state:
    st.session_state.pop("selected_notice_id", None)
    st.session_state["bridge_view_initialized"] = True

SUMMARY_LABELS: dict[ai.ResponseLanguage, tuple[str, str, str, str, str]] = {
    "English": ("What it is", "What to do", "Last date", "Fee", "Warning"),
    "Telugu": (
        "ఈ నోటీసు గురించి",
        "మీరు చేయాల్సింది",
        "చివరి తేదీ",
        "ఫీజు",
        "హెచ్చరిక",
    ),
    "Hindi": (
        "यह सूचना किस बारे में है",
        "क्या करना है",
        "अंतिम तिथि",
        "शुल्क",
        "चेतावनी",
    ),
}


def _notice_title(notice: db.NoticeRecord) -> str:
    filename = notice["filename"]
    if filename and filename != "Pasted notice":
        return filename

    lines = [line.strip() for line in notice["notice_text"].splitlines() if line.strip()]
    subject = next(
        (
            line.split(":", 1)[1].strip()
            for line in lines[:12]
            if line.casefold().startswith(("subject:", "title:"))
            and ":" in line
        ),
        None,
    )
    title = subject or next(
        (line for line in lines if line.casefold() != "notice"),
        "Pasted notice",
    )
    return title if len(title) <= 64 else f"{title[:61]}..."


def _notice_matches_search(notice: db.NoticeRecord, query: str) -> bool:
    all_terms = re.findall(r"[^\W_]+", query.casefold(), flags=re.UNICODE)
    if not all_terms:
        return True
    searchable_text = " ".join(
        (
            notice["filename"] or "",
            _notice_title(notice),
            notice["notice_text"],
        )
    ).casefold()
    terms = [term for term in all_terms if term not in backend.STOP_WORDS]
    if not terms:
        return " ".join(all_terms) in searchable_text
    return any(term in searchable_text for term in terms)


st.markdown(
    """
    <style>
    :root {
        --bridge-ink: #183529;
        --bridge-muted: #5b6d61;
        --bridge-paper: #f7faf7;
        --bridge-line: #dce7de;
        --bridge-green: #2e6846;
        --bridge-panel: #ffffff;
        --bridge-input: #ffffff;
        --bridge-input-edge: #367b50;
        --bridge-output-edge: #9dc9a7;
    }

    .stApp {
        background:
            radial-gradient(ellipse at 12% 0%, rgba(211, 231, 215, .42), transparent 34rem),
            var(--bridge-paper);
        color: var(--bridge-ink);
        font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
        color-scheme: light;
    }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stToolbar"] { right: 1.5rem; }
    [data-testid="stAppDeployButton"] { display: none !important; }
    [data-testid="stMainBlockContainer"] {
        max-width: 1180px;
        padding-top: .8rem;
        padding-bottom: 5rem;
    }
    [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {
        gap: .65rem;
    }
    [data-testid="stSidebar"] {
        background: #eff5f0;
        border-right: 1px solid var(--bridge-line);
    }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
        color: var(--bridge-muted);
    }

    .bridge-appbar {
        display: flex;
        align-items: center;
        margin: .1rem 0 .75rem;
        padding: 0 3rem 1rem 0;
        border-bottom: 1px solid var(--bridge-line);
    }
    .bridge-brand {
        display: flex;
        align-items: center;
        gap: .7rem;
    }
    .bridge-brand-mark {
        display: grid;
        width: 44px;
        height: 44px;
        place-items: center;
        border-radius: 11px;
        background: var(--bridge-green);
        box-shadow: 0 4px 10px rgba(49, 93, 78, .18);
        color: white;
        font-size: 1.1rem;
        font-weight: 700;
    }
    .bridge-brand-mark svg {
        width: 29px;
        height: 29px;
    }
    .bridge-brand-name {
        color: var(--bridge-green);
        font-size: 1.45rem;
        font-weight: 800;
        letter-spacing: .09em;
    }
    @media (max-width: 760px) {
        [data-testid="stMainBlockContainer"] { padding: 1rem 1rem 3rem; }
        .bridge-appbar { margin-bottom: .65rem; }
    }

    h2, h3 {
        color: var(--bridge-ink) !important;
        font-family: system-ui, -apple-system, "Segoe UI", sans-serif !important;
        letter-spacing: -.025em;
    }
    h2 {
        margin-top: .4rem !important;
        margin-bottom: .2rem !important;
        font-size: 1.75rem !important;
    }
    [data-testid="stMarkdownContainer"] p,
    [data-testid="stCaptionContainer"] {
        color: var(--bridge-muted);
    }
    [data-testid="stAlertContainer"] {
        border: 1px solid var(--bridge-line);
        border-radius: 11px;
        background: var(--bridge-panel) !important;
        padding-top: .15rem;
        padding-bottom: .15rem;
    }
    [data-testid^="stAlertContent"] {
        background: transparent !important;
        color: var(--bridge-ink) !important;
    }
    [data-testid="stAlertContainer"] p {
        color: var(--bridge-ink) !important;
        font-size: .82rem !important;
        line-height: 1.4 !important;
    }
    [data-testid="stTextArea"] textarea,
    [data-testid="stTextInput"] input,
    [data-testid="stFileUploader"] section,
    [data-testid="stChatInput"] textarea {
        border-color: #cadbcc;
        border-radius: 12px;
        background: var(--bridge-input);
        color: var(--bridge-ink);
    }
    .st-key-notice_draft [data-testid="stTextArea"] textarea {
        border: 1.5px solid #679477;
        border-radius: 14px;
        padding: 1rem 1.05rem;
        background:
            linear-gradient(180deg, #ffffff 0%, #fbfdfb 100%);
        font-size: .96rem;
        line-height: 1.65;
        transition: border-color .18s ease, box-shadow .18s ease;
    }
    .st-key-notice_draft [data-testid="stTextArea"] textarea:hover {
        border-color: #367b50;
    }
    .st-key-notice_draft [data-testid="stTextArea"] textarea:focus {
        border-color: #2e6846;
        box-shadow: 0 0 0 2px rgba(54,123,80,.18);
    }
    [data-testid="stChatInput"] textarea {
        border: 1.5px solid var(--bridge-input-edge);
        transition: border-color .18s ease, box-shadow .18s ease;
    }
    [data-testid="stChatInput"] textarea:focus {
        border-color: #2e6846;
        box-shadow: 0 0 0 2px rgba(54,123,80,.18);
    }
    [class*="st-key-summary_"] [data-testid="stVerticalBlockBorderWrapper"] {
        border-left: 4px solid var(--bridge-output-edge) !important;
    }
    [class*="st-key-answer_"] [data-testid="stVerticalBlockBorderWrapper"] {
        border-left: 4px solid var(--bridge-output-edge) !important;
    }
    [data-testid="stTextArea"] textarea:focus,
    [data-testid="stTextInput"] input:focus {
        border-color: var(--bridge-input-edge);
        box-shadow: 0 0 0 1px var(--bridge-input-edge);
    }
    [data-testid="stTextArea"] textarea::placeholder,
    [data-testid="stTextInput"] input::placeholder,
    [data-testid="stChatInput"] textarea::placeholder {
        color: #61786a;
        opacity: 1;
    }
    .bridge-paste-guide {
        margin: .35rem 0 .65rem;
        padding: 1rem 1.1rem;
        border: 1px solid #dce9de;
        border-left: 4px solid #6eaa7a;
        border-radius: 12px;
        background: linear-gradient(110deg, #f0f7f0 0%, #fbfdfb 78%);
    }
    .bridge-paste-guide strong {
        display: block;
        margin-bottom: .2rem;
        color: #183529;
        font-size: .98rem;
        font-weight: 700;
    }
    .bridge-paste-guide span {
        display: block;
        color: #5b6d61;
        font-size: .84rem;
        line-height: 1.5;
    }
    .react-aria-ComboBox [role="group"] {
        overflow: hidden;
        border: 1px solid #cadbcc;
        border-radius: 12px;
        background: var(--bridge-input);
    }
    .react-aria-ComboBox input[role="combobox"] {
        border: 0;
        background: transparent !important;
        color: var(--bridge-ink);
    }
    .react-aria-ComboBox button {
        border: 0;
        background: transparent;
        color: var(--bridge-ink);
    }
    [role="listbox"] {
        border: 1px solid var(--bridge-line);
        background: var(--bridge-panel);
    }
    [role="option"] {
        color: var(--bridge-ink);
    }
    [role="option"]:hover,
    [role="option"][aria-selected="true"] {
        background: #e6f1e8;
        color: var(--bridge-ink);
    }
    [data-testid="stWidgetLabel"] p,
    [data-testid="stWidgetLabel"] label {
        color: var(--bridge-ink);
    }
    .stButton > button:not([kind="primary"]) {
        min-height: 2.45rem;
        border: 1px solid #cadbcc;
        border-radius: 9px;
        background: #ffffff;
        color: var(--bridge-ink);
        font-weight: 600;
    }
    .stButton > button[kind="primary"],
    [data-testid="stFormSubmitButton"] button {
        min-height: 2.7rem;
        border: 1px solid #2e6846;
        border-radius: 10px;
        background: #2e6846;
        color: white;
        font-weight: 600;
        transition: transform .18s ease, box-shadow .18s ease, background .18s ease;
    }
    .stButton > button:not([kind="primary"]):hover {
        border-color: #91b99a;
        background: #eff6f0;
        color: var(--bridge-ink);
    }
    .stButton > button[kind="primary"]:hover,
    [data-testid="stFormSubmitButton"] button:hover {
        border-color: #24563d;
        background: #24563d;
        box-shadow: 0 6px 14px rgba(36, 72, 60, .18);
        color: white;
        transform: translateY(-1px);
    }
    [data-testid="stSidebar"] .stButton > button[kind="primary"],
    [data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button {
        border-color: #96bd9d;
        background: #c8dfcb;
        color: #214c34;
        box-shadow: none;
    }
    [data-testid="stSidebar"] .stButton > button[kind="primary"]:hover,
    [data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button:hover {
        border-color: #7da986;
        background: #bad6bf;
        color: #183529;
        transform: translateY(-1px);
    }
    [data-testid="stExpander"] {
        border-color: var(--bridge-line);
        border-radius: 12px;
        background: var(--bridge-panel);
    }
    [data-testid="stRadioOption"] {
        padding: .35rem .65rem;
        border: 1px solid #d5e2d7;
        border-radius: 9px;
        background: #ffffff;
        color: var(--bridge-ink);
    }
    [data-testid="stRadioOption"][data-selected="true"] {
        border-color: #4b8a5e;
        background: #e8f2ea;
    }
    [data-testid="stRadioOption"][data-selected="true"] > div > div:first-child {
        border-color: #2e6846 !important;
        background-color: #2e6846 !important;
    }
    [data-testid="stVerticalBlockBorderWrapper"] {
        border: 1px solid var(--bridge-line) !important;
        border-radius: 16px;
        background: var(--bridge-panel);
        box-shadow: 0 8px 24px rgba(24, 53, 41, .07);
    }
    [data-testid="stBottom"] { background: var(--bridge-paper); }
    </style>
    <header class="bridge-appbar">
      <div class="bridge-brand">
        <div class="bridge-brand-mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M3 11h26M6 11c0 8 4 13 10 13s10-5 10-13M5 25h22M10 11v14m12-14v14"
              stroke="white" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </div>
        <div><span class="bridge-brand-name">BRIDGE</span></div>
      </div>
    </header>
    """,
    unsafe_allow_html=True,
)

ai_status_message: str | None = None
try:
    ai.get_api_key()
except ai.MissingAPIKeyError:
    ai_available = False
    ai_status_message = (
        "Gemini is not configured. Add GEMINI_API_KEY to "
        ".streamlit/secrets.toml, then restart BRIDGE to generate summaries "
        "and ask questions."
    )
except ai.AIConfigurationError as error:
    ai_available = False
    ai_status_message = f"Gemini configuration problem: {error}"
else:
    ai_available = True

database_ready = True
try:
    db.initialize_database()
except (OSError, sqlite3.Error):
    database_ready = False
    st.error(
        "Local history is unavailable. Notices cannot be saved until the "
        "database is accessible."
    )

response_language = st.selectbox(
    "Response language",
    options=ai.SUPPORTED_RESPONSE_LANGUAGES,
    format_func=lambda value: {
        "English": "English",
        "Telugu": "తెలుగు — Telugu",
        "Hindi": "हिन्दी — Hindi",
    }[value],
    key="response_language",
)

pasted_text = ""
uploaded_image = None

with st.container():
    with st.container(border=True):
        st.subheader("Add your notice")
        st.caption("Choose how you want to share it.")
        input_method = st.radio(
            "Notice format",
            ("Paste text", "Upload image"),
            horizontal=True,
            label_visibility="collapsed",
        )
        if input_method == "Paste text":
            if st.button("Try a fictional sample"):
                try:
                    sample_path = (
                        Path(__file__).resolve().parent
                        / "sample_data"
                        / "sample_notice.txt"
                    )
                    st.session_state["notice_draft"] = sample_path.read_text(
                        encoding="utf-8"
                    )
                except OSError:
                    st.error("The fictional sample notice could not be loaded.")
            st.markdown(
                """
                <div class="bridge-paste-guide">
                  <strong>Start with the words on the page.</strong>
                  <span>Paste the complete notice, including dates, fees, and
                  instructions. BRIDGE will help make the important details
                  easier to understand.</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            pasted_text = st.text_area(
                "Your notice text",
                height=320,
                placeholder=(
                    "Paste or type the complete notice here...\n\n"
                    "For example: Applications close on 20 December. "
                    "Submit the completed form to the office."
                ),
                key="notice_draft",
            )
        elif input_method == "Upload image":
            uploaded_image = st.file_uploader(
                "Choose a notice image (JPEG, PNG, or WebP; maximum 10 MB)",
                type=["jpg", "jpeg", "png", "webp"],
                accept_multiple_files=False,
            )

        if st.button(
            "Generate notice summary",
            type="primary",
            disabled=not database_ready or not ai_available,
        ):
            try:
                if input_method == "Paste text":
                    notice_text = backend.validate_notice_text(pasted_text)
                    filename = "Pasted notice"
                elif input_method == "Upload image":
                    if uploaded_image is None:
                        raise backend.NoticeInputError(
                            "Upload one notice image before continuing."
                        )
                    notice_text = backend.process_image(uploaded_image)
                    filename = uploaded_image.name
                else:
                    raise backend.NoticeInputError(
                        "Choose paste text or upload an image."
                    )
            except backend.NoticeInputError as error:
                st.error(str(error))
            except ai.AIError as error:
                st.error(f"Could not read the notice: {error}")
            else:
                try:
                    with st.spinner(
                        f"Generating your notice summary in {response_language}..."
                    ):
                        summary = backend.summarize_notice(
                            notice_text,
                            language=response_language,
                        )
                    notice_id = db.save_notice_with_summary(
                        notice_text,
                        response_language,
                        summary,
                        filename=filename,
                    )
                except ai.AIError as error:
                    st.error(f"BRIDGE could not generate a summary: {error}")
                except (OSError, sqlite3.Error):
                    st.error("The summary is ready, but could not be saved to history.")
                except ValueError:
                    st.error("The summary could not be saved in the required format.")
                else:
                    st.session_state["selected_notice_id"] = notice_id
                    st.success("Summary generated and saved to your history.")
        st.caption(
            "BRIDGE summarizes first, then saves the notice and summary together "
            "so incomplete entries are not added to your history."
        )

        with st.expander("Privacy & important information"):
            st.markdown(
                "Use only public or fictional notices. BRIDGE is educational, "
                "not an official authority; verify dates and amounts using the "
                "original notice. Only upload notices you are authorized to use."
            )
            st.caption(
                "Notice text and chats are stored locally. Relevant text is "
                "sent to Gemini only after you submit an AI request. Uploaded "
                "PDF and image files are not stored."
            )

selected_notice_id: int | None = None
history: list[db.NoticeRecord] = []
if database_ready:
    with st.sidebar:
        st.header("Saved notices")
        st.caption("Your local notice and chat history")
        try:
            history = db.list_notices()
        except (OSError, sqlite3.Error):
            database_ready = False
            st.error("Saved notice history could not be loaded.")

        if database_ready and history:
            st.caption(f"{len(history)} saved notice(s)")
            with st.form("saved_notice_search_form", clear_on_submit=False):
                st.text_input(
                    "Search saved notices",
                    placeholder="For example: maintenance or December",
                    key="saved_notice_search",
                )
                st.form_submit_button("Search", use_container_width=True)
            history_search = st.session_state.get(
                "saved_notice_search",
                "",
            ).strip()
            matching_history = [
                notice
                for notice in history
                if _notice_matches_search(notice, history_search)
            ]
            matching_ids = {notice["id"] for notice in matching_history}
            ordered_history = [
                *matching_history,
                *(
                    notice
                    for notice in history
                    if notice["id"] not in matching_ids
                ),
            ]
            if history_search:
                st.caption(
                    f"{len(matching_history)} matching notice(s) "
                    f"out of {len(history)} — matches shown first"
                )

        if database_ready and not history:
            st.info("No notices are saved yet.")

        if database_ready and history:
            if history_search and not matching_history:
                st.info(
                    "No matches; showing all saved notices below."
                )
            notice_ids = [notice["id"] for notice in ordered_history]
            if st.session_state.get("selected_notice_id") not in notice_ids:
                st.session_state["selected_notice_id"] = notice_ids[0]
            st.caption("Select a notice to view its summary and conversation.")
            for notice in ordered_history:
                notice_id = notice["id"]
                if st.button(
                    _notice_title(notice),
                    key=f"open-saved-notice-{notice_id}",
                    type=(
                        "primary"
                        if notice_id == st.session_state["selected_notice_id"]
                        else "secondary"
                    ),
                    use_container_width=True,
                ):
                    st.session_state["selected_notice_id"] = notice_id
                    st.rerun()
                st.caption(notice["created_at"][:16].replace("T", " "))
            selected_notice_id = st.session_state["selected_notice_id"]
            with st.expander("History settings"):
                confirm_clear = st.checkbox(
                    "I understand this deletes all saved notices and chats."
                )
                if st.button(
                    "Clear all local demo data",
                    disabled=not confirm_clear,
                ):
                    try:
                        deleted_count = db.clear_demo_data()
                    except (OSError, sqlite3.Error):
                        st.error("Demo history could not be cleared. Try again.")
                    else:
                        st.session_state.pop("selected_notice_id", None)
                        st.success(
                            f"Cleared {deleted_count} saved notice(s) and their chats."
                        )
                        st.rerun()
elif not database_ready:
    with st.sidebar:
        st.header("Notice history")
        st.error("History is unavailable until the database can be opened.")

if selected_notice_id is not None:
    selected_notice = next(
        notice for notice in history if notice["id"] == selected_notice_id
    )
    notice_text = selected_notice["notice_text"]

    st.header("Selected notice")
    st.caption(_notice_title(selected_notice))
    with st.expander("Review original notice text"):
        st.text_area(
            "Original notice text",
            value=notice_text,
            height=240,
            disabled=True,
            key=f"original-notice-{selected_notice_id}",
        )
    st.download_button(
        "Download original notice",
        data=notice_text,
        file_name=f"bridge-notice-{selected_notice_id}.txt",
        mime="text/plain",
        key=f"download-notice-{selected_notice_id}",
    )
    if st.button("Delete this notice and its chat", type="secondary"):
        try:
            db.delete_notice(selected_notice_id)
        except (OSError, sqlite3.Error):
            st.error("This notice could not be deleted. Please try again.")
        else:
            st.session_state.pop("selected_notice_id", None)
            st.success("Notice and chat deleted.")
            st.rerun()

    st.header("Notice summary")
    if ai_status_message:
        st.warning(ai_status_message)
    try:
        summary_record = db.get_summary(
            selected_notice_id,
            response_language,
        )
    except (OSError, sqlite3.Error, ValueError):
        summary_record = None
        st.error("The saved summary could not be loaded.")

    if summary_record is None and ai_available:
        if st.button("Generate summary", type="primary"):
            try:
                with st.spinner(
                    f"Summarizing this notice in {response_language}..."
                ):
                    summary_result = backend.summarize_notice(
                        notice_text,
                        language=response_language,
                    )
                db.save_summary(
                    selected_notice_id,
                    response_language,
                    summary_result,
                )
            except ai.AIError as error:
                st.error(str(error))
            except (OSError, sqlite3.Error, ValueError):
                st.error("The summary could not be saved with this notice.")
            else:
                summary_record = {
                    "notice_id": selected_notice_id,
                    "language": response_language,
                    "summary": summary_result,
                    "updated_at": "",
                }

    if summary_record is not None:
        summary_result = summary_record["summary"]
        labels = SUMMARY_LABELS[response_language]
        summary_fields = (
            "what_it_is",
            "what_to_do",
            "last_date",
            "fee",
            "warning",
        )
        for field, label in zip(summary_fields, labels):
            with st.container(border=True, key=f"summary_{field}"):
                st.markdown(f"**{label}**")
                st.write(summary_result[field])
        summary_text = "\n\n".join(
            f"{label}\n{summary_result[field]}"
            for field, label in zip(summary_fields, labels)
        )
        st.download_button(
            f"Download {response_language} summary",
            data=summary_text,
            file_name=(
                f"bridge-summary-{selected_notice_id}-"
                f"{response_language.casefold()}.txt"
            ),
            mime="text/plain",
            key=f"download-summary-{selected_notice_id}-{response_language}",
        )
    try:
        messages = db.list_messages(selected_notice_id)
    except (OSError, sqlite3.Error):
        messages = []
        st.error("Conversation history could not be loaded.")
    else:
        if ai_available or messages:
            st.header("Ask BRIDGE")
            if ai_available:
                st.caption(
                    "Ask in English for the best passage matching. Choose "
                    "English, Telugu, or Hindi above for BRIDGE's reply. "
                    "Evidence stays in the notice's language."
                )
            if messages:
                conversation_text = "\n\n".join(
                    f"{message['role'].title()}:\n{message['content']}"
                    + (
                        f"\n\nSupporting quote:\n{message['evidence']}"
                        if message["evidence"] is not None
                        else ""
                    )
                    for message in messages
                )
                st.download_button(
                    "Download conversation",
                    data=conversation_text,
                    file_name=f"bridge-conversation-{selected_notice_id}.txt",
                    mime="text/plain",
                    key=f"download-conversation-{selected_notice_id}",
                )
            for message in messages:
                with st.chat_message(message["role"]):
                    if message["role"] == "assistant":
                        with st.container(
                            border=True,
                            key=f"answer_{message['id']}",
                        ):
                            st.write(message["content"])
                            if message["evidence"] is not None:
                                st.caption("Supporting quote from the notice")
                                st.text(message["evidence"])
                    else:
                        st.write(message["content"])

            new_exchange = st.empty()
            if ai_available:
                question = st.chat_input(
                    "Ask a question about this notice. Press Enter to send.",
                    max_chars=backend.MAX_QUESTION_CHARACTERS,
                    key="notice_question_input",
                )
                if question is not None:
                    try:
                        with st.spinner("Finding the answer in this notice..."):
                            answer = backend.ask_notice(
                                notice_text,
                                question,
                                notice_id=selected_notice_id,
                                language=response_language,
                            )
                    except backend.NoticeInputError as error:
                        st.error(str(error))
                    except ai.AIError as error:
                        st.error(str(error))
                    else:
                        try:
                            db.save_exchange(
                                selected_notice_id,
                                question,
                                answer["answer"],
                                evidence=answer["evidence"],
                            )
                        except (OSError, sqlite3.Error):
                            st.error(
                                "BRIDGE answered, but could not save this "
                                "exchange to local history. Please check "
                                "database access."
                            )
                        else:
                            st.rerun()
                        with new_exchange.container():
                            with st.chat_message("user"):
                                st.write(question)
                            with st.chat_message("assistant"):
                                with st.container(
                                    border=True,
                                    key=f"answer_live_{selected_notice_id}",
                                ):
                                    st.write(answer["answer"])
                                    if answer["evidence"] is not None:
                                        st.caption(
                                            "Supporting quote from the notice"
                                        )
                                        st.text(answer["evidence"])
else:
    if ai_status_message:
        st.warning(ai_status_message)
