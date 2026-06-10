from __future__ import annotations

import json
import unittest

from linkedin_review.exporters import build_report_text, export_report
from linkedin_review.models import ProfileData
from linkedin_review.review_engine import build_heuristic_review


class ExporterTests(unittest.TestCase):
    def test_text_and_json_exports_work(self) -> None:
        profile = ProfileData(
            project_name="Growth PM",
            full_name="Neha",
            current_role="Analyst",
            target_role="Product Manager",
            headline="Analyst | SQL | Experimentation",
            about="I improved reporting quality by 20% and supported roadmap decisions with data.",
            experience="Led reporting redesign and reduced manual work by 10 hours per week.",
            skills="SQL, Analytics, Experimentation, Stakeholder Management",
        )
        review = build_heuristic_review(profile)

        text = build_report_text(profile, review)
        self.assertIn("LinkedIn Master Review Report", text)

        content_type, filename, payload = export_report(profile, review, "json")
        self.assertEqual(content_type, "application/json")
        self.assertTrue(filename.endswith(".json"))
        data = json.loads(payload.decode("utf-8"))
        self.assertEqual(data["profile"]["project_name"], "Growth PM")
        self.assertEqual(data["review"]["overall_score"], review.overall_score)


if __name__ == "__main__":
    unittest.main()
