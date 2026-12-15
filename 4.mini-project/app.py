import json
import os
import re
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

st.set_page_config(page_title="CCTS - Call Quality Scorer", layout="wide")
load_dotenv()

REQUIRED_COLUMNS = [
    "call_id",
    "agent_id",
    "call_date",
    "duration_sec",
    "transcript",
    "resolved",
]
CHECKLIST_ITEMS = ["Greeting", "Verification", "Empathy", "Resolution", "Closing"]


def get_api_key() -> str | None:
    key = os.getenv("GROQ_API_KEY")
    if key and key.strip():
        return key.strip()
    try:
        if "GROQ_API_KEY" in st.secrets:
            return str(st.secrets["GROQ_API_KEY"]).strip()
    except Exception:
        pass
    return None


def mask_pii(text: str) -> str:
    if not isinstance(text, str):
        return ""
    # Mask 16-digit card numbers (with spaces or hyphens)
    masked = re.sub(r"\b(?:\d[ -]*?){13,16}\b", "[MASKED_CARD]", text)
    # Mask phone numbers (10+ digits or formatted patterns)
    masked = re.sub(
        r"(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b",
        "[MASKED_PHONE]",
        masked,
    )
    # Mask street addresses (number + common street suffixes)
    masked = re.sub(
        r"\b\d{1,5}\s+[A-Za-z0-9\s.]+?\b(?:Street|St|Road|Rd|Avenue|Ave|Boulevard|Blvd|Lane|Ln|Drive|Dr|Way|Court|Ct)\b",
        "[MASKED_ADDRESS]",
        masked,
        flags=re.IGNORECASE,
    )
    return masked


def compute_agent_metrics(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    work["duration_sec"] = pd.to_numeric(work["duration_sec"], errors="coerce")
    work["is_resolved"] = (
        work["resolved"].astype(str).str.strip().str.lower().isin(["yes", "true", "1"])
    )
    grouped = (
        work.groupby("agent_id", as_index=False)
        .agg(
            total_calls=("call_id", "count"),
            avg_duration_sec=("duration_sec", "mean"),
            resolution_rate_pct=("is_resolved", lambda s: round(s.mean() * 100, 1)),
        )
    )
    grouped["avg_duration_sec"] = grouped["avg_duration_sec"].round(1)
    return grouped


def validate_checklist_quotes(transcript_text: str, checklist_raw: dict) -> dict:
    validated = {}
    for item in CHECKLIST_ITEMS:
        entry = checklist_raw.get(item, {}) if isinstance(checklist_raw, dict) else {}
        score = str(entry.get("score", "No")).strip().capitalize()
        quote = str(entry.get("quote", "")).strip()

        # Every "Yes" requires an exact substring match in the transcript
        if score == "Yes" and quote and (quote in transcript_text):
            validated[item] = {"score": "Yes", "quote": quote}
        else:
            validated[item] = {
                "score": "No",
                "quote": quote if quote in transcript_text else "",
            }
    return validated


def analyze_transcript(client: Groq, model_name: str, transcript_text: str) -> dict:
    prompt = f"""Analyze this single customer support call transcript.
Return ONLY valid JSON with this exact structure:
{{
  "summary": {{
    "Issue": "short phrase",
    "Action": "short phrase",
    "Outcome": "short phrase"
  }},
  "checklist": {{
    "Greeting": {{"score": "Yes or No", "quote": "exact substring from transcript or empty string"}},
    "Verification": {{"score": "Yes or No", "quote": "exact substring from transcript or empty string"}},
    "Empathy": {{"score": "Yes or No", "quote": "exact substring from transcript or empty string"}},
    "Resolution": {{"score": "Yes or No", "quote": "exact substring from transcript or empty string"}},
    "Closing": {{"score": "Yes or No", "quote": "exact substring from transcript or empty string"}}
  }},
  "coaching_tip": "one concise coaching tip for the agent"
}}

Rules:
- For any checklist item marked "Yes", "quote" MUST be an exact word-for-word substring copied from the transcript below.
- If there is no exact quote in the transcript supporting a checklist item, set "score" to "No" and "quote" to "".

Transcript:
{transcript_text}
"""
    response = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
    )
    raw_content = response.choices[0].message.content or ""
    cleaned = raw_content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()

    parsed = json.loads(cleaned)
    summary_raw = parsed.get("summary", {}) if isinstance(parsed, dict) else {}
    summary = {
        "Issue": str(summary_raw.get("Issue", "Not specified")),
        "Action": str(summary_raw.get("Action", "Not specified")),
        "Outcome": str(summary_raw.get("Outcome", "Not specified")),
    }
    checklist = validate_checklist_quotes(transcript_text, parsed.get("checklist", {}))
    coaching_tip = str(parsed.get("coaching_tip", "Review call handling and customer follow-up.")).strip()
    return {
        "summary": summary,
        "checklist": checklist,
        "coaching_tip": coaching_tip,
    }


st.title("Call Centre Transcript Quality Scorer (CCTS)")
st.caption("Upload call transcripts, view agent metrics, and score calls with Groq API.")

api_key = get_api_key()
model_name = st.sidebar.text_input("Groq Model ID", value="openai/gpt-oss-20b")

if not api_key:
    st.warning("GROQ_API_KEY not found in `.env` or `st.secrets`. Add it before running AI analysis.")

uploaded_file = st.file_uploader("Upload call_transcripts.csv", type=["csv"])

if uploaded_file is not None:
    try:
        df = pd.read_csv(uploaded_file)
    except Exception as exc:
        st.error(f"Could not read CSV file: {exc}")
        st.stop()

    if df.empty:
        st.error("The uploaded CSV file is empty.")
        st.stop()

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_cols:
        st.error(f"Missing required columns: {', '.join(missing_cols)}")
        st.stop()

    df_clean = df.copy()
    df_clean["transcript"] = df_clean["transcript"].astype(str).apply(mask_pii)

    st.subheader("1. Dataset Preview (PII Masked)")
    st.dataframe(df_clean, use_container_width=True)

    st.subheader("2. Agent Performance (Pandas)")
    agent_metrics = compute_agent_metrics(df_clean)
    st.dataframe(agent_metrics, use_container_width=True)

    st.subheader("3. Call Detail & Quality Scoring")
    call_ids = df_clean["call_id"].astype(str).tolist()
    selected_call = st.selectbox("Select a Call ID to inspect or score", call_ids)
    row = df_clean[df_clean["call_id"].astype(str) == selected_call].iloc[0]

    st.write(
        f"**Agent:** `{row['agent_id']}` | **Date:** `{row['call_date']}` | "
        f"**Duration:** `{row['duration_sec']}s` | **Resolved:** `{row['resolved']}`"
    )
    st.text_area("Transcript", value=row["transcript"], height=110, disabled=True)

    if st.button("Score Selected Call"):
        if not api_key:
            st.error("Please set GROQ_API_KEY in your `.env` file first.")
        else:
            try:
                client = Groq(api_key=api_key)
                with st.spinner("Analyzing transcript with Groq..."):
                    result = analyze_transcript(client, model_name.strip(), row["transcript"])

                st.markdown("**Three-Point Summary**")
                st.write(f"- **Issue:** {result['summary']['Issue']}")
                st.write(f"- **Action:** {result['summary']['Action']}")
                st.write(f"- **Outcome:** {result['summary']['Outcome']}")

                st.markdown("**Quality Checklist (Quote-Validated)**")
                rows_display = []
                yes_count = 0
                for item in CHECKLIST_ITEMS:
                    info = result["checklist"][item]
                    if info["score"] == "Yes":
                        yes_count += 1
                    rows_display.append(
                        {
                            "Item": item,
                            "Score": info["score"],
                            "Supporting Quote": info["quote"] or "—",
                        }
                    )
                st.write(f"**Checklist Score:** {yes_count} / {len(CHECKLIST_ITEMS)} Yes")
                st.dataframe(pd.DataFrame(rows_display), use_container_width=True)

                st.markdown("**Coaching Tip**")
                st.info(result["coaching_tip"])

            except json.JSONDecodeError:
                st.error("AI returned invalid JSON. Try scoring the call again.")
            except Exception as exc:
                st.error(f"Groq API error: {exc}")
