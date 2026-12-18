"""
app.py
------
FieldEcho: AI-assisted survey consistency auditor.

Run with:
    streamlit run app.py

Pages: Audit (setup and run), Findings (review), Execution (DNotifier details).
Visual system lives in styles.css and .streamlit/config.toml. The audit pipeline
(DNotifier calls, extraction, verification, comparison) is unchanged.
"""

from __future__ import annotations

import asyncio
import html
import uuid
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent

# ---------------------------------------------------------------------------
# Page config (must be the first Streamlit call)
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="FieldEcho",
    page_icon=str(BASE_DIR / "static" / "favicon.svg"),
    layout="wide",
    initial_sidebar_state="auto",  # open on laptops, collapsed on phones
)

from comparison_engine import ComparisonResult, ComparisonStatus, compare_all
from echo_extractor import ExtractionStatus, SurveyField, run_echo_extractor
from evidence_verifier import VerificationStatus, VerifiedItem, run_evidence_verifier
from dnotifier_client import ClientInfo, get_client

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
AUDIO_TYPES = ["mp3", "wav", "m4a", "ogg", "flac", "webm"]

DEMO_FIELDS = [
    {"field_id": "age", "question": "How old are you?", "answer_type": "integer", "submitted": "53"},
    {"field_id": "household_size", "question": "How many people live in your household?", "answer_type": "integer", "submitted": "6"},
    {"field_id": "district", "question": "Which district do you live in?", "answer_type": "text", "submitted": "Sector 4"},
]

# Display order is also review priority: what needs attention first.
STATUS_ORDER = [
    ComparisonStatus.POTENTIAL_MISMATCH,
    ComparisonStatus.NEEDS_REVIEW,
    ComparisonStatus.MATCH,
]
STATUS_META = {
    ComparisonStatus.POTENTIAL_MISMATCH: {"label": "Potential mismatch", "cls": "mismatch", "op": "≠", "op_label": "does not match"},
    ComparisonStatus.NEEDS_REVIEW: {"label": "Needs review", "cls": "review", "op": "?", "op_label": "cannot be compared yet"},
    ComparisonStatus.MATCH: {"label": "Match", "cls": "match", "op": "=", "op_label": "matches"},
}
EXTRACTION_LABEL = {
    ExtractionStatus.EXTRACTED: "Extracted",
    ExtractionStatus.MISSING: "Missing",
    ExtractionStatus.AMBIGUOUS: "Ambiguous",
    ExtractionStatus.UNCERTAIN: "Uncertain",
}
VERIFICATION_LABEL = {
    VerificationStatus.SUPPORTED: "Supported",
    VerificationStatus.UNSUPPORTED: "Unsupported",
    VerificationStatus.UNCERTAIN: "Uncertain",
}
DECISION_LABEL = {"accept": "Accepted", "reject": "Rejected", "flag": "Flagged"}

FINDING_COLS = [2.0, 1.4, 0.4, 1.4, 1.25]

LOGO_SVG = (
    '<svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">'
    '<rect x="3" y="11" width="3" height="6" rx="1.5" fill="#FFFFFF"/>'
    '<rect x="8" y="7" width="3" height="14" rx="1.5" fill="#FFFFFF"/>'
    '<rect x="13" y="3" width="3" height="22" rx="1.5" fill="#F0A04B"/>'
    '<rect x="18" y="8" width="3" height="12" rx="1.5" fill="#FFFFFF"/>'
    '<rect x="23" y="12" width="3" height="4" rx="1.5" fill="#FFFFFF"/>'
    "</svg>"
)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def esc(value: object) -> str:
    """HTML-escape a value for markdown HTML blocks. '$' is escaped so it is never read as math."""
    text = "" if value is None else str(value)
    return html.escape(text).replace("$", "&#36;")


def md(markup: str) -> None:
    """Render a single-line HTML string (no blank lines, so markdown leaves it alone)."""
    st.markdown(markup, unsafe_allow_html=True)


def fmt_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.0f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def mask_id(value: str) -> str:
    """Show enough of an identifier to recognise it, never the whole value."""
    if not value:
        return "(not set)"
    if len(value) <= 6:
        return "••••"
    return f"{value[:4]}…{value[-2:]}"


def tag(status: ComparisonStatus) -> str:
    meta = STATUS_META[status]
    return f'<span class="fe-tag fe-tag--{meta["cls"]}">{meta["label"]}</span>'


def plain_tag(text: str) -> str:
    return f'<span class="fe-tag fe-tag--plain">{esc(text)}</span>'


def inject_css() -> None:
    css = (BASE_DIR / "styles.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def page_header(title: str, lede: str) -> None:
    md(f'<h1 class="fe-h1">{esc(title)}</h1><p class="fe-lede">{esc(lede)}</p>')


def _run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
def _init_state() -> None:
    defaults = {
        "audit_results": None,        # list[ComparisonResult] | None
        "extractor_meta": None,
        "verifier_meta": None,
        "client_info": None,          # ClientInfo | None
        "connection_error": None,     # str | None
        "run_error": None,
        "reviewer_decisions": {},     # {field_id: "accept" | "reject" | "flag"}
        "demo_mode": False,
        "audit_session_id": None,
        "staged_audio": None,         # {"name", "bytes", "type"} | None
        "custom_fields": [{"field_id": "", "question": "", "answer_type": "", "submitted": ""} for _ in range(3)],
        "audit_questions": {},        # {field_id: question}, display only
        "selected_field": None,
        "notice": None,
        "use_demo": True,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val
    # Keep widget-backed values alive while their widget is on another page.
    st.session_state["use_demo"] = st.session_state["use_demo"]


# ---------------------------------------------------------------------------
# Demo data (synthetic, clearly labelled in the UI)
# ---------------------------------------------------------------------------
def _load_demo_results() -> list[ComparisonResult]:
    verified = [
        VerifiedItem(
            field_id="age",
            extraction_status=ExtractionStatus.EXTRACTED,
            candidate_answer="35",
            evidence_quote="I am thirty-five years old.",
            verification_status=VerificationStatus.SUPPORTED,
            verification_note="Quote confirmed in audio; respondent is the speaker.",
            extraction_explanation="Respondent explicitly stated their age.",
        ),
        VerifiedItem(
            field_id="household_size",
            extraction_status=ExtractionStatus.EXTRACTED,
            candidate_answer="6",
            evidence_quote="There are six of us living here.",
            verification_status=VerificationStatus.SUPPORTED,
            verification_note="Quote confirmed; count matches candidate answer.",
            extraction_explanation="Respondent gave an explicit household count.",
        ),
        VerifiedItem(
            field_id="district",
            extraction_status=ExtractionStatus.UNCERTAIN,
            candidate_answer=None,
            evidence_quote=None,
            verification_status=VerificationStatus.UNCERTAIN,
            verification_note="Respondent was vague and did not name a district.",
            extraction_explanation="No clear district mentioned.",
        ),
    ]
    submitted = {d["field_id"]: d["submitted"] for d in DEMO_FIELDS}
    return compare_all(verified, submitted)


# ---------------------------------------------------------------------------
# Sidebar: brand, navigation, connection
# ---------------------------------------------------------------------------
def _render_connection() -> None:
    info: Optional[ClientInfo] = st.session_state.client_info
    err: Optional[str] = st.session_state.connection_error

    md('<div class="fe-side-label">DNotifier</div>')

    if info is not None:
        md(
            '<div class="fe-conn">'
            '<div class="fe-conn-head">Connected</div>'
            f'<div class="fe-conn-row"><span>Model</span><span>{esc(info.current_model or "unknown")}</span></div>'
            f'<div class="fe-conn-row"><span>AI</span><span>{"Enabled" if info.ai_enabled else "Disabled"}</span></div>'
            f'<div class="fe-conn-row"><span>Quota</span><span>{info.max_ai_requests_per_month:,} requests a month</span></div>'
            "</div>"
        )
        if st.button("Reconnect", key="reconnect"):
            st.session_state.client_info = None
            st.session_state.connection_error = None
            st.rerun()
        return

    if err:
        md(
            '<div class="fe-conn"><div class="fe-conn-head is-off">Not connected</div>'
            f'<div class="fe-conn-err">{esc(err)}</div></div>'
        )
    else:
        md(
            '<div class="fe-conn"><div class="fe-conn-head is-off">Not connected</div>'
            '<div class="fe-conn-note">Credentials are read from your .env file.</div></div>'
        )

    if st.button("Connect to DNotifier", key="connect"):
        with st.spinner("Authenticating…"):
            try:
                client, info = _run(get_client())
                st.session_state.client_info = info
                st.session_state.connection_error = None
                st.session_state._notifier = client
                st.rerun()
            except EnvironmentError as exc:
                st.session_state.connection_error = f"Configuration error: {exc}"
                st.rerun()
            except Exception as exc:
                st.session_state.connection_error = f"Connection failed: {exc}"
                st.rerun()


def render_sidebar() -> None:
    results = st.session_state.audit_results
    findings_label = f"Findings ({len(results)})" if results else "Findings"
    with st.sidebar:
        md(f'<div class="fe-brand">{LOGO_SVG}<span class="fe-word"><b>Field</b><span>Echo</span></span></div>')
        st.page_link(PAGE_AUDIT, label="Audit")
        st.page_link(PAGE_FINDINGS, label=findings_label)
        st.page_link(PAGE_EXECUTION, label="Execution")
        _render_connection()


# ---------------------------------------------------------------------------
# Audit page
# ---------------------------------------------------------------------------
def _collect_fields() -> tuple[list[SurveyField], dict[str, str], dict[str, str]]:
    """
    Returns (fields_for_ai, submitted_answers, questions).

    Fields for the AI hold only field_id, question and answer_type.
    Submitted answers are kept separate and only passed to compare_all().
    """
    md('<h2 class="fe-h2">Survey fields</h2>')

    use_demo = st.checkbox("Use the three demo fields", key="use_demo")

    if use_demo:
        rows = "".join(
            "<tr>"
            f'<td class="fe-mono">{esc(f["field_id"])}</td>'
            f'<td>{esc(f["question"])}</td>'
            f'<td class="fe-mono">{esc(f["answer_type"])}</td>'
            f'<td class="fe-mono">{esc(f["submitted"])}</td>'
            "</tr>"
            for f in DEMO_FIELDS
        )
        md(
            '<table class="fe-table fe-table--fields"><thead><tr><th>Field ID</th><th>Question</th><th>Answer type</th><th>Submitted answer</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>"
        )
        raw_fields = DEMO_FIELDS
    else:
        frame = pd.DataFrame(st.session_state.custom_fields)
        edited = st.data_editor(
            frame,
            num_rows="dynamic",
            hide_index=True,
            use_container_width=True,
            key="fields_editor",
            column_config={
                "field_id": st.column_config.TextColumn("Field ID", help="Stable identifier, for example age"),
                "question": st.column_config.TextColumn("Question", width="large"),
                "answer_type": st.column_config.TextColumn("Answer type", help="For example integer, text, yes_no"),
                "submitted": st.column_config.TextColumn("Submitted answer"),
            },
        )
        raw_fields = [
            {k: ("" if (v is None or v != v) else str(v)) for k, v in row.items()}
            for row in edited.to_dict("records")
        ]
        st.session_state.custom_fields = raw_fields

    md(
        '<p class="fe-muted">Submitted answers stay in this app. '
        "Only field IDs, questions and answer types are sent to the AI.</p>"
    )

    fields: list[SurveyField] = []
    submitted: dict[str, str] = {}
    questions: dict[str, str] = {}
    for f in raw_fields:
        fid = (f.get("field_id") or "").strip()
        if not fid:
            continue
        fields.append(
            SurveyField(
                field_id=fid,
                question=(f.get("question") or "").strip(),
                answer_type=(f.get("answer_type") or "text").strip(),
            )
        )
        submitted[fid] = (f.get("submitted") or "").strip()
        questions[fid] = (f.get("question") or "").strip()
    return fields, submitted, questions


def _render_recording() -> None:
    md('<h2 class="fe-h2">Interview recording</h2>')
    staged = st.session_state.staged_audio

    if staged is None:
        uploaded = st.file_uploader(
            "Interview recording",
            type=AUDIO_TYPES,
            label_visibility="collapsed",
            key="audio_uploader",
            help="The audio is sent to DNotifier for independent answer extraction.",
        )
        if uploaded is not None:
            st.session_state.staged_audio = {
                "name": uploaded.name,
                "bytes": uploaded.getvalue(),
                "type": uploaded.type,
            }
            st.rerun()
        return

    ext = Path(staged["name"]).suffix.lstrip(".").upper() or "AUDIO"
    md(
        '<div class="fe-file">'
        f'<div class="fe-file-name">{esc(staged["name"])}</div>'
        f'<div class="fe-file-meta">{esc(ext)}, {fmt_size(len(staged["bytes"]))}</div>'
        "</div>"
    )
    st.audio(staged["bytes"], format=staged["type"] or "audio/mpeg")
    if st.button("Replace recording", key="replace_audio"):
        st.session_state.staged_audio = None
        st.rerun()


def _ready_row(label: str, value: str, ok: bool) -> str:
    cls = "" if ok else "is-missing"
    return f'<div class="fe-ready-row"><span>{label}</span><span class="{cls}">{esc(value)}</span></div>'


def audit_page() -> None:
    page_header(
        "Check submitted answers against the interview",
        "FieldEcho extracts what the respondent said, verifies the evidence in the audio, "
        "then compares it with the survey entry in Python. The AI never sees the submitted answers.",
    )

    client_info: Optional[ClientInfo] = st.session_state.client_info

    with st.container(key="split_audit"):
        left, right = st.columns([5, 3], gap="large")

        with left:
            with st.container(key="panel_recording"):
                _render_recording()
            with st.container(key="panel_fields"):
                fields, submitted_answers, questions = _collect_fields()

        with right:
            with st.container(key="runpanel"):
                md('<h2 class="fe-h2">Run</h2>')
                staged = st.session_state.staged_audio
                md(
                    '<div class="fe-ready">'
                    + _ready_row("Recording", staged["name"] if staged else "Not added", bool(staged))
                    + _ready_row("DNotifier", "Connected" if client_info else "Not connected", bool(client_info))
                    + _ready_row("Fields", f"{len(fields)} to audit" if fields else "None", bool(fields))
                    + "</div>"
                )
                run_clicked = st.button(
                    "Run audit", type="primary", disabled=(not fields), use_container_width=True, key="run"
                )
                demo_clicked = st.button(
                    "Load demo results",
                    help="Open synthetic sample findings without calling the AI.",
                    use_container_width=True,
                    key="demo",
                )

    if st.session_state.run_error:
        st.error(st.session_state.run_error)

    if demo_clicked:
        st.session_state.audit_results = _load_demo_results()
        st.session_state.demo_mode = True
        st.session_state.extractor_meta = None
        st.session_state.verifier_meta = None
        st.session_state.reviewer_decisions = {}
        st.session_state.audit_session_id = None
        st.session_state.audit_questions = {d["field_id"]: d["question"] for d in DEMO_FIELDS}
        st.session_state.selected_field = None
        st.session_state.run_error = None
        st.session_state.notice = "Loaded 3 synthetic sample findings."
        st.switch_page(PAGE_FINDINGS)

    if run_clicked:
        staged = st.session_state.staged_audio
        if not staged:
            st.error("Add an interview recording before running the audit.")
        elif not client_info:
            st.error("Connect to DNotifier from the sidebar before running the audit.")
        elif not client_info.ai_enabled:
            st.error(
                "AI is not enabled for this DNotifier project. "
                "Check your plan in the DNotifier dashboard."
            )
        else:
            session_id = str(uuid.uuid4())
            st.session_state.audit_session_id = session_id
            st.session_state.reviewer_decisions = {}
            st.session_state.demo_mode = False
            st.session_state.run_error = None

            audio_bytes = staged["bytes"]
            audio_filename = staged["name"]

            notifier = st.session_state.get("_notifier")
            if notifier is None:
                st.error("DNotifier client not found in this session. Reconnect from the sidebar.")
                st.stop()

            # Stage 1: EchoExtractor (receives audio and questions only)
            with st.status("EchoExtractor: extracting answers from the audio", expanded=True) as s1:
                try:
                    extracted_items, extractor_meta = _run(
                        run_echo_extractor(
                            notifier=notifier,
                            user_id=client_info.user_id,
                            audio_bytes=audio_bytes,
                            audio_filename=audio_filename,
                            fields=fields,
                            session_id=session_id + "-extract",
                        )
                    )
                    st.session_state.extractor_meta = extractor_meta
                    s1.update(label="EchoExtractor complete", state="complete")
                except Exception as exc:
                    s1.update(label="EchoExtractor failed", state="error")
                    st.session_state.run_error = f"EchoExtractor error: {exc}"
                    st.error(st.session_state.run_error)
                    st.stop()

            # Stage 2: EvidenceVerifier (receives audio and extracted quotes only)
            with st.status("EvidenceVerifier: checking the evidence", expanded=True) as s2:
                try:
                    verified_items, verifier_meta = _run(
                        run_evidence_verifier(
                            notifier=notifier,
                            user_id=client_info.user_id,
                            audio_bytes=audio_bytes,
                            audio_filename=audio_filename,
                            extracted_items=extracted_items,
                            session_id=session_id + "-verify",
                        )
                    )
                    st.session_state.verifier_meta = verifier_meta
                    s2.update(label="EvidenceVerifier complete", state="complete")
                except Exception as exc:
                    s2.update(label="EvidenceVerifier failed", state="error")
                    st.session_state.run_error = f"EvidenceVerifier error: {exc}"
                    st.error(st.session_state.run_error)
                    st.stop()

            # Stage 3: comparison (pure Python). Submitted answers enter the pipeline here only.
            results = compare_all(verified_items, submitted_answers)
            st.session_state.audit_results = results
            st.session_state.audit_questions = questions
            st.session_state.selected_field = None
            st.session_state.notice = f"Audit complete: {len(results)} fields compared."
            st.switch_page(PAGE_FINDINGS)


# ---------------------------------------------------------------------------
# Findings page
# ---------------------------------------------------------------------------
def _empty_findings() -> None:
    with st.container(key="panel_empty"):
        md(
            '<p class="fe-empty-title">No findings yet</p>'
            '<p class="fe-muted">Run an audit on the Audit page, or open the synthetic demo to see how findings are reviewed.</p>'
        )
        ghost = (
            '<div class="fe-ghost-row"><div class="fe-ghost"></div><div class="fe-ghost"></div>'
            '<div class="fe-ghost"></div><div class="fe-ghost"></div><div class="fe-ghost"></div></div>'
        )
        md('<div style="margin-top:24px;border-top:1px solid var(--line)">' + ghost * 4 + "</div>")
        c1, c2, _ = st.columns([1, 1, 3])
        if c1.button("Go to Audit", type="primary", key="empty_go"):
            st.switch_page(PAGE_AUDIT)
        if c2.button("Load demo results", key="empty_demo"):
            st.session_state.audit_results = _load_demo_results()
            st.session_state.demo_mode = True
            st.session_state.extractor_meta = None
            st.session_state.verifier_meta = None
            st.session_state.reviewer_decisions = {}
            st.session_state.audit_questions = {d["field_id"]: d["question"] for d in DEMO_FIELDS}
            st.session_state.selected_field = None
            st.session_state.notice = "Loaded 3 synthetic sample findings."
            st.rerun()


def _render_overview(results: list[ComparisonResult]) -> None:
    counts = {s: sum(1 for r in results if r.comparison_status == s) for s in STATUS_ORDER}
    total = len(results)
    decisions = st.session_state.reviewer_decisions
    ids = {r.field_id for r in results}
    mine = {k: v for k, v in decisions.items() if k in ids}
    n_acc = sum(1 for v in mine.values() if v == "accept")
    n_rej = sum(1 for v in mine.values() if v == "reject")
    n_flag = sum(1 for v in mine.values() if v == "flag")

    n_mis = counts[ComparisonStatus.POTENTIAL_MISMATCH]
    n_rev = counts[ComparisonStatus.NEEDS_REVIEW]
    n_match = counts[ComparisonStatus.MATCH]

    segments = "".join(
        f'<span class="b-{STATUS_META[s]["cls"]}" style="flex:{counts[s]}"></span>'
        for s in STATUS_ORDER
        if counts[s]
    )
    summary = f"{n_mis} potential mismatch, {n_rev} needs review, {n_match} match"

    with st.container(key="overview"):
        md(
            '<div class="fe-ov"><div class="fe-ov-main">'
            f'<div><span class="fe-ov-num is-mismatch">{n_mis}</span><span class="fe-ov-cap">Potential mismatch</span></div>'
            '<div class="fe-ov-pair">'
            f'<div><span class="fe-ov-n is-review">{n_rev}</span><span class="fe-ov-cap">Needs review</span></div>'
            f'<div><span class="fe-ov-n is-match">{n_match}</span><span class="fe-ov-cap">Match</span></div>'
            "</div></div>"
            '<div class="fe-ov-prog">'
            f'<span class="fe-ov-n">{len(mine)} of {total}</span>'
            '<span class="fe-ov-cap">reviewed</span>'
            f'<span class="fe-ov-cap">{n_acc} accepted, {n_rej} rejected, {n_flag} flagged</span>'
            "</div></div>"
            f'<div class="fe-bar" role="img" aria-label="{esc(summary)}">{segments}</div>'
        )


def _render_findings_table(results: list[ComparisonResult], selected: str) -> None:
    decisions = st.session_state.reviewer_decisions
    questions = st.session_state.audit_questions

    counts = {s: sum(1 for r in results if r.comparison_status == s) for s in STATUS_ORDER}
    options = {f"All ({len(results)})": None}
    for s in STATUS_ORDER:
        options[f'{STATUS_META[s]["label"]} ({counts[s]})'] = s
    choice = st.pills(
        "Filter findings",
        list(options.keys()),
        default=list(options.keys())[0],
        key="finding_filter",
        label_visibility="collapsed",
    )
    wanted = options.get(choice)

    with st.container(key="table"):
        with st.container(key="thead"):
            head = st.columns(FINDING_COLS, vertical_alignment="center")
            for col, label in zip(head, ["Field", "Submitted", "", "Extracted", ""]):
                col.markdown(f'<span class="fe-thead">{label}</span>', unsafe_allow_html=True)

        index = 0
        for status in STATUS_ORDER:
            if wanted is not None and status != wanted:
                continue
            group = [r for r in results if r.comparison_status == status]
            if not group:
                continue
            md(f'<div class="fe-group">{tag(status)}<span class="fe-group-count">{len(group)}</span></div>')
            meta = STATUS_META[status]
            for r in group:
                is_sel = r.field_id == selected
                with st.container(key=f"frow_{'sel_' if is_sel else ''}{index}"):
                    cols = st.columns(FINDING_COLS, vertical_alignment="center")
                    decision = decisions.get(r.field_id)
                    question = questions.get(r.field_id, "")
                    cols[0].markdown(
                        f'<div class="fe-fid">{esc(r.field_id)}</div>'
                        + (f'<div class="fe-fq">{esc(question)}</div>' if question else "")
                        + (f'<div class="fe-fdec">{DECISION_LABEL[decision]}</div>' if decision else ""),
                        unsafe_allow_html=True,
                    )
                    sub = r.submitted_answer
                    cols[1].markdown(
                        f'<div class="fe-val" title="{esc(sub)}">{esc(sub)}</div>' if sub else '<div class="fe-val is-none">Empty</div>',
                        unsafe_allow_html=True,
                    )
                    cols[2].markdown(
                        f'<div class="fe-op is-{meta["cls"]}" role="img" aria-label="{meta["op_label"]}">{meta["op"]}</div>',
                        unsafe_allow_html=True,
                    )
                    ext = r.candidate_answer
                    cols[3].markdown(
                        f'<div class="fe-val" title="{esc(ext)}">{esc(ext)}</div>'
                        if ext
                        else f'<div class="fe-val is-none">{EXTRACTION_LABEL[r.extraction_status]}</div>',
                        unsafe_allow_html=True,
                    )
                    if cols[4].button(
                        "Viewing" if is_sel else "Open",
                        key=f"open_{index}",
                        use_container_width=True,
                    ):
                        st.session_state.selected_field = r.field_id
                        st.rerun()
                index += 1

        if index == 0:
            md('<div class="fe-empty-row">No findings with this status.</div>')


def _render_detail(result: ComparisonResult, is_demo: bool) -> None:
    meta = STATUS_META[result.comparison_status]
    decisions = st.session_state.reviewer_decisions
    question = st.session_state.audit_questions.get(result.field_id, "")

    with st.container(key="detail"):
        head_html = (
            '<div class="fe-dhead"><div>'
            f'<h2 class="fe-dtitle">{esc(result.field_id)}</h2>'
            + (f'<div class="fe-muted">{esc(question)}</div>' if question else "")
            + f"</div>{tag(result.comparison_status)}</div>"
        )

        def _long(text: Optional[str]) -> str:
            return " is-long" if text and len(text) > 24 else ""

        submitted = (
            f'<div class="fe-ledger-val{_long(result.submitted_answer)}">{esc(result.submitted_answer)}</div>'
            if result.submitted_answer
            else '<div class="fe-ledger-val is-none">Empty</div>'
        )
        extracted = (
            f'<div class="fe-ledger-val{_long(result.candidate_answer)}">{esc(result.candidate_answer)}</div>'
            if result.candidate_answer
            else f'<div class="fe-ledger-val is-none">No answer ({EXTRACTION_LABEL[result.extraction_status].lower()})</div>'
        )
        # Each section is one HTML block so its heading stays attached to its content.
        md(
            head_html
            + '<div class="fe-ledger">'
            f'<div><div class="fe-label">Submitted answer</div>{submitted}</div>'
            f'<div class="fe-op-lg is-{meta["cls"]}" role="img" aria-label="{meta["op_label"]}">{meta["op"]}</div>'
            f'<div><div class="fe-label">Extracted from audio</div>{extracted}</div>'
            "</div>"
            f'<p class="fe-reason">{esc(result.reason)}</p>'
        )

        if result.evidence_quote:
            quote_html = f'<p class="fe-quote">“{esc(result.evidence_quote)}”</p>'
        else:
            quote_html = (
                '<p class="fe-muted">No quote. The extractor did not find a clear answer '
                f"({EXTRACTION_LABEL[result.extraction_status].lower()}).</p>"
            )
        md(f'<div><h3 class="fe-h3">Supporting quote</h3>{quote_html}</div>')

        md(
            '<div><h3 class="fe-h3">How it was checked</h3><dl class="fe-kv fe-kv--3">'
            f'<dt>Extraction</dt><dd>{plain_tag(EXTRACTION_LABEL[result.extraction_status])}</dd><dd>{esc(result.extraction_explanation)}</dd>'
            f'<dt>Verification</dt><dd>{plain_tag(VERIFICATION_LABEL[result.verification_status])}</dd><dd>{esc(result.verification_note)}</dd>'
            "</dl></div>"
        )

        staged = st.session_state.staged_audio
        if staged and not is_demo:
            with st.container(key="sec_recording"):
                md('<h3 class="fe-h3">Recording</h3>')
                st.audio(staged["bytes"], format=staged["type"] or "audio/mpeg")

        with st.container(key="sec_decision"):
            hint = "Reviewer actions are off for sample data." if is_demo else "Decisions are kept for this session only."
            md(f'<div><h3 class="fe-h3">Your decision</h3><p class="fe-muted">{hint}</p></div>')
            current = decisions.get(result.field_id)
            a, b, c = st.columns(3)
            for col, key, label in ((a, "accept", "Accept"), (b, "reject", "Reject"), (c, "flag", "Flag")):
                if col.button(
                    label,
                    key=f"{key}_{result.field_id}",
                    type="primary" if current == key else "secondary",
                    use_container_width=True,
                    disabled=is_demo,
                ):
                    decisions[result.field_id] = key
                    st.rerun()


def findings_page() -> None:
    results: Optional[list[ComparisonResult]] = st.session_state.audit_results
    is_demo = st.session_state.demo_mode

    if st.session_state.notice:
        st.toast(st.session_state.notice)
        st.session_state.notice = None

    if not results:
        page_header("Findings", "Each finding compares a submitted answer with what the respondent said.")
        _empty_findings()
        return

    page_header("Findings", f"{len(results)} fields compared. Open a row to see the evidence and record a decision.")

    if is_demo:
        md(
            '<div class="fe-banner">' + plain_tag("Sample data")
            + "<span>These findings are synthetic examples. They are not real AI output.</span></div>"
        )

    _render_overview(results)
    md('<div style="height:16px"></div>')

    ordered = [r for s in STATUS_ORDER for r in results if r.comparison_status == s]
    selected = st.session_state.selected_field
    if selected not in {r.field_id for r in ordered}:
        selected = ordered[0].field_id
        st.session_state.selected_field = selected
    selected_result = next(r for r in ordered if r.field_id == selected)

    with st.container(key="split"):
        left, right = st.columns([11, 9], gap="large")
        with left:
            _render_findings_table(results, selected)
        with right:
            _render_detail(selected_result, is_demo)


# ---------------------------------------------------------------------------
# Execution page
# ---------------------------------------------------------------------------
def _stage_state(meta: Optional[dict]) -> tuple[str, str]:
    if not meta:
        return "Not run", "is-idle"
    if meta.get("parse_error"):
        return "Parse error", "is-error"
    return "Complete", ""


def execution_page() -> None:
    page_header(
        "Execution",
        "What ran for the current findings, and how DNotifier is configured for this session.",
    )

    info: Optional[ClientInfo] = st.session_state.client_info
    ext_meta = st.session_state.extractor_meta
    ver_meta = st.session_state.verifier_meta
    results = st.session_state.audit_results
    staged = st.session_state.staged_audio
    session_id = st.session_state.audit_session_id

    if st.session_state.demo_mode:
        md(
            '<div class="fe-banner">' + plain_tag("Sample data")
            + "<span>The demo findings were generated locally. No DNotifier calls were made.</span></div>"
        )

    def stage_row(name: str, state: tuple[str, str], model: str, detail: str) -> str:
        return (
            f"<tr><td><b>{esc(name)}</b></td>"
            f'<td><span class="fe-state {state[1]}">{state[0]}</span></td>'
            f'<td class="fe-mono">{esc(model)}</td><td>{detail}</td></tr>'
        )

    rows = []
    rows.append(
        stage_row(
            "Audio",
            ("Staged", "") if staged else ("Not added", "is-idle"),
            "",
            esc(f'{staged["name"]}, {fmt_size(len(staged["bytes"]))}') if staged else "No recording in this session.",
        )
    )
    for name, meta, count_key, noun in (
        ("EchoExtractor", ext_meta, "field_count", "fields"),
        ("EvidenceVerifier", ver_meta, "item_count", "items"),
    ):
        if meta:
            detail = f'{meta.get(count_key, 0)} {noun}. Session <span class="fe-mono">{esc(meta.get("session_id") or "none")}</span>'
            if meta.get("parse_error"):
                detail += f'<br>{esc(meta["parse_error"])}'
            rows.append(stage_row(name, _stage_state(meta), meta.get("model") or "unknown", detail))
        else:
            rows.append(stage_row(name, _stage_state(None), "", "Waiting for an audit run."))
    rows.append(
        stage_row(
            "Comparison",
            ("Complete", "") if results else ("Not run", "is-idle"),
            "Python",
            f"{len(results)} fields compared locally. Submitted answers enter the pipeline here." if results else "Waiting for verified items.",
        )
    )

    with st.container(key="panel_stages"):
        md('<h2 class="fe-h2">Pipeline</h2>')
        md(
            '<table class="fe-table"><thead><tr><th>Stage</th><th>State</th><th>Model</th><th>Detail</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
        )

    md('<div style="height:16px"></div>')

    with st.container(key="panel_conn"):
        md('<h2 class="fe-h2">Connection</h2>')
        if info:
            # (label, value, is_identifier): identifiers are set in mono, status words are not.
            kv = [
                ("Status", "Connected", False),
                ("Model", info.current_model or "unknown", True),
                ("AI", "Enabled" if info.ai_enabled else "Disabled", False),
                ("Quota", f"{info.max_ai_requests_per_month:,} requests and {info.max_ai_words_per_month:,} words a month", False),
                ("App ID", mask_id(info.app_id), True),
                ("User ID", info.user_id, True),
                ("Logging", "Enabled", False),
                ("Audit session", session_id or "No audit run yet", bool(session_id)),
            ]
            md(
                '<div class="fe-kv">'
                + "".join(
                    f'<div class="k">{esc(k)}</div><div class="{"fe-mono" if mono else ""}">{esc(v)}</div>'
                    for k, v, mono in kv
                )
                + "</div>"
            )
        else:
            md('<p class="fe-muted">Not connected. Use Connect to DNotifier in the sidebar.</p>')

    metas = [(n, m) for n, m in (("EchoExtractor", ext_meta), ("EvidenceVerifier", ver_meta)) if m]
    if metas:
        md('<div style="height:16px"></div>')
        with st.expander(f"Raw metadata for {len(metas)} stage{'s' if len(metas) != 1 else ''}"):
            for name, meta in metas:
                md(f'<h3 class="fe-h3">{esc(name)}</h3>')
                st.json(meta)


# ---------------------------------------------------------------------------
# App shell
# ---------------------------------------------------------------------------
_init_state()
inject_css()

PAGE_AUDIT = st.Page(audit_page, title="Audit", default=True)
PAGE_FINDINGS = st.Page(findings_page, title="Findings", url_path="findings")
PAGE_EXECUTION = st.Page(execution_page, title="Execution", url_path="execution")

_page = st.navigation([PAGE_AUDIT, PAGE_FINDINGS, PAGE_EXECUTION], position="hidden")
render_sidebar()
_page.run()
