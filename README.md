# FieldEcho

**An AI-assisted survey consistency auditor.** A reviewer uploads an interview recording and enters the answers that were submitted for it. FieldEcho independently works out what the respondent said, checks the evidence, and compares the result with the submitted answers so a human can review the differences.

> **Status: hackathon prototype.** The comparison engine, the review interface and the failure handling are tested. The live audio path to DNotifier has **not** produced a successful extraction yet. See [Current limitations](#current-limitations) before you rely on it.

---

## The problem

Field surveys are often recorded, but nobody has time to listen to every interview. Submitted answers can differ from what the respondent said because of typing mistakes, misheard answers or careless entries. Reviewers need a way to find the interviews and fields that deserve a human look first.

## How FieldEcho works

1. **Add the inputs.** Upload an interview recording and enter each survey field: field ID, question, answer type and the submitted answer.
2. **EchoExtractor** (AI call 1). It receives the audio and the field IDs, questions and answer types, and returns a candidate answer for each field with a short supporting quote.
3. **EvidenceVerifier** (AI call 2). It receives the audio and the candidate answers with their quotes. It judges whether each quote is in the audio, was said by the respondent and supports the answer: `SUPPORTED`, `UNSUPPORTED` or `UNCERTAIN`.
4. **Comparison engine** (plain Python, no AI). It compares each verified answer with the submitted answer using fixed rules.
5. **Human review.** The reviewer opens each finding, reads the quote and the verification result, and records **Accept**, **Reject** or **Flag**.

### Comparison rules

| Verified answer vs submitted answer | Result |
|---|---|
| Supported and equivalent after normalization | `MATCH` |
| Supported and different | `POTENTIAL_MISMATCH` |
| Unsupported, missing, ambiguous or uncertain | `NEEDS_REVIEW` |

Normalization is deliberately conservative: whitespace, capitalization, trailing punctuation and number words (`thirty-five` becomes `35`). There is no fuzzy or semantic matching. When in doubt, a finding goes to `NEEDS_REVIEW`.

## Privacy and data integrity

**Submitted survey answers are never sent to EchoExtractor or EvidenceVerifier.** Those two components receive only the audio, field IDs, questions and answer types. The submitted answers enter the pipeline in the Python comparison step, after both AI calls have finished.

This is enforced by the code structure and was checked by test: the field type passed to the AI has no place for a submitted answer, neither AI function accepts one, and the comparison is called after both. The AI never modifies a submitted answer.

What *is* sent to DNotifier: the audio file (base64) and the field questions. The app creates its DNotifier client with `logs=True`, and the SDK's logging records prompts. Do not use real respondent recordings unless you are authorized to share them with DNotifier and your chosen model provider.

## Features

- Three pages: **Audit** (setup and run), **Findings** (review) and **Execution** (what ran and with which model).
- Findings grouped by status, with the submitted and extracted answers side by side, the supporting quote, the verification result and an optional audio player.
- Reviewer decisions (Accept, Reject, Flag) with a live review count. Decisions are kept for the browser session only.
- DNotifier execution details: stages, model, session IDs, connection and plan information. The App ID is shown masked and the secret is never shown.
- DNotifier errors are shown as errors and stop the audit, instead of looking like a normal result.
- A labelled sample-data demo that needs no audio and no credentials.

## Architecture

```
 Audio + field IDs, questions, answer types      (submitted answers are NOT included)
        |
        v
 EchoExtractor        DNotifier AI call 1: candidate answers + supporting quotes
        |
        v
 EvidenceVerifier     DNotifier AI call 2: SUPPORTED / UNSUPPORTED / UNCERTAIN
        |
        v
 Comparison engine    Python only. Submitted answers enter HERE.
        |             MATCH / POTENTIAL_MISMATCH / NEEDS_REVIEW
        v
 Streamlit UI         Findings, evidence, Accept / Reject / Flag
```

| File | Purpose |
|---|---|
| `app.py` | Streamlit app: pages, navigation, session state |
| `styles.css` | Visual system |
| `dnotifier_client.py` | DNotifier client, request helpers, error handling |
| `echo_extractor.py` | AI call 1 |
| `evidence_verifier.py` | AI call 2 |
| `comparison_engine.py` | Deterministic comparison |
| `tests/` | Unit tests for the comparison engine |
| `static/` | Bundled fonts (IBM Plex) and favicon |
| `.streamlit/config.toml` | Theme and font registration |

## Technology stack

Python 3.12, [Streamlit](https://streamlit.io) 1.68, the [DNotifier](https://dnotifier.gitbook.io/product-docs) Python SDK 1.0.18, pandas, python-dotenv, pytest. Interface fonts are IBM Plex Sans and IBM Plex Mono, bundled under the SIL Open Font License (`static/fonts/OFL.txt`).

## Installation

```powershell
git clone https://github.com/ali-scribe/FieldEcho.git
cd FieldEcho
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration

Copy the example file and fill in your own DNotifier credentials. `.env` is git-ignored.

```powershell
copy .env.example .env              # macOS/Linux: cp .env.example .env
```

| Variable | Required | Purpose |
|---|---|---|
| `DNOTIFIER_APP_ID` | yes | App ID from your DNotifier project |
| `DNOTIFIER_APP_SECRET` | yes | App secret from your DNotifier project |
| `DNOTIFIER_USER_ID` | yes | Any stable service identifier, for example `fieldecho-service` |
| `DNOTIFIER_PROVIDER` | no | Provider string for the model, exactly as DNotifier lists it |
| `DNOTIFIER_MODEL` | no | Model id. Leave both unset to use the project default |

Choosing a provider is not optional in practice. The model must accept audio, and the provider must be connected in the DNotifier portal under Projects > AI Studio > Providers. FieldEcho does not choose a provider for you.

## Run the app

```powershell
streamlit run app.py
```

Open http://localhost:8501. Optional connection check: `python dnotifier_client.py` prints your plan limits and sends one text request. It prints your full App ID, so do not run it while sharing your screen.

## Run the tests

```powershell
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

There are 26 tests. They cover the comparison engine and its normalization rules. They do not cover the AI calls or the interface.

## Demo

You can try the whole review flow without audio or credentials:

1. Run the app and open **Audit**.
2. Click **Load demo results**.
3. Open each finding in **Findings**.

The demo shows three synthetic findings, clearly labelled as sample data and not AI output: age 53 against 35 is a `POTENTIAL_MISMATCH`, household size 6 against 6 is a `MATCH`, and an unsure district is `NEEDS_REVIEW`. Reviewer actions are switched off for sample data.

## What has and has not been tested

**Tested**
- The comparison engine: 26 unit tests.
- The interface in a real browser, from 1440px down to 390px wide, with the AI calls replaced by stand-ins. This covered upload, run, review decisions, filters and error states.
- DNotifier authentication, and one text-only request through DNotifier using provider `open_ai` and model `gpt-4o`, which succeeded.
- That submitted answers do not appear in any payload built for the AI calls, using fake clients.
- How the app reacts to failed or malformed AI responses, using fake clients.
- The interface against an automated design audit (Kesai `check_design`), with documented exceptions.

**Not tested**
- A successful end-to-end audit with real audio against a real model. See below.

## Current limitations

- **Live audio extraction is unverified.** On the DNotifier subscription used during development, the provider `gemini` was reported as "not available for this subscription", the project default model (`gpt-3.5-turbo`) was reported as deprecated, and `gpt-4o` rejected a WAV file part, accepting only PDF files. No model that accepts audio was reachable, so EchoExtractor and EvidenceVerifier have never returned a real result. The request format and the error handling were corrected afterwards and tested only with fake clients.
- The prompts and the parsing of the model's JSON reply have not been exercised against a real model's answer.
- Only a short WAV file (about 1.2 MB) was sent to DNotifier. Larger files, other audio formats, and the SDK's 60-second request timeout are untested.
- Reviewer decisions are not saved. Refreshing the browser loses the results.
- There is no user authentication. Run the app locally and do not expose it publicly.
- The interface is light theme only and was built against Streamlit 1.68. Its custom CSS relies on Streamlit's internal page structure and may need changes on other versions.

## License

MIT. See [LICENSE](LICENSE).
