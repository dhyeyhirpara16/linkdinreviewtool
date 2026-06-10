from __future__ import annotations

import html
from email.parser import BytesParser
from email.policy import default
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server

from linkedin_review.config import AppConfig
from linkedin_review.exporters import ExportErrorMessage, export_report
from linkedin_review.importers import (
    ImportErrorMessage,
    import_profile_from_pdf,
    import_profile_from_url,
    import_resume_text_from_pdf,
    merge_profile_data,
)
from linkedin_review.models import CHECKBOX_FIELDS, ProfileData
from linkedin_review.review_engine import HeuristicReview, build_heuristic_review
from linkedin_review.storage import ReviewStore

INPUT_FIELDS = [
    ("project_name", "Project Name", "e.g. PM Job Search 2026"),
    ("full_name", "Full Name", "e.g. Priya Sharma"),
    ("current_role", "Current Role", "e.g. Business Analyst"),
    ("target_role", "Target Role", "e.g. Product Manager"),
    ("industry", "Industry", "e.g. SaaS, Fintech, Healthcare"),
    ("location", "Location", "e.g. Bengaluru, India"),
    ("source_url", "Public Profile URL", "Paste a public LinkedIn/profile URL"),
]
TEXTAREAS = [
    ("job_description", "Job Description", "Paste the job post to get ATS keyword and match analysis.", 8),
    ("headline", "LinkedIn Headline", "Paste your current headline", 4),
    ("about", "About Section", "Paste your LinkedIn about section", 7),
    ("experience", "Experience", "Paste your latest experience bullets or role summary", 8),
    ("skills", "Skills", "Comma-separated skills", 4),
    ("accomplishments", "Accomplishments", "Wins, metrics, awards, promotions", 5),
    ("goals", "Career Goals", "What kind of opportunities are you targeting next?", 4),
    ("resume_text", "Resume Text", "Paste resume text manually if you do not want to upload a resume PDF.", 8),
]
CHECKBOX_LABELS = {
    "has_profile_photo": "Profile photo added",
    "has_banner": "Banner image added",
    "has_featured": "Featured section added",
    "has_certifications": "Certifications listed",
    "has_custom_url": "Custom LinkedIn URL set",
    "has_creator_mode": "Creator mode enabled",
}


class LinkedInReviewWebApp:
    def __init__(self, config: AppConfig):
        self.config = config
        self.store = ReviewStore(config.db_path)

    def __call__(self, environ, start_response):
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "/")
        if method == "GET" and path == "/":
            return self._respond_html(start_response, self._render_page())
        if method == "POST" and path == "/review":
            return self._handle_review(environ, start_response)
        if method == "POST" and path == "/export":
            return self._handle_export(environ, start_response)
        return self._respond_html(start_response, self._render_page(error="Page not found."), "404 Not Found")

    def _handle_review(self, environ, start_response):
        fields, files = _parse_request_data(environ)
        profile, error = self._build_profile(fields, files)
        if error:
            return self._respond_html(start_response, self._render_page(profile=profile, error=error), "400 Bad Request")
        review = build_heuristic_review(profile)
        self.store.save_review(profile, review, review.summary_markdown, review.mode)
        return self._respond_html(start_response, self._render_page(profile=profile, review=review))

    def _handle_export(self, environ, start_response):
        fields, files = _parse_request_data(environ)
        profile, error = self._build_profile(fields, files)
        if error:
            return self._respond_html(start_response, self._render_page(profile=profile, error=error), "400 Bad Request")
        review = build_heuristic_review(profile)
        export_format = fields.get("format", "txt")
        try:
            content_type, filename, payload = export_report(profile, review, export_format)
        except ExportErrorMessage as exc:
            return self._respond_html(start_response, self._render_page(profile=profile, review=review, error=str(exc)), "400 Bad Request")
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(payload))),
            ("Content-Disposition", f'attachment; filename="{filename}"'),
        ]
        start_response("200 OK", headers)
        return [payload]

    def _build_profile(self, fields: dict[str, str], files: dict[str, dict[str, str | bytes]]) -> tuple[ProfileData, str]:
        action = fields.get("action", "manual_review")
        profile = ProfileData.from_form(fields)

        try:
            if files.get("resume_pdf"):
                profile.resume_text = import_resume_text_from_pdf(
                    files["resume_pdf"]["content"],
                    str(files["resume_pdf"]["filename"]),
                ).strip()
            if action == "import_url_review":
                if not profile.source_url.strip():
                    return profile, "Paste a public profile URL before using URL import."
                profile = merge_profile_data(import_profile_from_url(profile.source_url), profile)
            elif action == "import_profile_pdf_review":
                uploaded = files.get("profile_pdf")
                if not uploaded:
                    return profile, "Upload a profile PDF before using PDF import."
                profile = merge_profile_data(
                    import_profile_from_pdf(uploaded["content"], str(uploaded["filename"])),
                    profile,
                )
        except ImportErrorMessage as exc:
            return profile, str(exc)

        if profile.is_empty():
            return profile, "Add profile content, import a profile, or paste data before running the review."
        return profile.normalized(), ""

    def _respond_html(self, start_response, page: str, status: str = "200 OK"):
        body = page.encode("utf-8")
        start_response(status, [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body)))])
        return [body]

    def _render_page(self, profile: ProfileData | None = None, review: HeuristicReview | None = None, error: str = "") -> str:
        profile = profile or ProfileData()
        history = self.store.list_recent_reviews()
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>LinkedIn Master Review Tool</title>
  <style>
    :root {{
      --bg: #f5efe5; --panel: rgba(255,255,255,0.92); --line: rgba(22,42,52,0.12);
      --ink: #1a3138; --muted: #61727a; --accent: #0e7c74; --warm: #d06b37; --soft: #dff1ee;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; color: var(--ink); font-family: "Trebuchet MS", Verdana, sans-serif;
      background: radial-gradient(circle at top left, rgba(208,107,55,0.18), transparent 28%),
                  radial-gradient(circle at top right, rgba(14,124,116,0.18), transparent 28%),
                  linear-gradient(160deg, #f6ead9 0%, #f9f3eb 48%, #edf6f3 100%);
    }}
    h1, h2, h3 {{ margin: 0 0 12px; line-height: 1.1; font-family: Georgia, "Times New Roman", serif; }}
    p {{ margin: 0 0 12px; line-height: 1.6; }}
    .page {{ max-width: 1460px; margin: 0 auto; padding: 26px 18px 36px; }}
    .hero, .layout {{ display: grid; gap: 18px; }}
    .hero {{ grid-template-columns: 1.35fr 0.65fr; margin-bottom: 18px; }}
    .layout {{ grid-template-columns: 1.05fr 0.95fr; align-items: start; }}
    .card, .box {{
      background: var(--panel); border: 1px solid var(--line); border-radius: 24px; padding: 22px;
      box-shadow: 0 24px 56px rgba(16,33,40,0.11);
    }}
    .box {{ border-radius: 18px; background: rgba(255,255,255,0.72); padding: 18px; }}
    .eyebrow, .pill {{
      display: inline-flex; align-items: center; padding: 8px 12px; border-radius: 999px;
      font-size: 13px; font-weight: 700;
    }}
    .eyebrow {{ background: var(--soft); color: var(--accent); letter-spacing: 0.05em; text-transform: uppercase; }}
    .pill {{ background: rgba(208,107,55,0.12); color: var(--warm); }}
    .subtle {{ color: var(--muted); }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
    .wide {{ grid-column: 1 / -1; }}
    .field {{ display: flex; flex-direction: column; gap: 8px; }}
    input, textarea {{
      width: 100%; border: 1px solid rgba(22,42,52,0.18); border-radius: 16px; padding: 14px 15px;
      background: rgba(255,255,255,0.84); color: var(--ink); font: inherit; resize: vertical;
    }}
    textarea {{ min-height: 110px; }}
    label {{ font-size: 14px; font-weight: 700; }}
    .checklist {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px 16px; margin-top: 8px; }}
    .check-item {{ display: flex; gap: 10px; align-items: center; }}
    .check-item input {{ width: auto; }}
    .actions {{ display: flex; gap: 12px; align-items: center; margin-top: 18px; flex-wrap: wrap; }}
    button {{
      border: 0; border-radius: 999px; padding: 14px 20px; cursor: pointer;
      background: linear-gradient(135deg, var(--accent), #13698a); color: white; font: inherit; font-weight: 700;
    }}
    .ghost {{ background: white; color: var(--ink); border: 1px solid rgba(22,42,52,0.14); }}
    .stack {{ display: grid; gap: 16px; }}
    .score-grid {{ display: grid; gap: 10px; margin-top: 16px; }}
    .score-row {{ display: grid; grid-template-columns: 140px 1fr 62px; gap: 12px; align-items: center; font-size: 14px; }}
    .track {{ height: 12px; background: rgba(22,42,52,0.08); border-radius: 999px; overflow: hidden; }}
    .track span {{ display: block; height: 100%; background: linear-gradient(90deg, var(--warm), var(--accent)); }}
    .triples {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }}
    .history {{ display: grid; gap: 12px; }}
    .history-item {{ padding: 14px; border-radius: 16px; background: rgba(255,255,255,0.72); border: 1px solid rgba(22,42,52,0.1); }}
    .history-top {{ display: flex; justify-content: space-between; gap: 12px; font-size: 13px; color: var(--muted); margin-bottom: 8px; }}
    ul {{ margin: 0; padding-left: 18px; }} li {{ margin-bottom: 8px; line-height: 1.5; }}
    .compare {{ display: grid; gap: 12px; }}
    .compare-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
    .export-form {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    .error {{ margin-top: 14px; padding: 14px 16px; border-radius: 16px; background: rgba(191,54,12,0.08); border: 1px solid rgba(191,54,12,0.16); color: #8e2b09; }}
    @media (max-width: 1080px) {{ .hero, .layout, .triples {{ grid-template-columns: 1fr; }} }}
    @media (max-width: 760px) {{ .grid, .checklist, .compare-row, .score-row {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <div class="page">
    <section class="hero">
      <div class="card">
        <div class="eyebrow">Free LinkedIn Master Review</div>
        <h1>Review LinkedIn like a serious career tool, without any paid API.</h1>
        <p class="subtle">Import a profile URL or PDF, add a resume and job description, then get ATS gaps, job-fit scoring, rewrite options, seniority detection, resume-vs-LinkedIn consistency, and exportable reports.</p>
      </div>
      <div class="card">
        <div class="pill">Offline-first</div>
        <h2 style="margin-top: 14px;">What this build does</h2>
        <p class="subtle">Job match, ATS gap analysis, headline options, about versions, experience rewrites, resume consistency checks, completeness meter, export, and saved local history.</p>
        <p class="subtle">Database: <code>{html.escape(str(self.config.db_path))}</code></p>
      </div>
    </section>
    <section class="layout">
      <div class="card">
        <h2>Input</h2>
        <p class="subtle">Use manual text, URL import, PDF import, or a mix of all three.</p>
        <form method="post" action="/review" enctype="multipart/form-data">
          {self._render_form(profile)}
          {f'<div class="error">{html.escape(error)}</div>' if error else ''}
        </form>
      </div>
      <div class="stack">
        {self._render_results(profile, review)}
        <div class="card">
          <h2>Saved Projects</h2>
          <p class="subtle">Recent locally saved reviews are kept on your machine only.</p>
          <div class="history">{self._render_history(history)}</div>
        </div>
      </div>
    </section>
  </div>
</body>
</html>"""

    def _render_form(self, profile: ProfileData) -> str:
        values = profile.to_dict()
        input_rows = []
        for name, label, placeholder in INPUT_FIELDS:
            input_rows.append(
                f'<div class="field"><label for="{name}">{html.escape(label)}</label>'
                f'<input id="{name}" name="{name}" value="{html.escape(str(values.get(name, "")))}" placeholder="{html.escape(placeholder)}" /></div>'
            )
        textarea_rows = []
        for name, label, placeholder, rows in TEXTAREAS:
            textarea_rows.append(
                f'<div class="field wide"><label for="{name}">{html.escape(label)}</label>'
                f'<textarea id="{name}" name="{name}" rows="{rows}" placeholder="{html.escape(placeholder)}">{html.escape(str(values.get(name, "")))}</textarea></div>'
            )
        checks = []
        for name, label in CHECKBOX_LABELS.items():
            checked = "checked" if values.get(name) else ""
            checks.append(
                f'<label class="check-item"><input type="checkbox" name="{name}" value="1" {checked} /> <span>{html.escape(label)}</span></label>'
            )
        return f"""
        <div class="box" style="margin-bottom: 16px;">
          <h3>Quick Import</h3>
          <p class="subtle">Public profile URL import is best-effort. PDF export is the most reliable path.</p>
          <div class="grid">
            {''.join(input_rows)}
            <div class="field wide"><label for="profile_pdf">Profile PDF</label><input id="profile_pdf" name="profile_pdf" type="file" accept=".pdf,application/pdf" /></div>
            <div class="field wide"><label for="resume_pdf">Resume PDF</label><input id="resume_pdf" name="resume_pdf" type="file" accept=".pdf,application/pdf" /></div>
          </div>
          <div class="actions">
            <button type="submit" name="action" value="import_url_review">Import URL + Review</button>
            <button type="submit" name="action" value="import_profile_pdf_review">Import Profile PDF + Review</button>
            <button type="submit" name="action" value="manual_review">Run Free Master Review</button>
          </div>
        </div>
        <div class="grid">{''.join(textarea_rows)}</div>
        <div class="box" style="margin-top: 16px;">
          <h3>Profile Completeness Checklist</h3>
          <div class="checklist">{''.join(checks)}</div>
        </div>
        """

    def _render_results(self, profile: ProfileData, review: HeuristicReview | None) -> str:
        if not review:
            return """
            <div class="card">
              <h2>What You Get</h2>
              <p class="subtle">Run a review to unlock ATS keyword gaps, job-description match, resume-vs-LinkedIn consistency, multiple rewrite versions, before-vs-after compare, export, and local project history.</p>
            </div>
            """
        return (
            self._render_score_card(review)
            + self._render_fit_card(review)
            + self._render_rewrite_card(review)
            + self._render_compare_card(review)
            + self._render_export_card(profile, review)
        )

    def _render_score_card(self, review: HeuristicReview) -> str:
        score_rows = "".join(
            f'<div class="score-row"><strong>{html.escape(label)}</strong><div class="track"><span style="width: {value}%;"></span></div><span>{value}/100</span></div>'
            for label, value in review.section_scores.items()
        )
        checklist = self._render_list([
            f"{label}: {'Done' if done else 'Missing'}" for label, done in review.completeness_checklist.items()
        ])
        tips = self._render_list(review.industry_tips)
        return f"""
        <div class="card">
          <h2>Master Score</h2>
          <div class="pill">{html.escape(review.mode)}</div>
          <h1 style="font-size: 3rem; margin-top: 14px;">{review.overall_score}<span style="font-size: 1.2rem;">/100</span></h1>
          <p class="subtle">Seniority: {html.escape(review.seniority_level)}. Industry focus: {html.escape(review.industry_focus)}.</p>
          <p class="subtle">{html.escape(review.seniority_summary)}</p>
          <div class="triples" style="margin-top: 14px;">
            <div class="box"><h3>Completeness</h3><p>{review.completeness_meter}/100</p></div>
            <div class="box"><h3>Job Match</h3><p>{review.job_match_score}/100</p></div>
            <div class="box"><h3>Resume Match</h3><p>{review.resume_match_score}/100</p></div>
          </div>
          <div class="score-grid">{score_rows}</div>
          <div class="box" style="margin-top: 14px;"><h3>Completeness Checklist</h3>{checklist}</div>
          <div class="box" style="margin-top: 14px;"><h3>Industry Tips</h3>{tips}</div>
        </div>
        """

    def _render_fit_card(self, review: HeuristicReview) -> str:
        return f"""
        <div class="card">
          <h2>Fit Analysis</h2>
          <div class="box"><h3>Job Description Match</h3><p>{html.escape(review.job_match_summary)}</p><h3>Matching Keywords</h3>{self._render_list(review.matching_keywords or ['Add a job description to see matches.'])}<h3>ATS Keyword Gap</h3>{self._render_list(review.missing_keywords or ['No major ATS gaps detected.'])}</div>
          <div class="box" style="margin-top: 14px;"><h3>Resume vs LinkedIn</h3><h3>Strengths</h3>{self._render_list(review.resume_strengths or ['Upload or paste resume text to compare.'])}<h3>Gaps</h3>{self._render_list(review.resume_gaps or ['No resume gaps detected.'])}<h3>Consistency Alerts</h3>{self._render_list(review.consistency_alerts or ['No major consistency alerts.'])}</div>
          <div class="box" style="margin-top: 14px;"><h3>What Works</h3>{self._render_list(review.strengths)}<h3>What Hurts The Profile</h3>{self._render_list(review.issues)}<h3>30-Day Improvement Plan</h3>{self._render_list(review.next_steps)}</div>
        </div>
        """

    def _render_rewrite_card(self, review: HeuristicReview) -> str:
        headline_options = "".join(
            f'<div class="box"><h3>{html.escape(label)}</h3><p>{html.escape(text)}</p></div>'
            for label, text in review.headline_options.items()
        )
        about_options = "".join(
            f'<div class="box"><h3>{html.escape(label)} About</h3><p>{html.escape(text)}</p></div>'
            for label, text in review.about_versions.items()
        )
        experience_boxes = "".join(
            f'<div class="box"><h3>{html.escape(label)} Bullets</h3>{self._render_list(items)}</div>'
            for label, items in review.experience_style_rewrites.items()
        )
        return f"""
        <div class="card">
          <h2>Rewrite Studio</h2>
          <div class="triples">{headline_options}</div>
          <div class="triples" style="margin-top: 14px;">{about_options}</div>
          <div class="triples" style="margin-top: 14px;">{experience_boxes}</div>
          <div class="box" style="margin-top: 14px;"><h3>Recommended Skills To Add</h3>{self._render_list(review.skill_recommendations or ['No extra skill suggestions right now.'])}</div>
        </div>
        """

    def _render_compare_card(self, review: HeuristicReview) -> str:
        rows = []
        for label, values in review.before_after.items():
            rows.append(
                f'<div class="compare-row"><div class="box"><h3>{html.escape(label)} Before</h3><p>{html.escape(values["before"])}</p></div><div class="box"><h3>{html.escape(label)} After</h3><p>{html.escape(values["after"])}</p></div></div>'
            )
        return f'<div class="card"><h2>Before vs After</h2><div class="compare">{"".join(rows)}</div></div>'

    def _render_export_card(self, profile: ProfileData, review: HeuristicReview) -> str:
        hidden_fields = _render_hidden_fields(profile)
        return f"""
        <div class="card">
          <h2>Export</h2>
          <p class="subtle">TXT, HTML, and JSON work out of the box. DOCX and PDF also work using free packages from <code>requirements.txt</code>.</p>
          <form method="post" action="/export" class="export-form">
            {hidden_fields}
            <button type="submit" name="format" value="txt">Export TXT</button>
            <button type="submit" name="format" value="html">Export HTML</button>
            <button type="submit" name="format" value="json">Export JSON</button>
            <button type="submit" name="format" value="docx" class="ghost">Export DOCX</button>
            <button type="submit" name="format" value="pdf" class="ghost">Export PDF</button>
          </form>
        </div>
        """

    def _render_history(self, history: list[dict[str, str | int]]) -> str:
        if not history:
            return '<p class="subtle">No saved reviews yet.</p>'
        parts = []
        for item in history:
            title = item["project_name"] or item["full_name"] or item["target_role"] or item["current_role"] or "Untitled project"
            subtitle = item["headline"] or "No headline saved"
            parts.append(
                f'<div class="history-item"><div class="history-top"><span>{html.escape(str(item["created_at"]))}</span><strong>{item["overall_score"]}/100</strong></div><p><strong>{html.escape(str(title))}</strong></p><p class="subtle">{html.escape(str(item["mode"]))}</p><p class="subtle">{html.escape(str(subtitle))}</p></div>'
            )
        return "".join(parts)

    def _render_list(self, items: list[str]) -> str:
        return "<ul>" + "".join(f"<li>{html.escape(item)}</li>" for item in items if item) + "</ul>"


def _render_hidden_fields(profile: ProfileData) -> str:
    hidden = []
    for key, value in profile.to_dict().items():
        if key in CHECKBOX_FIELDS:
            hidden.append(f'<input type="hidden" name="{key}" value="{1 if value else 0}" />')
        else:
            encoded = html.escape(str(value)).replace("\n", "&#10;")
            hidden.append(f'<input type="hidden" name="{key}" value="{encoded}" />')
    hidden.append('<input type="hidden" name="action" value="manual_review" />')
    return "".join(hidden)


def _parse_request_data(environ) -> tuple[dict[str, str], dict[str, dict[str, str | bytes]]]:
    try:
        content_length = int(environ.get("CONTENT_LENGTH") or "0")
    except ValueError:
        content_length = 0
    body = environ["wsgi.input"].read(content_length)
    content_type = environ.get("CONTENT_TYPE", "")
    if content_type.startswith("multipart/form-data"):
        return _parse_multipart_form(body, content_type)
    decoded = body.decode("utf-8", errors="replace")
    parsed = parse_qs(decoded, keep_blank_values=True)
    return ({key: values[0] for key, values in parsed.items()}, {})


def _parse_multipart_form(body: bytes, content_type: str) -> tuple[dict[str, str], dict[str, dict[str, str | bytes]]]:
    message = BytesParser(policy=default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + body
    )
    fields: dict[str, str] = {}
    files: dict[str, dict[str, str | bytes]] = {}
    for part in message.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename:
            files[name] = {"filename": filename, "content": payload, "content_type": part.get_content_type()}
            continue
        charset = part.get_content_charset() or "utf-8"
        fields[name] = payload.decode(charset, errors="replace")
    return fields, files


def create_app(config: AppConfig) -> LinkedInReviewWebApp:
    return LinkedInReviewWebApp(config)


def run_dev_server(config: AppConfig) -> None:
    app = create_app(config)
    with make_server(config.host, config.port, app) as server:
        print(f"LinkedIn Master Review Tool running at http://{config.host}:{config.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")
