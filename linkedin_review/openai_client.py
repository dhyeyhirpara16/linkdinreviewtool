from __future__ import annotations

import json
from dataclasses import dataclass
from urllib import error, request

from linkedin_review.config import AppConfig
from linkedin_review.models import ProfileData
from linkedin_review.review_engine import HeuristicReview


class ReviewAPIError(RuntimeError):
    """Raised when the AI review request fails."""


@dataclass(slots=True)
class OpenAIReviewClient:
    config: AppConfig

    def generate_review(self, profile: ProfileData, heuristic: HeuristicReview) -> str:
        payload = {
            "model": self.config.openai_model,
            "input": self._build_prompt(profile, heuristic),
        }
        body = json.dumps(payload).encode("utf-8")

        api_request = request.Request(
            url="https://api.openai.com/v1/responses",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.openai_api_key}",
            },
            method="POST",
        )

        try:
            with request.urlopen(api_request, timeout=60) as response:
                data = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ReviewAPIError(f"OpenAI API returned HTTP {exc.code}: {detail}") from exc
        except error.URLError as exc:
            raise ReviewAPIError(f"Could not reach the OpenAI API: {exc.reason}") from exc

        text = data.get("output_text") or _extract_output_text(data)
        if not text:
            raise ReviewAPIError("The OpenAI API returned a response, but no review text was found.")
        return text.strip()

    def _build_prompt(self, profile: ProfileData, heuristic: HeuristicReview) -> str:
        return f"""
You are an expert LinkedIn profile reviewer, personal branding coach, and recruiter.

Review the following LinkedIn profile draft and provide a practical, honest, recruiter-friendly critique.
Keep the answer under 700 words. Use concise markdown with these exact sections:

## Verdict
## What Works
## What Hurts The Profile
## Rewritten Headline
## Rewritten About
## Experience Bullet Rewrites
## Skills To Add
## 30-Day Improvement Plan

Rules:
- Be specific.
- Focus on recruiter appeal, clarity, positioning, keywords, proof, and credibility.
- Avoid vague praise.
- When rewriting, keep the language realistic, not hype-heavy.
- In the verdict, mention the estimated profile level and whether it feels junior, mid-level, or senior for the target role.

Heuristic summary:
- Overall score: {heuristic.overall_score}/100
- Section scores: {", ".join(f"{key} {value}/100" for key, value in heuristic.section_scores.items())}
- Strengths: {"; ".join(heuristic.strengths)}
- Gaps: {"; ".join(heuristic.issues)}

Profile draft:
{profile.to_prompt_block()}
""".strip()


def _extract_output_text(data: dict) -> str:
    output_text = []
    for item in data.get("output", []):
        for content_item in item.get("content", []):
            if content_item.get("type") == "output_text" and content_item.get("text"):
                output_text.append(content_item["text"])
    return "\n".join(output_text).strip()
