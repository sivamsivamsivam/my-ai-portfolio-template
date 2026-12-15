# Reflection

## What AI did well
* **Structured the Streamlit and Pandas application quickly:** Generated working boilerplate for uploading `call_transcripts.csv`, masking PII in the preview, computing per-agent call duration and resolution rates with Pandas, and wiring up the Groq API scoring flow.
* **Accelerated debugging of terminal and path issues:** Quickly identified why `streamlit` failed due to Windows PATH settings (`python -m streamlit run app.py`), located the nested `4.mini-project` directory, and caught drive-letter mismatches (`N:\` vs. `C:\`) in PowerShell.
* **Enforced grounded outputs and security hygiene:** Separated deterministic data aggregation (Pandas) from LLM-based qualitative scoring, validated extracted quotes against the source transcript, and kept sensitive credentials isolated in a local `.env` file outside the GitHub repository.

## Where AI failed
* **Assumed a clean initial directory layout:** Initial commands assumed `app.py` was in the top-level repository folder rather than inside a nested `github--template-toolkit-44110791-main/4.mini-project/` path created when extracting the ZIP archive.
* **Relied on `streamlit` being on the system PATH:** Suggested running `streamlit run app.py` directly before switching to `python -m streamlit run app.py`, which caused `CommandNotFoundException` errors on a user-level Windows Python installation.
* **Needed manual verification for external account and UI steps:** Could not directly resolve browser-specific authentication errors on the Groq Console login page or handle GitHub's web file-path input splitting on `/` without manual steps.

## What I will do differently
* **Clone the repository directly instead of downloading a ZIP:** Use `git clone` into a short, clean local folder path so the directory structure matches GitHub from the start and changes can be pushed directly from VS Code's Source Control panel.
* **Use a project virtual environment (`.venv`) and `.gitignore` from day one:** Create and activate a local `.venv` inside VS Code before installing `requirements.txt`, and add `.env` and `.venv` to `.gitignore` immediately so dependencies and secrets stay clean.
* **Verify API access and test edge cases early:** Generate and test the `GROQ_API_KEY` in `.env` before building UI layers, and systematically log pass/fail checks across short, unresolved, and standard call transcripts.