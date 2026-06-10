from __future__ import annotations

import html
import re
from email.parser import BytesParser
from email.policy import default
from typing import Iterable
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server

from linkedin_review.config import AppConfig
from linkedin_review.importers import (
    ImportErrorMessage,
    import_profile_from_pdf,
    import_profile_from_url,
    merge_profile_data,
)
from linkedin_review.models import ProfileData
from linkedin_review.openai_client import OpenAIReviewClient, ReviewAPIError
from linkedin_review.review_engine import HeuristicReview, build_heuristic_review
from linkedin_review.storage import ReviewStore

IMPORT_FIELDS = [
    ("source_url", "LinkedIn/Profile URL", "Paste a public LinkedIn profile link or another profile page URL"),
]

FORM_FIELDS = [
    ("full_name", "Full Name", "e.g. Priya Sharma"),
    ("current_role", "Current Role", "e.g. Business Analyst"),
    ("target_role", "Target Role", "e.g. Product Manager"),
    ("industry", "Industry", "e.g. SaaS, Fintech, Healthcare"),
    ("location", "Location", "e.g. Bengaluru, India"),
    ("headline", "LinkedIn Headline", "Paste your current headline"),
    ("about", "About Section", "Paste your LinkedIn about section"),
    ("experience", "Experience", "Paste your latest experience bullets or role summary"),
    ("skills", "Skills", "Comma-separated skills"),
    ("accomplishments", "Accomplishments", "Wins, metrics, awards, promotions"),
    ("goals", "Career Goals", "What kind of opportunities are you targeting next?"),
]


class LinkedInReviewWebApp:
    def __init__(self, config: AppConfig):
        self.config = config
        self.store = ReviewStore(config.db_path)
        self.ai_client = OpenAIReviewClient(config) if config.openai_api_key else None

    def __call__(self, environ, start_response):
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "/")

        if method == "GET" and path == "/":
            return self._respond(start_response, self._render_page())
        if method == "POST" and path == "/review":
            return self._handle_review(environ, start_response)
        return self._respond(start_response, self._render_page(error="Page not found."), "404 Not Found")

    def _handle_review(self, environ, start_response):
        fields, files = _parse_request_data(environ)
        action = fields.get("action", "manual_review")
        profile_keys = ["source_url", "source_text", *[name for name, *_ in FORM_FIELDS]]
        manual_profile = ProfileData(
            **{name: fields.get(name, "") for name in profile_keys}
        ).normalized()
        profile = manual_profile

        if profile.is_empty():
            import_error = "Paste at least one section before running a review."
            if action == "import_pdf_review":
                import_error = "Upload a PDF before using the PDF review option."
            elif action == "import_url_review":
                import_error = "Paste a public profile URL before using the URL review option."
            return self._respond(
                start_response,
                self._render_page(profile=profile, error=import_error),
                "400 Bad Request",
            )

        error_message = ""
        if action == "import_pdf_review":
            try:
                uploaded = files.get("profile_pdf")
                if not uploaded:
                    raise ImportErrorMessage("Upload a PDF before using the PDF review option.")
                profile = merge_profile_data(
                    import_profile_from_pdf(uploaded["content"], uploaded["filename"]),
                    manual_profile,
                )
            except ImportErrorMessage as exc:
                return self._respond(
                    start_response,
                    self._render_page(profile=manual_profile, error=str(exc)),
                    "400 Bad Request",
                )
        elif action == "import_url_review":
            try:
                profile = merge_profile_data(import_profile_from_url(manual_profile.source_url), manual_profile)
            except ImportErrorMessage as exc:
                return self._respond(
                    start_response,
                    self._render_page(profile=manual_profile, error=str(exc)),
                    "400 Bad Request",
                )

        heuristic = build_heuristic_review(profile)
        review_markdown = heuristic.summary_markdown
        mode = heuristic.mode

        if self.ai_client:
            try:
                review_markdown = self.ai_client.generate_review(profile, heuristic)
                mode = "AI + heuristic"
            except ReviewAPIError as exc:
                error_message = str(exc)

        self.store.save_review(profile, heuristic, review_markdown, mode)
        return self._respond(
            start_response,
            self._render_page(
                profile=profile,
                heuristic=heuristic,
                review_markdown=review_markdown,
                mode=mode,
                error=error_message,
            ),
        )

    def _render_import_tools(self, profile: ProfileData) -> str:
        url_value = html.escape(profile.source_url)
        return f"""
        <div class="box" style="margin-bottom: 16px;">
          <h3>Auto Import</h3>
          <p class="subtle">Use a public profile URL or upload a LinkedIn PDF export. PDF import is the most reliable option.</p>
          <div class="field wide" style="margin-bottom: 12px;">
            <label for="source_url">LinkedIn/Profile URL</label>
            <input id="source_url" name="source_url" value="{url_value}" placeholder="Paste a public LinkedIn profile link" />
          </div>
          <div class="field wide">
            <label for="profile_pdf">Profile PDF</label>
            <input id="profile_pdf" name="profile_pdf" type="file" accept=".pdf,application/pdf" />
          </div>
          <div class="actions">
            <button type="submit" name="action" value="import_url_review">Import URL + Review</button>
            <button type="submit" name="action" value="import_pdf_review">Import PDF + Review</button>
            <button type="submit" name="action" value="manual_review">Review Current Text</button>
          </div>
        </div>
        """

    def _respond(self, start_response, page: str, status: str = "200 OK"):
        body = page.encode("utf-8")
        start_response(
            status,
            [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body)))],
        )
        return [body]

    def _render_page(
        self,
        profile: ProfileData | None = None,
        heuristic: HeuristicReview | None = None,
        review_markdown: str = "",
        mode: str = "Heuristic only",
        error: str = "",
    ) -> str:
        profile = profile or ProfileData()
        history = self.store.list_recent_reviews()
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>LinkedIn Profile Review AI</title>
  <style>
    :root {{
      --bg: #f6efe7;
      --panel: rgba(255, 252, 247, 0.94);
      --line: rgba(20, 43, 52, 0.12);
      --ink: #19323c;
      --muted: #60717b;
      --accent: #0c7a74;
      --accent-soft: #d9f1ee;
      --warm: #cf6e3d;
      --shadow: 0 24px 56px rgba(17, 36, 43, 0.12);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--ink);
      font-family: "Trebuchet MS", Verdana, sans-serif;
      background:
        radial-gradient(circle at top left, rgba(207, 110, 61, 0.18), transparent 28%),
        radial-gradient(circle at top right, rgba(12, 122, 116, 0.18), transparent 26%),
        linear-gradient(160deg, #f6eadb 0%, #f7f1ea 48%, #ecf5f2 100%);
    }}
    h1, h2, h3 {{
      margin: 0 0 12px;
      line-height: 1.1;
      font-family: Georgia, "Times New Roman", serif;
    }}
    p {{ line-height: 1.6; margin: 0 0 12px; }}
    .page {{ max-width: 1340px; margin: 0 auto; padding: 28px 18px 36px; }}
    .hero, .layout {{ display: grid; gap: 18px; }}
    .hero {{ grid-template-columns: 1.35fr 0.65fr; margin-bottom: 18px; }}
    .layout {{ grid-template-columns: 1.05fr 0.95fr; align-items: start; }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 24px;
      box-shadow: var(--shadow);
      padding: 22px;
      backdrop-filter: blur(10px);
    }}
    .eyebrow, .pill {{
      display: inline-flex;
      align-items: center;
      padding: 8px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 700;
    }}
    .eyebrow {{ background: var(--accent-soft); color: var(--accent); text-transform: uppercase; letter-spacing: 0.05em; }}
    .pill {{ background: rgba(207, 110, 61, 0.12); color: var(--warm); }}
    .subtle {{ color: var(--muted); }}
    .form-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
    .field {{ display: flex; flex-direction: column; gap: 8px; }}
    .wide {{ grid-column: 1 / -1; }}
    label {{ font-size: 14px; font-weight: 700; }}
    input, textarea {{
      width: 100%;
      border: 1px solid rgba(20, 43, 52, 0.18);
      border-radius: 16px;
      padding: 14px 15px;
      background: rgba(255, 255, 255, 0.78);
      color: var(--ink);
      font: inherit;
      resize: vertical;
    }}
    textarea {{ min-height: 110px; }}
    .actions {{ display: flex; gap: 12px; align-items: center; margin-top: 18px; flex-wrap: wrap; }}
    button {{
      border: 0;
      border-radius: 999px;
      padding: 14px 22px;
      background: linear-gradient(135deg, var(--accent), #146a8f);
      color: white;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
    }}
    .error {{
      margin-top: 14px;
      padding: 14px 16px;
      border-radius: 16px;
      background: rgba(191, 54, 12, 0.08);
      border: 1px solid rgba(191, 54, 12, 0.16);
      color: #8e2b09;
    }}
    .stack {{ display: grid; gap: 16px; }}
    .box {{
      padding: 18px;
      border-radius: 18px;
      background: rgba(255, 255, 255, 0.68);
      border: 1px solid rgba(20, 43, 52, 0.1);
    }}
    .score-grid {{ display: grid; gap: 10px; margin-top: 16px; }}
    .score-row {{ display: grid; grid-template-columns: 128px 1fr 62px; gap: 12px; align-items: center; font-size: 14px; }}
    .track {{ height: 12px; background: rgba(20, 43, 52, 0.08); border-radius: 999px; overflow: hidden; }}
    .track span {{ display: block; height: 100%; background: linear-gradient(90deg, var(--warm), var(--accent)); }}
    ul {{ margin: 0; padding-left: 18px; }}
    li {{ margin-bottom: 8px; line-height: 1.5; }}
    .history {{ display: grid; gap: 12px; }}
    .history-item {{
      padding: 14px;
      border-radius: 16px;
      background: rgba(255, 255, 255, 0.72);
      border: 1px solid rgba(20, 43, 52, 0.1);
    }}
    .history-top {{ display: flex; justify-content: space-between; gap: 12px; font-size: 13px; color: var(--muted); margin-bottom: 8px; }}
    .markdown h2 {{ margin-top: 16px; font-size: 1.15rem; }}
    .markdown h3 {{ margin-top: 14px; font-size: 1rem; }}
    .empty {{ color: var(--muted); font-style: italic; }}
    code {{ font-size: 0.95em; }}
    @media (max-width: 1024px) {{
      .hero, .layout {{ grid-template-columns: 1fr; }}
    }}
    @media (max-width: 720px) {{
      .form-grid {{ grid-template-columns: 1fr; }}
      .score-row {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <section class="hero">
      <div class="card">
        <div class="eyebrow">LinkedIn Profile Review AI</div>
        <h1>Turn a rough LinkedIn profile into a sharper recruiter-ready version.</h1>
        <p class="subtle">Import a profile from a public URL or PDF, or paste profile text manually. The app scores the major sections, rewrites weak copy, and stores recent reviews locally.</p>
      </div>
      <div class="card">
        <div class="pill">{html.escape('AI enabled' if self.ai_client else 'Heuristic mode')}</div>
        <h2 style="margin-top: 14px;">Review mode</h2>
        <p class="subtle">{html.escape('AI feedback uses the OpenAI Responses API.' if self.ai_client else 'No API key detected. The built-in reviewer is active.')}</p>
        <p class="subtle">Database: <code>{html.escape(str(self.config.db_path))}</code></p>
      </div>
    </section>
    <section class="layout">
      <div class="card">
        <h2>Profile Input</h2>
        <p class="subtle">You can review manually entered text, a PDF export, or a public profile URL.</p>
        <form method="post" action="/review" enctype="multipart/form-data">
          {self._render_import_tools(profile)}
          <div class="form-grid">{self._render_fields(profile)}</div>
          <div class="actions"><span class="pill">{html.escape(mode)}</span></div>
          {f'<div class="error">{html.escape(error)}</div>' if error else ''}
        </form>
      </div>
      <div class="stack">
        {self._render_results(heuristic, review_markdown, mode)}
        <div class="card">
          <h2>Recent Reviews</h2>
          <p class="subtle">The latest entries are stored locally so you can compare iterations.</p>
          <div class="history">{self._render_history(history)}</div>
        </div>
      </div>
    </section>
  </div>
</body>
</html>"""

    def _render_fields(self, profile: ProfileData) -> str:
        values = profile.to_dict()
        large = {"headline", "about", "experience", "skills", "accomplishments", "goals"}
        parts = []
        for name, label, placeholder in FORM_FIELDS:
            value = html.escape(values.get(name, ""))
            css = "field wide" if name in large else "field"
            if name in large:
                rows = "4" if name in {"headline", "skills"} else "7"
                control = f'<textarea id="{name}" name="{name}" rows="{rows}" placeholder="{html.escape(placeholder)}">{value}</textarea>'
            else:
                control = f'<input id="{name}" name="{name}" value="{value}" placeholder="{html.escape(placeholder)}" />'
            parts.append(f'<div class="{css}"><label for="{name}">{html.escape(label)}</label>{control}</div>')
        return "".join(parts)

    def _render_results(self, heuristic: HeuristicReview | None, review_markdown: str, mode: str) -> str:
        if not heuristic:
            return """
            <div class="card">
              <h2>What You’ll Get</h2>
              <p class="subtle">Run a review to see scores, strengths, gaps, rewritten profile copy, and a recent-history timeline.</p>
            </div>
            """

        return f"""
        <div class="card">
          <h2>Profile Score</h2>
          <p class="subtle">Overall readiness based on completeness, positioning, proof, and discoverability.</p>
          <div class="pill">{html.escape(mode)}</div>
          <h1 style="font-size: 3.1rem; margin-top: 14px;">{heuristic.overall_score}<span style="font-size: 1.2rem;">/100</span></h1>
          <div class="score-grid">{self._render_scores(heuristic.section_scores)}</div>
        </div>
        <div class="card">
          <h2>Actionable Suggestions</h2>
          <div class="box"><h3>Strengths</h3>{self._render_list(heuristic.strengths)}</div>
          <div class="box" style="margin-top: 14px;"><h3>Gaps</h3>{self._render_list(heuristic.issues)}</div>
          <div class="box" style="margin-top: 14px;"><h3>Rewritten Headline</h3><p>{html.escape(heuristic.rewritten_headline)}</p></div>
          <div class="box" style="margin-top: 14px;"><h3>Rewritten About</h3><p>{html.escape(heuristic.rewritten_about)}</p></div>
          <div class="box" style="margin-top: 14px;"><h3>Experience Bullet Rewrites</h3>{self._render_list(heuristic.experience_rewrites)}</div>
          <div class="box" style="margin-top: 14px;"><h3>Skills To Add</h3>{self._render_list(heuristic.skill_recommendations)}</div>
          <div class="box" style="margin-top: 14px;"><h3>Next Steps</h3>{self._render_list(heuristic.next_steps)}</div>
        </div>
        <div class="card markdown">
          <h2>AI Review</h2>
          <p class="subtle">If AI is unavailable, this panel shows the built-in review summary instead.</p>
          <div class="box">{markdown_to_html(review_markdown)}</div>
        </div>
        """

    def _render_scores(self, scores: dict[str, int]) -> str:
        rows = []
        for label, value in scores.items():
            rows.append(
                f'<div class="score-row"><strong>{html.escape(label)}</strong><div class="track"><span style="width: {value}%;"></span></div><span>{value}/100</span></div>'
            )
        return "".join(rows)

    def _render_list(self, items: Iterable[str]) -> str:
        return "<ul>" + "".join(f"<li>{html.escape(item)}</li>" for item in items) + "</ul>"

    def _render_history(self, history: list[dict[str, str | int]]) -> str:
        if not history:
            return '<p class="empty">No reviews yet. Your latest review will appear here.</p>'
        parts = []
        for item in history:
            title = item["full_name"] or item["target_role"] or item["current_role"] or "Unnamed profile"
            subtitle = item["headline"] or "No headline saved"
            parts.append(
                f'<div class="history-item"><div class="history-top"><span>{html.escape(str(item["created_at"]))}</span><strong>{item["overall_score"]}/100</strong></div><p><strong>{html.escape(str(title))}</strong></p><p class="subtle">{html.escape(str(item["mode"]))}</p><p class="subtle">{html.escape(str(subtitle))}</p></div>'
            )
        return "".join(parts)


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


def _parse_multipart_form(
    body: bytes,
    content_type: str,
) -> tuple[dict[str, str], dict[str, dict[str, str | bytes]]]:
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
            files[name] = {
                "filename": filename,
                "content": payload,
                "content_type": part.get_content_type(),
            }
            continue

        charset = part.get_content_charset() or "utf-8"
        fields[name] = payload.decode(charset, errors="replace")

    return fields, files


def markdown_to_html(markdown_text: str) -> str:
    lines = markdown_text.splitlines()
    parts: list[str] = []
    in_list = False
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            if in_list:
                parts.append("</ul>")
                in_list = False
            continue
        if line.startswith("## "):
            if in_list:
                parts.append("</ul>")
                in_list = False
            parts.append(f"<h2>{_inline_format(line[3:])}</h2>")
            continue
        if line.startswith("### "):
            if in_list:
                parts.append("</ul>")
                in_list = False
            parts.append(f"<h3>{_inline_format(line[4:])}</h3>")
            continue
        if re.match(r"^[-*]\s+", line) or re.match(r"^\d+\.\s+", line):
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{_inline_format(re.sub(r'^([-*]|\\d+\\.)\\s+', '', line))}</li>")
            continue
        if in_list:
            parts.append("</ul>")
            in_list = False
        parts.append(f"<p>{_inline_format(line)}</p>")
    if in_list:
        parts.append("</ul>")
    return "".join(parts)


def _inline_format(text: str) -> str:
    escaped = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)


def create_app(config: AppConfig) -> LinkedInReviewWebApp:
    return LinkedInReviewWebApp(config)


def run_dev_server(config: AppConfig) -> None:
    app = create_app(config)
    with make_server(config.host, config.port, app) as server:
        print(f"LinkedIn Profile Review AI running at http://{config.host}:{config.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")
