from __future__ import annotations

import html
import json
import re
from dataclasses import asdict

from linkedin_review.models import ProfileData
from linkedin_review.review_engine import HeuristicReview


class ExportErrorMessage(RuntimeError):
    """Raised when a requested export format cannot be produced."""


def export_report(profile: ProfileData, review: HeuristicReview, format_name: str) -> tuple[str, str, bytes]:
    report_text = build_report_text(profile, review)
    base_name = _slugify(profile.project_name or profile.full_name or profile.target_role or "linkedin-review-report")

    if format_name == "txt":
        return "text/plain; charset=utf-8", f"{base_name}.txt", report_text.encode("utf-8")
    if format_name == "html":
        return "text/html; charset=utf-8", f"{base_name}.html", build_report_html(profile, review).encode("utf-8")
    if format_name == "json":
        payload = {
            "profile": profile.to_dict(),
            "review": asdict(review),
        }
        return "application/json", f"{base_name}.json", json.dumps(payload, ensure_ascii=True, indent=2).encode("utf-8")
    if format_name == "docx":
        return export_docx(profile, review, base_name)
    if format_name == "pdf":
        return export_pdf(profile, review, base_name)
    raise ExportErrorMessage(f"Unsupported export format: {format_name}")


def build_report_text(profile: ProfileData, review: HeuristicReview) -> str:
    header = [
        "LinkedIn Master Review Report",
        "",
        f"Project: {profile.project_name or 'Untitled'}",
        f"Name: {profile.full_name or 'Not provided'}",
        f"Current role: {profile.current_role or 'Not provided'}",
        f"Target role: {profile.target_role or 'Not provided'}",
        f"Industry focus: {review.industry_focus}",
        f"Seniority: {review.seniority_level}",
        f"Overall score: {review.overall_score}/100",
        f"Completeness meter: {review.completeness_meter}/100",
        f"Job match score: {review.job_match_score}/100",
        f"Resume match score: {review.resume_match_score}/100",
        "",
    ]
    return "\n".join(header) + review.summary_markdown


def build_report_html(profile: ProfileData, review: HeuristicReview) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>LinkedIn Review Report</title>
  <style>
    body {{
      margin: 0;
      padding: 32px;
      font-family: Georgia, 'Times New Roman', serif;
      color: #1d2d35;
      background: #fbf8f3;
    }}
    .sheet {{
      max-width: 900px;
      margin: 0 auto;
      background: white;
      border: 1px solid #d8d8d8;
      border-radius: 16px;
      padding: 28px;
    }}
    h1, h2, h3 {{ line-height: 1.2; }}
    p, li {{ line-height: 1.6; }}
    code {{ background: #f1f4f6; padding: 2px 6px; border-radius: 6px; }}
  </style>
</head>
<body>
  <div class="sheet">
    <h1>LinkedIn Master Review Report</h1>
    <p><strong>Project:</strong> {html.escape(profile.project_name or 'Untitled')}</p>
    <p><strong>Name:</strong> {html.escape(profile.full_name or 'Not provided')}</p>
    <p><strong>Current role:</strong> {html.escape(profile.current_role or 'Not provided')}</p>
    <p><strong>Target role:</strong> {html.escape(profile.target_role or 'Not provided')}</p>
    {markdown_to_html(review.summary_markdown)}
  </div>
</body>
</html>"""


def export_docx(profile: ProfileData, review: HeuristicReview, base_name: str) -> tuple[str, str, bytes]:
    try:
        from docx import Document
    except ImportError as exc:
        raise ExportErrorMessage("DOCX export needs the free package `python-docx`. Run `pip install -r requirements.txt`.") from exc

    document = Document()
    document.add_heading("LinkedIn Master Review Report", 0)
    document.add_paragraph(f"Project: {profile.project_name or 'Untitled'}")
    document.add_paragraph(f"Name: {profile.full_name or 'Not provided'}")
    document.add_paragraph(f"Current role: {profile.current_role or 'Not provided'}")
    document.add_paragraph(f"Target role: {profile.target_role or 'Not provided'}")
    for line in build_report_text(profile, review).splitlines():
        if line.startswith("## "):
            document.add_heading(line[3:], level=1)
        elif line.startswith("### "):
            document.add_heading(line[4:], level=2)
        elif line.startswith("- "):
            document.add_paragraph(line[2:], style="List Bullet")
        elif line:
            document.add_paragraph(line)
    from io import BytesIO

    buffer = BytesIO()
    document.save(buffer)
    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"{base_name}.docx", buffer.getvalue()


def export_pdf(profile: ProfileData, review: HeuristicReview, base_name: str) -> tuple[str, str, bytes]:
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
    except ImportError as exc:
        raise ExportErrorMessage("PDF export needs the free package `reportlab`. Run `pip install -r requirements.txt`.") from exc

    from io import BytesIO

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 40
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(40, y, "LinkedIn Master Review Report")
    y -= 24
    pdf.setFont("Helvetica", 10)
    for line in build_report_text(profile, review).splitlines():
        if y < 50:
            pdf.showPage()
            pdf.setFont("Helvetica", 10)
            y = height - 40
        pdf.drawString(40, y, line[:110])
        y -= 14
    pdf.save()
    return "application/pdf", f"{base_name}.pdf", buffer.getvalue()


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
            parts.append(f"<h2>{_inline(line[3:])}</h2>")
            continue
        if line.startswith("### "):
            if in_list:
                parts.append("</ul>")
                in_list = False
            parts.append(f"<h3>{_inline(line[4:])}</h3>")
            continue
        if re.match(r"^[-*]\s+", line):
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{_inline(line[2:])}</li>")
            continue
        if in_list:
            parts.append("</ul>")
            in_list = False
        parts.append(f"<p>{_inline(line)}</p>")
    if in_list:
        parts.append("</ul>")
    return "".join(parts)


def _slugify(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "-", value.strip().lower()).strip("-")
    return clean or "linkedin-review-report"


def _inline(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text))
