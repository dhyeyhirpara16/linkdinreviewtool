# LinkedIn Master Review Tool

A local Python web app that reviews a LinkedIn profile, compares it with a resume and job description, suggests stronger copy, and stores recent reviews in SQLite.

## Features

- Import a LinkedIn profile from a PDF export or a public profile URL.
- Upload a resume PDF or paste resume text for consistency checks.
- Paste a job description to get ATS keyword gaps and job-match scoring.
- Generate multiple headline options, multiple about versions, and multiple experience rewrite styles.
- Detect likely seniority level and industry focus.
- Compare original vs improved profile copy.
- Export reports as TXT, HTML, JSON, DOCX, or PDF using free libraries.
- Save projects and recent reviews locally in `instance/linkedin_review_store.db`.
- Save review history locally in `instance/linkedin_review_store.db`.
- Use only free local logic and free Python packages.

## Quick Start

1. Create a `.env` file from `.env.example`.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Start the app:

```bash
python app.py
```

4. Open `http://127.0.0.1:8000`

## Environment Variables

- `APP_HOST`: optional; defaults to `127.0.0.1`.
- `APP_PORT`: optional; defaults to `8000`.

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## Notes

- This version is fully free and does not require any paid API.
- URL import is best-effort and works best for public profile pages.
- LinkedIn PDF exports are more reliable than live LinkedIn URLs.
- DOCX and PDF export use free Python libraries from `requirements.txt`.
