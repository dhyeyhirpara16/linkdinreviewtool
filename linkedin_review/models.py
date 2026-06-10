from __future__ import annotations

from dataclasses import asdict, dataclass


CHECKBOX_FIELDS = {
    "has_profile_photo",
    "has_banner",
    "has_featured",
    "has_certifications",
    "has_custom_url",
    "has_creator_mode",
}


@dataclass(slots=True)
class ProfileData:
    project_name: str = ""
    full_name: str = ""
    current_role: str = ""
    target_role: str = ""
    industry: str = ""
    location: str = ""
    source_url: str = ""
    source_text: str = ""
    resume_text: str = ""
    job_description: str = ""
    headline: str = ""
    about: str = ""
    experience: str = ""
    skills: str = ""
    accomplishments: str = ""
    goals: str = ""
    has_profile_photo: bool = False
    has_banner: bool = False
    has_featured: bool = False
    has_certifications: bool = False
    has_custom_url: bool = False
    has_creator_mode: bool = False

    @classmethod
    def from_form(cls, fields: dict[str, str]) -> "ProfileData":
        values = {}
        for name in cls.__dataclass_fields__:
            if name in CHECKBOX_FIELDS:
                values[name] = fields.get(name, "").lower() in {"1", "true", "yes", "on"}
            else:
                values[name] = fields.get(name, "")
        return cls(**values).normalized()

    def normalized(self) -> "ProfileData":
        cleaned = {}
        for key, value in self.to_dict().items():
            cleaned[key] = _clean_text(value) if isinstance(value, str) else bool(value)
        return ProfileData(**cleaned)

    def to_dict(self) -> dict[str, str | bool]:
        return asdict(self)

    def is_empty(self) -> bool:
        core_fields = {
            "full_name",
            "current_role",
            "target_role",
            "industry",
            "location",
            "headline",
            "about",
            "experience",
            "skills",
            "accomplishments",
            "goals",
            "source_text",
        }
        for key, value in self.to_dict().items():
            if key in CHECKBOX_FIELDS or key not in core_fields:
                continue
            if isinstance(value, str) and value.strip():
                return False
        return True

    def profile_text_blob(self) -> str:
        parts = [
            self.current_role,
            self.target_role,
            self.industry,
            self.location,
            self.headline,
            self.about,
            self.experience,
            self.skills,
            self.accomplishments,
            self.goals,
            self.source_text,
        ]
        return "\n".join(part for part in parts if part.strip())

    def to_prompt_block(self) -> str:
        sections = []
        for label, value in (
            ("Project name", self.project_name),
            ("Full name", self.full_name),
            ("Current role", self.current_role),
            ("Target role", self.target_role),
            ("Industry", self.industry),
            ("Location", self.location),
            ("Source URL", self.source_url),
            ("Headline", self.headline),
            ("About", self.about),
            ("Experience", self.experience),
            ("Skills", self.skills),
            ("Accomplishments", self.accomplishments),
            ("Goals", self.goals),
            ("Job Description", self.job_description),
            ("Resume Text", self.resume_text),
        ):
            sections.append(f"{label}:\n{value or 'Not provided'}")

        checklist = [
            ("Profile photo", self.has_profile_photo),
            ("Banner", self.has_banner),
            ("Featured section", self.has_featured),
            ("Certifications", self.has_certifications),
            ("Custom URL", self.has_custom_url),
            ("Creator mode", self.has_creator_mode),
        ]
        sections.append(
            "Completeness Checklist:\n"
            + "\n".join(f"- {label}: {'Yes' if checked else 'No'}" for label, checked in checklist)
        )
        return "\n\n".join(sections)


def _clean_text(value: str) -> str:
    lines = [line.rstrip() for line in value.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    compacted = "\n".join(lines).strip()
    while "\n\n\n" in compacted:
        compacted = compacted.replace("\n\n\n", "\n\n")
    return compacted
