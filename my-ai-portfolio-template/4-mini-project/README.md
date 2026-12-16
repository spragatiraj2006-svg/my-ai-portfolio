# Event Attendance Insights

A Streamlit application for previewing event registration data, reviewing attendance and feedback metrics, and generating email templates and an HOD summary through Groq.

## Problem and dataset source

The app helps event organizers review participation and feedback by event and department, then prepare consistent follow-up communications. The bundled sample at `data/event_registrations.csv` is the event registration CSV supplied with this project; upload a CSV with the required columns to use a different dataset.

Required columns: `event_name`, `department`, `attended`, and `feedback_score`. Feedback scores may be blank. Attendance accepts `Yes`/`No`, `Y`/`N`, `True`/`False`, `1`/`0`, or `Attended`/`Absent`.

## AI workflow and prompts

All calculations, filters, counts, attendance rates, and feedback averages are performed in pandas. The app sends only selected event/department labels for email templates, and grouped aggregate metrics for the HOD report. It does not send registration IDs, names, email addresses, or other contact columns. Labels that look like email addresses or phone numbers are blocked from AI prompts.

Prompt files are in `prompts/`. The email prompts request thank-you (attended), we-missed-you (absent), and new-event invitation templates with the literal `{{event_name}}` and `{{department}}` placeholders in each email body. The app validates both placeholders before displaying the previews. AI output format, empty responses, and Groq API errors are surfaced in the UI.

**Model:** `openai/gpt-oss-20b` through the Groq API.

## Run locally

1. Use Python 3.10 or later.
2. Install dependencies: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and set your `GROQ_API_KEY`, or use Streamlit Secrets.
4. Start the app: `streamlit run app.py`

The sample CSV loads automatically when no file is uploaded. Do not upload real personal or confidential data.

## Deploy to Streamlit Community Cloud

Deploy this repository, set the app entry point to `app.py`, then add `GROQ_API_KEY` under the app's **Settings → Secrets**. Never commit `.env` or an API key. The `.env.example` file contains only a placeholder.

**Live app link:** Add the deployed Streamlit Community Cloud URL here after deployment.

## Testing and improvement

No tests or app run have been performed in this delivery, as requested. The ten-case checklist and edge cases are recorded as **Not run** in [test-log.md](./test-log.md); replace the statuses with actual results after testing.

**Prompt change and re-test:** Not performed. After the initial test run, make one prompt change, repeat the relevant cases, and record the honest before/after result in [test-log.md](./test-log.md).

## Responsible AI checks

- Upload only synthetic, public, or otherwise approved non-confidential data; do not upload real personal data.
- Contact and registration fields are not included in prompts; suspicious contact-like event/department labels are blocked.
- AI output is a draft for human review, not an automated email send.
- Verify generated content and placeholders before use. The app does not infer a cause for attendance or feedback patterns.
- Keep the Groq API key in local `.env` or Streamlit Community Cloud Secrets, not in source control.

## Project Link = https://my-ai-portfolio-dfuhbbfimxdjdudbmparnw.streamlit.app/
