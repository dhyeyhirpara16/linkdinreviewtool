from __future__ import annotations

import unittest

from linkedin_review.models import ProfileData
from linkedin_review.review_engine import build_heuristic_review


class ReviewEngineTests(unittest.TestCase):
    def test_richer_profile_scores_higher(self) -> None:
        profile = ProfileData(
            project_name="PM Search",
            full_name="Riya Patel",
            current_role="Business Analyst",
            target_role="Product Manager",
            industry="SaaS",
            job_description=(
                "Looking for a Product Manager with stakeholder management, roadmap ownership, experimentation, "
                "analytics, SQL, and user research experience."
            ),
            headline="Business Analyst | Product Thinking | SQL, Analytics, Stakeholder Management",
            about=(
                "I am a business analyst who enjoys translating messy operational problems into clear product and "
                "process improvements. Over the last 3 years, I have partnered with stakeholders, built dashboards, "
                "and used SQL and experimentation to improve reporting accuracy by 27%."
            ),
            experience=(
                "- Led reporting redesign for revenue ops and reduced manual work by 12 hours per week\n"
                "- Built SQL dashboards used by leadership to track conversion and churn\n"
                "- Partnered with product and support teams to prioritize customer issues"
            ),
            skills="SQL, Python, Analytics, Dashboarding, Stakeholder Management, Experimentation, User Research",
            accomplishments="Reduced reporting errors by 27% and automated weekly KPI reporting.",
            goals="move into a product manager role in a B2B SaaS company",
            resume_text=(
                "Riya Patel\nBusiness Analyst with SQL, analytics, stakeholder management, dashboarding, experimentation, "
                "and user research. Improved reporting accuracy by 27% and reduced manual work by 12 hours per week."
            ),
            has_profile_photo=True,
            has_banner=True,
            has_custom_url=True,
        )

        review = build_heuristic_review(profile)

        self.assertGreaterEqual(review.overall_score, 70)
        self.assertLessEqual(len(review.rewritten_headline), 220)
        self.assertGreaterEqual(len(review.experience_rewrites), 3)
        self.assertGreater(review.job_match_score, 0)
        self.assertGreater(review.resume_match_score, 0)
        self.assertIn("Recruiter-friendly", review.headline_options)
        self.assertIn("Medium", review.about_versions)
        self.assertIn("Recruiter-friendly", review.experience_style_rewrites)

    def test_sparse_profile_gets_lower_score(self) -> None:
        sparse = ProfileData(headline="Looking for opportunities", skills="Python")
        review = build_heuristic_review(sparse)
        self.assertLess(review.overall_score, 60)
        self.assertTrue(review.issues)


if __name__ == "__main__":
    unittest.main()
