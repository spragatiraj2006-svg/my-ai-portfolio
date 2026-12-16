import json
import os
import re
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import APIConnectionError, APIError, Groq
from streamlit.errors import StreamlitSecretNotFoundError


APP_DIR = Path(__file__).resolve().parent
SAMPLE_CSV = APP_DIR / "data" / "event_registrations.csv"
MODEL = "openai/gpt-oss-20b"
REQUIRED_COLUMNS = {"event_name", "department", "attended", "feedback_score"}
EMAIL_TYPES = {
    "thank_you": "Thank-you email (attended)",
    "we_missed_you": "We-missed-you email (absent)",
    "invite": "New-event invitation",
}


def read_csv(source) -> pd.DataFrame:
    try:
        frame = pd.read_csv(source)
    except pd.errors.EmptyDataError as exc:
        raise ValueError("The CSV is empty. Upload a CSV with a header and data rows.") from exc
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise ValueError("The file could not be read as a valid CSV. Check its encoding and format.") from exc

    frame.columns = [str(column).strip() for column in frame.columns]
    if frame.columns.duplicated().any():
        raise ValueError("The CSV has duplicate column names after trimming whitespace.")
    if frame.empty:
        raise ValueError("The CSV has headers but no data rows.")

    missing = sorted(REQUIRED_COLUMNS - set(frame.columns))
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))

    for column in ("event_name", "department", "attended"):
        frame[column] = frame[column].astype("string").str.strip()
        if frame[column].isna().any() or frame[column].eq("").any():
            raise ValueError(f"The '{column}' column contains blank values.")

    attendance_values = {
        "yes": True,
        "y": True,
        "true": True,
        "1": True,
        "attended": True,
        "no": False,
        "n": False,
        "false": False,
        "0": False,
        "absent": False,
    }
    normalized_attendance = frame["attended"].str.casefold()
    invalid_attendance = ~normalized_attendance.isin(attendance_values)
    if invalid_attendance.any():
        values = sorted(frame.loc[invalid_attendance, "attended"].unique().tolist())
        raise ValueError("Unrecognized attendance values: " + ", ".join(values[:5]))
    frame["attended"] = normalized_attendance.map(attendance_values).astype(bool)

    feedback_text = frame["feedback_score"].astype("string").str.strip()
    nonblank_feedback = feedback_text.notna() & feedback_text.ne("")
    feedback = pd.to_numeric(feedback_text, errors="coerce")
    invalid_feedback = nonblank_feedback & feedback.isna()
    if invalid_feedback.any():
        raise ValueError("The 'feedback_score' column contains non-numeric values.")
    frame["feedback_score"] = feedback
    return frame


def grouped_metrics(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    result = (
        frame.groupby(column, dropna=False)
        .agg(
            registrations=("attended", "size"),
            attendees=("attended", "sum"),
            attendance_rate_pct=("attended", "mean"),
            average_feedback=("feedback_score", "mean"),
        )
        .reset_index()
    )
    result["attendance_rate_pct"] = (result["attendance_rate_pct"] * 100).round(1)
    result["average_feedback"] = result["average_feedback"].round(2)
    return result


def metric_records_for_prompt(frame: pd.DataFrame, column: str) -> list:
    return json.loads(grouped_metrics(frame, column).to_json(orient="records"))


def get_api_key() -> str:
    try:
        secret_key = st.secrets.get("GROQ_API_KEY", "")
    except StreamlitSecretNotFoundError:
        secret_key = ""
    return secret_key or os.getenv("GROQ_API_KEY", "")


def prompt_text(filename: str) -> str:
    return (APP_DIR / "prompts" / filename).read_text(encoding="utf-8")


def contains_contact_details(value: str) -> bool:
    has_email = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", value) is not None
    has_phone = re.search(r"\+?\d[\d\s().-]{7,}\d", value) is not None
    return has_email or has_phone


def ensure_prompt_labels_are_safe(frame: pd.DataFrame) -> None:
    labels = pd.concat([frame["event_name"], frame["department"]]).dropna().unique()
    if any(contains_contact_details(str(label)) for label in labels):
        raise ValueError(
            "An event or department label appears to contain contact details. "
            "Remove it before requesting AI-generated content."
        )


def request_json(client: Groq, system_prompt: str, user_payload: dict) -> dict:
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": json.dumps(user_payload, ensure_ascii=False, allow_nan=False),
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.4,
    )
    if not response.choices or not response.choices[0].message.content:
        raise ValueError("The AI returned an empty response. Please try again.")
    try:
        result = json.loads(response.choices[0].message.content)
    except json.JSONDecodeError as exc:
        raise ValueError("The AI response was not valid JSON. Please try again.") from exc
    if not isinstance(result, dict):
        raise ValueError("The AI response had an unexpected format. Please try again.")
    return result


def validate_email_drafts(result: dict) -> dict:
    validated = {}
    required_placeholders = ("{{event_name}}", "{{department}}")
    for key in EMAIL_TYPES:
        item = result.get(key)
        if not isinstance(item, dict):
            raise ValueError(f"The AI response is missing the '{key}' email.")
        subject, body = item.get("subject"), item.get("body")
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError(f"The AI returned an empty subject for the '{key}' email.")
        if not isinstance(body, str) or not body.strip():
            raise ValueError(f"The AI returned an empty body for the '{key}' email.")
        missing = [placeholder for placeholder in required_placeholders if placeholder not in body]
        if missing:
            raise ValueError(
                f"The '{key}' email is missing required placeholders: " + ", ".join(missing)
            )
        validated[key] = {"subject": subject.strip(), "body": body.strip()}
    return validated


def main() -> None:
    st.set_page_config(page_title="Event Attendance Insights", page_icon="📊", layout="wide")
    st.title("Event Attendance Insights")
    st.caption("Upload registration data to review attendance and feedback, then draft AI-assisted communications.")

    uploaded_file = st.file_uploader("Upload a CSV file", type=["csv"])
    try:
        data = read_csv(uploaded_file if uploaded_file is not None else SAMPLE_CSV)
    except (OSError, ValueError) as exc:
        st.error(str(exc))
        st.stop()

    st.caption(
        "Using the sample CSV. Upload your own file above to replace it."
        if uploaded_file is None
        else f"Loaded {uploaded_file.name}."
    )
    st.subheader("Data preview")
    st.dataframe(data.head(20), use_container_width=True, hide_index=True)

    st.subheader("Attendance dashboard")
    event_options = ["All events"] + sorted(data["event_name"].unique().tolist())
    department_options = ["All departments"] + sorted(data["department"].unique().tolist())
    event_filter = st.selectbox("Filter by event", event_options)
    department_filter = st.selectbox("Filter by department", department_options)

    filtered = data
    if event_filter != "All events":
        filtered = filtered.loc[filtered["event_name"] == event_filter]
    if department_filter != "All departments":
        filtered = filtered.loc[filtered["department"] == department_filter]

    if filtered.empty:
        st.info("No registrations match both selected filters.")
    else:
        registrations = int(filtered["attended"].size)
        attendees = int(filtered["attended"].sum())
        attendance_rate = float(filtered["attended"].mean() * 100)
        average_feedback = filtered["feedback_score"].mean()
        metric_columns = st.columns(4)
        metric_columns[0].metric("Registrations", registrations)
        metric_columns[1].metric("Attendees", attendees)
        metric_columns[2].metric("Attendance rate", f"{attendance_rate:.1f}%")
        metric_columns[3].metric(
            "Average feedback",
            "N/A" if pd.isna(average_feedback) else f"{average_feedback:.2f}",
        )

        event_metrics = grouped_metrics(filtered, "event_name")
        department_metrics = grouped_metrics(filtered, "department")
        chart_col, department_chart_col = st.columns(2)
        with chart_col:
            st.markdown("**Attendance rate by event**")
            st.bar_chart(event_metrics.set_index("event_name")["attendance_rate_pct"])
        with department_chart_col:
            st.markdown("**Attendance rate by department**")
            st.bar_chart(department_metrics.set_index("department")["attendance_rate_pct"])

        table_col, department_table_col = st.columns(2)
        with table_col:
            st.markdown("**Event metrics**")
            st.dataframe(event_metrics, use_container_width=True, hide_index=True)
        with department_table_col:
            st.markdown("**Department metrics**")
            st.dataframe(department_metrics, use_container_width=True, hide_index=True)

    st.subheader("Email drafts")
    st.caption(
        "Drafts are templates only. No recipient names, addresses, registration IDs, or contact details are sent to Groq."
    )
    email_event = st.selectbox("Event for email templates", sorted(data["event_name"].unique().tolist()))
    email_department = st.selectbox(
        "Department for email templates", sorted(data["department"].unique().tolist())
    )
    if st.button("Generate three email previews", type="primary"):
        st.session_state.pop("email_drafts", None)
        api_key = get_api_key()
        if not api_key:
            st.error("Groq API key not found. Set GROQ_API_KEY in .env or Streamlit app Secrets.")
        else:
            try:
                ensure_prompt_labels_are_safe(data)
                client = Groq(api_key=api_key)
                raw_drafts = request_json(
                    client,
                    prompt_text("email_drafts.txt"),
                    {"event_name": email_event, "department": email_department},
                )
                st.session_state["email_drafts"] = validate_email_drafts(raw_drafts)
                st.success("Email drafts generated and placeholder checks passed.")
            except (APIConnectionError, APIError) as exc:
                st.error(f"Groq could not generate the email drafts: {exc}")
            except ValueError as exc:
                st.error(str(exc))

    drafts = st.session_state.get("email_drafts")
    if drafts:
        for key, label in EMAIL_TYPES.items():
            with st.expander(label, expanded=True):
                draft = drafts[key]
                st.markdown(f"**Subject:** {draft['subject']}")
                st.text(draft["body"])
                missing = [
                    placeholder
                    for placeholder in ("{{event_name}}", "{{department}}")
                    if placeholder not in draft["body"]
                ]
                if missing:
                    st.error("Placeholder check failed: " + ", ".join(missing))
                else:
                    st.success("Placeholder check passed: event and department tokens are present.")

    st.subheader("HOD event report")
    if st.button("Generate one-paragraph report"):
        st.session_state.pop("hod_report", None)
        api_key = get_api_key()
        if not api_key:
            st.error("Groq API key not found. Set GROQ_API_KEY in .env or Streamlit app Secrets.")
        elif filtered.empty:
            st.error("There is no filtered attendance data to summarize.")
        else:
            try:
                ensure_prompt_labels_are_safe(filtered)
                summary = {
                    "filters": {
                        "event": event_filter,
                        "department": department_filter,
                    },
                    "event_metrics": metric_records_for_prompt(filtered, "event_name"),
                    "department_metrics": metric_records_for_prompt(filtered, "department"),
                }
                client = Groq(api_key=api_key)
                report_result = request_json(
                    client,
                    prompt_text("hod_report.txt"),
                    {"aggregated_metrics": summary},
                )
                report = report_result.get("report")
                if not isinstance(report, str) or not report.strip():
                    raise ValueError("The AI returned an empty report. Please try again.")
                if "\n\n" in report.strip():
                    raise ValueError("The AI report contains multiple paragraphs. Please try again.")
                st.session_state["hod_report"] = report.strip()
            except (APIConnectionError, APIError) as exc:
                st.error(f"Groq could not generate the HOD report: {exc}")
            except ValueError as exc:
                st.error(str(exc))

    if st.session_state.get("hod_report"):
        st.write(st.session_state["hod_report"])


if __name__ == "__main__":
    load_dotenv(APP_DIR / ".env")
    main()
