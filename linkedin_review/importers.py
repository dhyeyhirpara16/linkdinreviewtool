from __future__ import annotations

import html
import io
import re
from html.parser import HTMLParser
from urllib import error, parse, request

from linkedin_review.models import ProfileData

SECTION_ALIASES = {
    "about": {"about", "summary"},
    "experience": {"experience", "work experience", "professional experience"},
    "skills": {"skills", "top skills", "core skills"},
    "accomplishments": {
        "accomplishments",
        "achievements",
        "awards",
        "certifications",
        "featured",
        "honors",
        "projects",
    },
}

KNOWN_HEADINGS = {alias: key for key, aliases in SECTION_ALIASES.items() for alias in aliases}
IGNORED_LINES = {
    "sign in",
    "join now",
    "linkedin",
    "message",
    "follow",
    "connect",
    "more",
    "see more",
    "see less",
}


class ImportErrorMessage(RuntimeError):
    """Raised when importing a PDF or URL fails."""


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        cleaned = re.sub(r"\s+", " ", data).strip()
        if cleaned:
            self._parts.append(cleaned)

    def text(self) -> str:
        return "\n".join(self._parts)


def import_profile_from_pdf(file_bytes: bytes, filename: str = "") -> ProfileData:
    text = extract_text_from_pdf(file_bytes, filename or "profile PDF")
    return extract_profile_from_text(text, source_label=filename or "Uploaded PDF")


def import_resume_text_from_pdf(file_bytes: bytes, filename: str = "") -> str:
    return extract_text_from_pdf(file_bytes, filename or "resume PDF")


def import_profile_from_url(url: str) -> ProfileData:
    candidate = url.strip()
    if not candidate:
        raise ImportErrorMessage("Paste a public profile URL before using the URL import option.")

    parsed = parse.urlparse(candidate)
    if parsed.scheme not in {"http", "https"}:
        raise ImportErrorMessage("Use a full URL starting with http:// or https://.")

    req = request.Request(
        candidate,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
            )
        },
    )

    try:
        with request.urlopen(req, timeout=20) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            html_text = response.read().decode(charset, errors="replace")
    except error.HTTPError as exc:
        raise ImportErrorMessage(f"Could not fetch the URL. The server returned HTTP {exc.code}.") from exc
    except error.URLError as exc:
        raise ImportErrorMessage(f"Could not fetch the URL: {exc.reason}") from exc

    parser = _VisibleTextParser()
    parser.feed(html_text)
    text = parser.text()
    if not text.strip():
        raise ImportErrorMessage("The page loaded, but no readable profile text was found.")

    profile = extract_profile_from_text(text, source_label=candidate)
    profile.source_url = candidate
    return profile


def merge_profile_data(primary: ProfileData, override: ProfileData) -> ProfileData:
    merged = primary.to_dict()
    for key, value in override.to_dict().items():
        if isinstance(value, bool):
            if value:
                merged[key] = value
            continue
        if value.strip():
            merged[key] = value
    return ProfileData(**merged).normalized()


def extract_profile_from_text(text: str, source_label: str = "") -> ProfileData:
    normalized = _normalize_text(text)
    lines = normalized.splitlines()
    sections = _extract_sections(lines)
    name, headline, location = _extract_identity(lines)
    current_role = _extract_current_role(headline, sections["experience"])
    target_role = _extract_target_role(normalized, headline, current_role)
    skills = _extract_skills(sections["skills"], normalized)
    accomplishments = sections["accomplishments"] or _extract_metric_lines(lines)
    about = sections["about"] or _fallback_about(lines, headline, location)
    experience = sections["experience"] or _fallback_experience(lines)

    return ProfileData(
        full_name=name,
        current_role=current_role,
        target_role=target_role,
        location=location,
        source_text=normalized[:7000],
        source_url=source_label if source_label.startswith("http") else "",
        headline=headline,
        about=about,
        experience=experience,
        skills=skills,
        accomplishments=accomplishments,
        goals="",
    ).normalized()


def extract_text_from_pdf(file_bytes: bytes, filename: str = "") -> str:
    if not file_bytes:
        raise ImportErrorMessage("Upload a PDF file before using the PDF import option.")

    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ImportErrorMessage("PDF import needs the `pypdf` package. Run `pip install -r requirements.txt`.") from exc

    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:  # pragma: no cover - depends on file contents
        raise ImportErrorMessage(f"Could not read the PDF file {filename}.") from exc

    if not text.strip():
        raise ImportErrorMessage("The PDF was uploaded, but no readable text could be extracted from it.")
    return text


def _normalize_text(text: str) -> str:
    lines = []
    seen: set[str] = set()
    for raw_line in html.unescape(text).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = re.sub(r"\s+", " ", raw_line).strip()
        lowered = line.lower()
        if not line or lowered in IGNORED_LINES or len(line) > 240:
            continue
        if lowered not in seen:
            seen.add(lowered)
            lines.append(line)
    return "\n".join(lines)


def _extract_sections(lines: list[str]) -> dict[str, str]:
    sections = {key: [] for key in SECTION_ALIASES}
    active_section = None

    for line in lines:
        heading = KNOWN_HEADINGS.get(line.lower())
        if heading:
            active_section = heading
            continue
        if line.lower() in KNOWN_HEADINGS and active_section:
            active_section = KNOWN_HEADINGS[line.lower()]
            continue
        if active_section:
            if line.lower() in KNOWN_HEADINGS:
                active_section = KNOWN_HEADINGS[line.lower()]
            else:
                sections[active_section].append(line)

    return {key: "\n".join(value[:18]).strip() for key, value in sections.items()}


def _extract_identity(lines: list[str]) -> tuple[str, str, str]:
    name = ""
    headline = ""
    location = ""

    for index, line in enumerate(lines[:8]):
        if not name and _looks_like_name(line):
            name = line
            continue
        if name and not headline and line.lower() not in KNOWN_HEADINGS:
            headline = line
            continue
        if headline and not location and "," in line and len(line.split()) <= 6:
            location = line
            break
        if index == 0 and not headline:
            headline = line

    return name, headline, location


def _looks_like_name(line: str) -> bool:
    if any(char.isdigit() for char in line):
        return False
    words = line.split()
    return 1 < len(words) <= 5 and all(word[:1].isupper() for word in words if word[:1].isalpha())


def _extract_current_role(headline: str, experience: str) -> str:
    if headline:
        first_part = re.split(r"[|@-]", headline, maxsplit=1)[0].strip()
        if len(first_part.split()) <= 6:
            return first_part
    if experience:
        return experience.splitlines()[0][:80]
    return ""


def _extract_target_role(text: str, headline: str, current_role: str) -> str:
    combined = f"{headline}\n{text}"
    patterns = [
        r"aspiring ([A-Za-z /-]{3,40})",
        r"seeking ([A-Za-z /-]{3,40}) roles?",
        r"target(?:ing)? ([A-Za-z /-]{3,40}) roles?",
        r"transition(?:ing)? into ([A-Za-z /-]{3,40})",
    ]
    for pattern in patterns:
        match = re.search(pattern, combined, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip().title()
    return current_role


def _extract_skills(skills_section: str, text: str) -> str:
    if skills_section:
        return skills_section

    common_skills = [
        "Python",
        "SQL",
        "Analytics",
        "Stakeholder Management",
        "Product Management",
        "Project Management",
        "Communication",
        "Leadership",
        "Figma",
        "SEO",
        "Machine Learning",
        "Sales",
    ]
    found = [skill for skill in common_skills if re.search(rf"\b{re.escape(skill)}\b", text, flags=re.IGNORECASE)]
    return ", ".join(found[:8])


def _extract_metric_lines(lines: list[str]) -> str:
    hits = [line for line in lines if re.search(r"\d|%|\$", line)]
    return "\n".join(hits[:6]).strip()


def _fallback_about(lines: list[str], headline: str, location: str) -> str:
    remaining = [line for line in lines if line not in {headline, location}]
    return " ".join(remaining[2:6]).strip()


def _fallback_experience(lines: list[str]) -> str:
    candidates = [line for line in lines if len(line.split()) >= 5 and not _looks_like_name(line)]
    return "\n".join(candidates[4:10]).strip()
