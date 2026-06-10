from __future__ import annotations

import re
from dataclasses import dataclass, field

from linkedin_review.models import ProfileData

ACTION_VERBS = {
    "built", "created", "delivered", "designed", "developed", "drove", "executed",
    "improved", "implemented", "increased", "launched", "led", "managed", "optimized",
    "owned", "reduced", "scaled", "streamlined",
}
GENERIC_HEADLINE_TERMS = {
    "experienced professional", "hardworking", "looking for work", "results-driven",
    "seeking opportunities", "student", "team player",
}
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is", "it",
    "of", "on", "or", "that", "the", "to", "with", "you", "your", "will", "this",
    "their", "our", "we", "using", "have", "has", "into", "than", "across",
}
KNOWN_KEYWORDS = [
    "A/B Testing", "APIs", "Analytics", "Automation", "Brand Strategy", "Campaign Management",
    "Cloud", "Communication", "Content Marketing", "CRM", "Customer Success", "Dashboarding",
    "Data Analysis", "Demand Generation", "Design Systems", "Discovery", "ETL", "Experimentation",
    "Figma", "Forecasting", "Go-to-Market", "Growth", "Java", "JavaScript", "Leadership",
    "Lifecycle Marketing", "Machine Learning", "Negotiation", "OKRs", "Pipeline", "Power BI",
    "Presentation", "Problem Solving", "Product Management", "Product Strategy", "Project Management",
    "Prospecting", "Python", "Research", "Roadmapping", "Salesforce", "Scrum", "SEO", "SQL",
    "Stakeholder Management", "System Design", "Tableau", "Testing", "UI Design", "User Research",
    "Wireframing",
]
INDUSTRY_HINTS = {
    "Software": ["software", "backend", "frontend", "api", "cloud", "system design", "developer", "engineering"],
    "Data": ["data", "analytics", "sql", "dashboard", "bi", "machine learning", "etl", "python"],
    "Product": ["product", "roadmap", "stakeholder", "user research", "experimentation", "okr", "go-to-market"],
    "Marketing": ["marketing", "seo", "content", "campaign", "demand generation", "growth", "brand"],
    "Sales": ["sales", "pipeline", "prospecting", "quota", "account", "negotiation", "crm"],
    "Design": ["design", "figma", "wireframing", "prototype", "ux", "ui", "design systems"],
}
ROLE_SKILLS = {
    "Data": ["SQL", "Python", "Analytics", "Dashboarding", "Experimentation"],
    "Design": ["User Research", "Wireframing", "Figma", "UI Design", "Design Systems"],
    "Marketing": ["Demand Generation", "SEO", "Lifecycle Marketing", "Content Marketing", "Analytics"],
    "Product": ["Roadmapping", "Stakeholder Management", "Experimentation", "User Research", "Analytics"],
    "Sales": ["Pipeline", "Prospecting", "Negotiation", "CRM", "Communication"],
    "Software": ["Python", "APIs", "System Design", "Testing", "Cloud"],
    "General": ["Communication", "Stakeholder Management", "Problem Solving", "Execution", "Analytics"],
}
INDUSTRY_TIPS = {
    "Software": [
        "Add shipped systems, scale, APIs, cloud platforms, and code quality outcomes.",
        "Use metrics like latency, uptime, cost savings, or release speed.",
    ],
    "Data": [
        "Show dashboards, SQL depth, experimentation, and business decision impact.",
        "Quantify reporting accuracy, automation savings, or growth insights delivered.",
    ],
    "Product": [
        "Show roadmap ownership, user insight, prioritization, and measurable product outcomes.",
        "Tie experience to launches, adoption, retention, or revenue impact.",
    ],
    "Marketing": [
        "Use channel, funnel, CAC, conversion, pipeline, and campaign results language.",
        "Add channel ownership plus measurable growth outcomes.",
    ],
    "Sales": [
        "Show quota, pipeline, close rate, deal size, and account expansion metrics.",
        "Lead with vertical focus, sales motion, and revenue impact.",
    ],
    "Design": [
        "Show UX process, research, prototypes, systems thinking, and measurable user outcomes.",
        "Highlight collaboration with product and engineering, not only deliverables.",
    ],
    "General": [
        "Make the profile more specific by naming role scope, tools, and measurable outcomes.",
        "Replace generic claims with proof, keywords, and sharper positioning.",
    ],
}


@dataclass(slots=True)
class HeuristicReview:
    overall_score: int
    section_scores: dict[str, int]
    strengths: list[str]
    issues: list[str]
    rewritten_headline: str
    rewritten_about: str
    experience_rewrites: list[str]
    skill_recommendations: list[str]
    next_steps: list[str]
    mode: str = "Free offline review"
    seniority_level: str = ""
    seniority_summary: str = ""
    industry_focus: str = ""
    industry_tips: list[str] = field(default_factory=list)
    completeness_meter: int = 0
    completeness_checklist: dict[str, bool] = field(default_factory=dict)
    job_match_score: int = 0
    job_match_summary: str = ""
    matching_keywords: list[str] = field(default_factory=list)
    missing_keywords: list[str] = field(default_factory=list)
    headline_options: dict[str, str] = field(default_factory=dict)
    about_versions: dict[str, str] = field(default_factory=dict)
    experience_style_rewrites: dict[str, list[str]] = field(default_factory=dict)
    resume_match_score: int = 0
    resume_strengths: list[str] = field(default_factory=list)
    resume_gaps: list[str] = field(default_factory=list)
    consistency_alerts: list[str] = field(default_factory=list)
    before_after: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def summary_markdown(self) -> str:
        score_lines = "\n".join(f"- {name}: {score}/100" for name, score in self.section_scores.items())
        checklist_lines = "\n".join(
            f"- {name}: {'Done' if status else 'Missing'}" for name, status in self.completeness_checklist.items()
        )
        keyword_match_lines = "\n".join(f"- {item}" for item in self.matching_keywords) or "- Add a job description to see matched keywords."
        keyword_gap_lines = "\n".join(f"- {item}" for item in self.missing_keywords) or "- No major ATS keyword gaps were detected."
        strength_lines = "\n".join(f"- {item}" for item in self.strengths)
        issue_lines = "\n".join(f"- {item}" for item in self.issues)
        step_lines = "\n".join(f"- {item}" for item in self.next_steps)
        headline_lines = "\n".join(f"- {tone}: {text}" for tone, text in self.headline_options.items())
        about_lines = "\n".join(f"### {label}\n\n{text}" for label, text in self.about_versions.items())
        recruiter_bullets = self.experience_style_rewrites.get("Recruiter-friendly", self.experience_rewrites)
        bullet_lines = "\n".join(f"- {item}" for item in recruiter_bullets)
        resume_strength_lines = "\n".join(f"- {item}" for item in self.resume_strengths) or "- Resume comparison not provided."
        resume_gap_lines = "\n".join(f"- {item}" for item in self.resume_gaps) or "- No resume gaps detected."
        consistency_lines = "\n".join(f"- {item}" for item in self.consistency_alerts) or "- No major consistency alerts."
        before_after_lines = "\n".join(
            f"### {label}\n- Before: {values['before']}\n- After: {values['after']}"
            for label, values in self.before_after.items()
        )
        return (
            f"## Overall Score\n\n{self.overall_score}/100\n\n"
            f"## Positioning\n\n- Seniority: {self.seniority_level}\n- Summary: {self.seniority_summary}\n- Industry focus: {self.industry_focus}\n\n"
            f"## Section Scores\n\n{score_lines}\n\n"
            f"## Completeness Meter\n\n{self.completeness_meter}/100\n\n{checklist_lines}\n\n"
            f"## Job Description Match\n\n- Score: {self.job_match_score}/100\n- Summary: {self.job_match_summary}\n\n"
            f"## Matching Keywords\n\n{keyword_match_lines}\n\n"
            f"## ATS Keyword Gap\n\n{keyword_gap_lines}\n\n"
            f"## Resume vs LinkedIn Match\n\n- Score: {self.resume_match_score}/100\n\n"
            f"### Resume Strengths\n\n{resume_strength_lines}\n\n### Resume Gaps\n\n{resume_gap_lines}\n\n### Consistency Alerts\n\n{consistency_lines}\n\n"
            f"## What Works\n\n{strength_lines}\n\n## What Hurts The Profile\n\n{issue_lines}\n\n"
            f"## Headline Options\n\n{headline_lines}\n\n## About Versions\n\n{about_lines}\n\n"
            f"## Recruiter-Friendly Experience Rewrites\n\n{bullet_lines}\n\n## Before vs After\n\n{before_after_lines}\n\n"
            f"## Skill Recommendations\n\n" + "\n".join(f"- {item}" for item in self.skill_recommendations)
            + "\n\n## 30-Day Improvement Plan\n\n" + step_lines
        )


def build_heuristic_review(profile: ProfileData) -> HeuristicReview:
    industry_focus = _detect_industry(profile)
    seniority_level, seniority_summary = _detect_seniority(profile)
    completeness_checklist = _build_completeness_checklist(profile)
    completeness = round(sum(completeness_checklist.values()) / len(completeness_checklist) * 100)
    headline = _score_headline(profile)
    about = _score_about(profile)
    experience = _score_experience(profile)
    skills = _score_skills(profile, industry_focus)
    job_match_score, job_match_summary, matching_keywords, missing_keywords = _job_match(profile)
    resume_match_score, resume_strengths, resume_gaps, consistency_alerts = _resume_alignment(profile)
    headline_options = _generate_headline_options(profile, industry_focus, missing_keywords)
    about_versions = _generate_about_versions(profile, industry_focus, seniority_level)
    experience_styles = _generate_experience_style_rewrites(profile, matching_keywords)
    rewritten_headline = headline_options["Recruiter-friendly"]
    rewritten_about = about_versions["Medium"]
    experience_rewrites = experience_styles["Recruiter-friendly"]
    skill_recommendations = _recommend_skills(profile, industry_focus, missing_keywords, resume_gaps)

    weighted_scores = [
        ("Completeness", completeness, 0.18),
        ("Headline", headline, 0.16),
        ("About", about, 0.16),
        ("Experience", experience, 0.22),
        ("Skills", skills, 0.14),
    ]
    section_scores = {name: score for name, score, _ in weighted_scores}
    if profile.job_description.strip():
        weighted_scores.append(("Job Match", job_match_score, 0.08))
        section_scores["Job Match"] = job_match_score
    if profile.resume_text.strip():
        weighted_scores.append(("Resume Match", resume_match_score, 0.06))
        section_scores["Resume Match"] = resume_match_score

    total_weight = sum(weight for _, _, weight in weighted_scores)
    overall = round(sum(score * weight for _, score, weight in weighted_scores) / total_weight)
    strengths = _build_strengths(profile, section_scores, job_match_score, resume_match_score, industry_focus)
    issues = _build_issues(profile, section_scores, missing_keywords, resume_gaps)
    next_steps = _build_next_steps(profile, missing_keywords, resume_gaps)
    before_after = _build_before_after(profile, rewritten_headline, rewritten_about, experience_rewrites)

    return HeuristicReview(
        overall_score=int(max(1, min(100, overall))),
        section_scores=section_scores,
        strengths=strengths,
        issues=issues,
        rewritten_headline=rewritten_headline,
        rewritten_about=rewritten_about,
        experience_rewrites=experience_rewrites,
        skill_recommendations=skill_recommendations,
        next_steps=next_steps,
        seniority_level=seniority_level,
        seniority_summary=seniority_summary,
        industry_focus=industry_focus,
        industry_tips=INDUSTRY_TIPS[industry_focus],
        completeness_meter=completeness,
        completeness_checklist=completeness_checklist,
        job_match_score=job_match_score,
        job_match_summary=job_match_summary,
        matching_keywords=matching_keywords,
        missing_keywords=missing_keywords,
        headline_options=headline_options,
        about_versions=about_versions,
        experience_style_rewrites=experience_styles,
        resume_match_score=resume_match_score,
        resume_strengths=resume_strengths,
        resume_gaps=resume_gaps,
        consistency_alerts=consistency_alerts,
        before_after=before_after,
    )


def _build_completeness_checklist(profile: ProfileData) -> dict[str, bool]:
    return {
        "Headline": bool(profile.headline.strip()),
        "About section": bool(profile.about.strip()),
        "Experience": bool(profile.experience.strip()),
        "Skills": bool(profile.skills.strip()),
        "Accomplishments": bool(profile.accomplishments.strip()),
        "Target role": bool(profile.target_role.strip()),
        "Profile photo": profile.has_profile_photo,
        "Banner": profile.has_banner,
        "Featured section": profile.has_featured,
        "Certifications": profile.has_certifications,
        "Custom URL": profile.has_custom_url,
        "Creator mode": profile.has_creator_mode,
    }


def _score_headline(profile: ProfileData) -> int:
    headline = profile.headline.strip()
    if not headline:
        return 15
    score = 38
    if 60 <= len(headline) <= 220:
        score += 24
    elif 35 <= len(headline) < 60:
        score += 14
    else:
        score += 6
    headline_lower = headline.lower()
    if any(term in headline_lower for term in GENERIC_HEADLINE_TERMS):
        score -= 10
    if "|" in headline or "specialist" in headline_lower or "help" in headline_lower:
        score += 8
    if re.search(r"\d|%|\$", headline):
        score += 10
    keyword_hits = len([key for key in _top_keywords(profile, 5) if key.lower() in headline_lower])
    score += min(20, keyword_hits * 5)
    return int(max(5, min(100, score)))


def _score_about(profile: ProfileData) -> int:
    about = profile.about.strip()
    if not about:
        return 20
    score = 32
    length = len(about)
    score += 28 if 250 <= length <= 1400 else 16 if 120 <= length < 250 else 8
    if len(_sentence_split(about)) >= 3:
        score += 10
    if re.search(r"\d|%|\$", about):
        score += 12
    keyword_hits = len([key for key in _extract_keywords(profile.job_description or profile.profile_text_blob(), 8) if key.lower() in about.lower()])
    score += min(18, keyword_hits * 3)
    return int(max(10, min(100, score)))


def _score_experience(profile: ProfileData) -> int:
    lines = _meaningful_lines(profile.experience)
    if not lines:
        return 15
    score = 28
    score += 18 if len(lines) >= 4 else 10 if len(lines) >= 2 else 0
    score += min(22, sum(1 for line in lines if re.search(r"\d|%|\$", line)) * 6)
    score += min(18, sum(1 for line in lines if _starts_with_action_verb(line)) * 4)
    if any(len(line.split()) >= 9 for line in lines):
        score += 10
    return int(max(10, min(100, score)))


def _score_skills(profile: ProfileData, industry_focus: str) -> int:
    skills = _tokenize_skills(profile.skills)
    if not skills:
        return 20
    score = 30
    score += 24 if len(skills) >= 10 else 14 if len(skills) >= 6 else 8
    present = len([skill for skill in ROLE_SKILLS[industry_focus] if skill.lower() in " ".join(skills).lower()])
    score += min(24, present * 5)
    return int(max(10, min(100, score)))


def _job_match(profile: ProfileData) -> tuple[int, str, list[str], list[str]]:
    if not profile.job_description.strip():
        return 0, "Add a job description to score ATS match and keyword coverage.", [], []
    jd_keywords = _extract_keywords(profile.job_description, 12)
    profile_text = profile.profile_text_blob().lower()
    matching = [keyword for keyword in jd_keywords if keyword.lower() in profile_text]
    missing = [keyword for keyword in jd_keywords if keyword.lower() not in profile_text]
    coverage = len(matching) / max(1, len(jd_keywords))
    score = round(28 + coverage * 54 + _role_alignment_bonus(profile, profile.job_description) + (10 if re.search(r"\d|%|\$", profile.profile_text_blob()) else 0))
    summary = (
        "Strong role fit. The profile already covers many of the keywords and signals in the job description."
        if coverage >= 0.7 else
        "Decent fit, but the profile still misses some keywords and positioning cues from the target job."
        if coverage >= 0.45 else
        "Low ATS alignment right now. The profile needs stronger job-specific keywords and clearer role targeting."
    )
    return int(max(10, min(100, score))), summary, matching[:8], missing[:8]


def _resume_alignment(profile: ProfileData) -> tuple[int, list[str], list[str], list[str]]:
    if not profile.resume_text.strip():
        return 0, [], [], []
    resume_keywords = _extract_keywords(profile.resume_text, 14)
    profile_text = profile.profile_text_blob().lower()
    shared = [keyword for keyword in resume_keywords if keyword.lower() in profile_text]
    missing = [keyword for keyword in resume_keywords if keyword.lower() not in profile_text]
    coverage = len(shared) / max(1, len(resume_keywords))
    score = int(max(15, min(100, round(32 + coverage * 58 + _metric_alignment_bonus(profile)))))
    strengths = [f"Resume and LinkedIn share {len(shared)} of the top {len(resume_keywords)} keywords extracted from your resume."]
    if re.search(r"\d|%|\$", profile.resume_text):
        strengths.append("Your resume already contains quantified proof that can strengthen LinkedIn credibility.")
    gaps = []
    if missing:
        gaps.append("Important resume keywords missing from LinkedIn: " + ", ".join(missing[:6]) + ".")
    if _metric_count(profile.resume_text) > _metric_count(profile.about + "\n" + profile.experience + "\n" + profile.accomplishments):
        gaps.append("The resume contains stronger quantified wins than the LinkedIn profile right now.")
    alerts = []
    if profile.current_role and profile.current_role.lower() not in profile.resume_text.lower():
        alerts.append("The current role on LinkedIn does not clearly appear in the uploaded resume text.")
    if profile.full_name and profile.full_name.lower() not in profile.resume_text.lower():
        alerts.append("The uploaded resume text may belong to a different document or may have been extracted imperfectly.")
    return score, strengths[:3], gaps[:4], alerts[:3]


def _detect_industry(profile: ProfileData) -> str:
    text = f"{profile.current_role} {profile.target_role} {profile.industry} {profile.skills} {profile.job_description}".lower()
    best_name, best_score = "General", 0
    for name, hints in INDUSTRY_HINTS.items():
        score = sum(1 for hint in hints if hint in text)
        if score > best_score:
            best_name, best_score = name, score
    return best_name


def _detect_seniority(profile: ProfileData) -> tuple[str, str]:
    text = f"{profile.current_role} {profile.target_role} {profile.headline} {profile.about} {profile.experience}".lower()
    if any(term in text for term in {"director", "head ", "vp", "vice president", "founder", "chief"}):
        return "Leadership", "The profile reads like a leadership candidate and should emphasize scope, team influence, and business outcomes."
    if any(term in text for term in {"senior", "lead", "principal", "staff", "manager"}):
        return "Senior-level", "The profile signals senior ownership. It should show strategy, cross-functional leadership, and larger business impact."
    years_match = re.search(r"(\d+)\+?\s+years", text)
    if years_match and int(years_match.group(1)) >= 5:
        return "Mid-to-senior", "The profile suggests solid experience and should balance execution proof with role specialization."
    if len(_meaningful_lines(profile.experience)) >= 3:
        return "Mid-level", "The profile has enough experience to compete for mid-level roles if the outcomes and keywords are sharpened."
    return "Early-career", "The profile currently reads like an early-career candidate and should lean on clarity, learning speed, and measurable wins."


def _generate_headline_options(profile: ProfileData, industry_focus: str, missing_keywords: list[str]) -> dict[str, str]:
    role = profile.target_role or profile.current_role or f"{industry_focus} Professional"
    focus_terms = _top_keywords(profile, 3)
    for keyword in missing_keywords[:2]:
        if keyword not in focus_terms:
            focus_terms.append(keyword)
    focus_text = " | ".join(focus_terms[:3]) if focus_terms else industry_focus
    proof = _best_metric_fragment(profile.accomplishments or profile.experience or profile.about) or "Driving measurable outcomes"
    return {
        "Recruiter-friendly": _trim(f"{role} | {focus_text} | {proof}", 220),
        "Keyword-rich": _trim(f"{role} | {focus_text} | {industry_focus} | Collaboration | Results", 220),
        "Impact-first": _trim(f"{role} who turns complex work into measurable business impact | {proof}", 220),
        "Leadership-ready": _trim(f"{role} | Cross-functional leadership | {focus_text} | {proof}", 220),
        "Concise": _trim(f"{role} | {focus_terms[0] if focus_terms else industry_focus} | Results-focused", 140),
    }


def _generate_about_versions(profile: ProfileData, industry_focus: str, seniority_level: str) -> dict[str, str]:
    role = profile.target_role or profile.current_role or f"{industry_focus} professional"
    keywords = ", ".join(_top_keywords(profile, 4)) or ", ".join(ROLE_SKILLS[industry_focus][:3])
    proof_sentence = _best_metric_sentence(profile.accomplishments or profile.experience or profile.about)
    goal_sentence = profile.goals.rstrip(".") if profile.goals.strip() else f"move into a stronger {role} opportunity"
    short = " ".join(sentence for sentence in [
        f"I am a {role.lower()} focused on {industry_focus.lower()} work that creates measurable business value.",
        proof_sentence or "I bring structured execution, role-specific keywords, and a bias toward outcomes recruiters can quickly understand.",
    ] if sentence)
    medium = " ".join(sentence for sentence in [
        f"I am a {role.lower()} with a {seniority_level.lower()} profile focused on {industry_focus.lower()} problems and practical results.",
        f"My work centers on {keywords}, and I do my best work when aligning stakeholders, prioritizing the right work, and turning complexity into execution.",
        proof_sentence,
        f"I am now looking to {goal_sentence} while presenting a clearer recruiter-ready story on LinkedIn.",
    ] if sentence)
    detailed = " ".join(sentence for sentence in [
        f"I am a {role.lower()} building a stronger presence in {industry_focus.lower()} roles.",
        f"My background spans {keywords}, with an emphasis on clear communication, measurable improvement, and reliable execution.",
        proof_sentence or "I am actively strengthening the proof and positioning inside my LinkedIn profile so recruiters can understand my value faster.",
        f"My next goal is to {goal_sentence}, and I want my profile to reflect both the quality of my work and the level I am ready for next.",
    ] if sentence)
    return {"Short": short, "Medium": medium, "Detailed": detailed}


def _generate_experience_style_rewrites(profile: ProfileData, matching_keywords: list[str]) -> dict[str, list[str]]:
    lines = _meaningful_lines(profile.experience)
    if not lines:
        role = profile.current_role or profile.target_role or "your role"
        lines = [
            f"Managed priority work in {role.lower()} and improved delivery outcomes.",
            "Collaborated across functions to solve operational problems and create measurable improvements.",
            "Used structured problem solving to move work from ambiguity to execution.",
        ]
    keywords_text = ", ".join(matching_keywords[:2])
    return {
        "Concise": [_rewrite_bullet(line, "concise", keywords_text) for line in lines[:3]],
        "Recruiter-friendly": [_rewrite_bullet(line, "recruiter", keywords_text) for line in lines[:3]],
        "Executive": [_rewrite_bullet(line, "executive", keywords_text) for line in lines[:3]],
    }


def _rewrite_bullet(line: str, style: str, keywords_text: str) -> str:
    fragment = line.lstrip("-* ").strip()
    if not fragment:
        return ""
    if not _starts_with_action_verb(fragment):
        fragment = f"Led {fragment[:1].lower() + fragment[1:]}" if len(fragment) > 1 else f"Led {fragment.lower()}"
    metric_tail = "" if re.search(r"\d|%|\$", fragment) else " while measuring speed, quality, revenue, or customer impact"
    if style == "concise":
        return f"{fragment.rstrip('.')}{metric_tail}."
    if style == "executive":
        keyword_tail = f" Aligned delivery with priorities such as {keywords_text}." if keywords_text else ""
        return f"Directed work that {fragment[:1].lower() + fragment[1:]}{metric_tail}.{keyword_tail}".strip()
    keyword_tail = f" and connected the work to {keywords_text}" if keywords_text else ""
    return f"{fragment.rstrip('.')}{metric_tail}. This makes the outcome clearer to recruiters{keyword_tail}."


def _recommend_skills(profile: ProfileData, industry_focus: str, missing_keywords: list[str], resume_gaps: list[str]) -> list[str]:
    existing = {skill.lower() for skill in _tokenize_skills(profile.skills)}
    recommended = []
    for skill in ROLE_SKILLS[industry_focus]:
        if skill.lower() not in existing:
            recommended.append(skill)
    for keyword in missing_keywords:
        if keyword.lower() not in existing and keyword not in recommended:
            recommended.append(keyword)
    for gap in resume_gaps:
        for keyword in _extract_keywords(gap, 4):
            if keyword.lower() not in existing and keyword not in recommended:
                recommended.append(keyword)
    return recommended[:8]


def _build_strengths(profile: ProfileData, section_scores: dict[str, int], job_match_score: int, resume_match_score: int, industry_focus: str) -> list[str]:
    strengths = []
    if section_scores["Experience"] >= 70:
        strengths.append("Your experience section already contains enough substance to be turned into recruiter-friendly bullets.")
    if section_scores["Headline"] >= 70:
        strengths.append("The headline has enough structure to support better keyword positioning with only moderate edits.")
    if re.search(r"\d|%|\$", profile.accomplishments + "\n" + profile.experience):
        strengths.append("Quantified evidence is present, which raises credibility quickly.")
    if job_match_score >= 65:
        strengths.append("The profile already overlaps well with the selected job description.")
    if resume_match_score >= 65:
        strengths.append("Your resume and LinkedIn are reasonably aligned, which reduces recruiter confusion.")
    strengths.append(f"The profile direction is clear enough to optimize for {industry_focus.lower()} opportunities.")
    return strengths[:5]


def _build_issues(profile: ProfileData, section_scores: dict[str, int], missing_keywords: list[str], resume_gaps: list[str]) -> list[str]:
    issues = []
    if section_scores["Completeness"] < 70:
        issues.append("Important profile sections or profile-setup elements are still missing, which weakens first impressions.")
    if section_scores["Headline"] < 70:
        issues.append("The headline still needs sharper niche keywords and a stronger value statement.")
    if section_scores["About"] < 70:
        issues.append("The about section is not yet telling a clear recruiter-friendly story with enough proof.")
    if section_scores["Experience"] < 70:
        issues.append("Experience bullets need stronger action-impact phrasing and more measurable outcomes.")
    if missing_keywords:
        issues.append("ATS keyword gaps are blocking stronger alignment with the target job description.")
    if resume_gaps:
        issues.append("Some strong resume signals are not yet visible on LinkedIn.")
    if not profile.target_role.strip():
        issues.append("The target role is not explicit enough, which makes optimization less focused.")
    return issues[:6]


def _build_next_steps(profile: ProfileData, missing_keywords: list[str], resume_gaps: list[str]) -> list[str]:
    steps = [
        "Pick one target role and make the headline, about section, and top skills all support that same direction.",
        "Rewrite the first three experience bullets in action + impact format, and add at least one metric to each.",
    ]
    if missing_keywords:
        steps.append("Add the highest-value ATS keywords from the job description into the headline, about section, and skills list.")
    if resume_gaps:
        steps.append("Move the strongest proof points from the resume into LinkedIn so both documents tell the same story.")
    steps.append("Complete the visual/profile setup items like photo, banner, featured section, and custom URL.")
    return steps[:5]


def _build_before_after(profile: ProfileData, headline: str, about: str, experience_rewrites: list[str]) -> dict[str, dict[str, str]]:
    lines = _meaningful_lines(profile.experience)
    return {
        "Headline": {"before": profile.headline or "Missing", "after": headline},
        "About": {"before": profile.about or "Missing", "after": about},
        "Top Experience Bullet": {"before": lines[0] if lines else "Missing", "after": experience_rewrites[0] if experience_rewrites else "Missing"},
    }


def _role_alignment_bonus(profile: ProfileData, job_description: str) -> int:
    role_tokens = set(_extract_keywords(f"{profile.current_role} {profile.target_role}", 6))
    jd_tokens = set(_extract_keywords(job_description, 10))
    overlap = len({token.lower() for token in role_tokens} & {token.lower() for token in jd_tokens})
    return min(18, overlap * 6)


def _metric_alignment_bonus(profile: ProfileData) -> int:
    return min(12, _metric_count(profile.about + "\n" + profile.experience + "\n" + profile.accomplishments) * 3)


def _metric_count(text: str) -> int:
    return len(re.findall(r"\d+%?|\$\d+", text))


def _extract_keywords(text: str, limit: int) -> list[str]:
    lowered = text.lower()
    found, seen = [], set()
    for keyword in KNOWN_KEYWORDS:
        if keyword.lower() in lowered and keyword.lower() not in seen:
            found.append(keyword)
            seen.add(keyword.lower())
            if len(found) >= limit:
                return found
    counts: dict[str, int] = {}
    for token in re.findall(r"[A-Za-z][A-Za-z0-9+#/&-]{3,}", text):
        lowered_token = token.lower()
        if lowered_token in STOPWORDS:
            continue
        counts[lowered_token] = counts.get(lowered_token, 0) + 1
    for token, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        if token not in seen:
            found.append(token.title())
            seen.add(token)
        if len(found) >= limit:
            break
    return found


def _meaningful_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _sentence_split(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[.!?]+", text) if part.strip()]


def _tokenize_skills(text: str) -> list[str]:
    tokens = [chunk.strip() for chunk in re.split(r"[\n,|/]+", text) if chunk.strip()]
    deduped, seen = [], set()
    for token in tokens:
        lowered = token.lower()
        if lowered not in seen:
            deduped.append(token)
            seen.add(lowered)
    return deduped


def _top_keywords(profile: ProfileData, limit: int = 3) -> list[str]:
    return _extract_keywords("\n".join([profile.target_role, profile.current_role, profile.skills, profile.industry, profile.job_description]), limit)


def _best_metric_fragment(text: str) -> str:
    match = re.search(r"([^.:\n]*\d[^.:\n]*)", text)
    if not match:
        return ""
    fragment = match.group(1).strip(" -")
    words = fragment.split()
    return fragment if len(words) <= 10 else " ".join(words[:10]) + "..."


def _best_metric_sentence(text: str) -> str:
    match = re.search(r"([A-Z0-9][^.?!]*\d[^.?!]*[.?!]?)", text)
    if match:
        sentence = match.group(1).strip()
        return sentence if sentence[-1:] in ".!?" else sentence + "."
    fragment = _best_metric_fragment(text)
    return f"One strong proof point already visible is: {fragment}." if fragment else ""


def _starts_with_action_verb(line: str) -> bool:
    first_word = re.findall(r"[A-Za-z]+", line.lower()[:30])
    return bool(first_word and first_word[0] in ACTION_VERBS)


def _trim(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 3].rstrip(" ,|") + "..."
