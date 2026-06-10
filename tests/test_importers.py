from __future__ import annotations

import unittest

from linkedin_review.importers import extract_profile_from_text, merge_profile_data
from linkedin_review.models import ProfileData


class ImporterTests(unittest.TestCase):
    def test_extract_profile_from_sectioned_text(self) -> None:
        sample = """
        Riya Patel
        Business Analyst | Product Thinking | SQL
        Bengaluru, India

        About
        I translate messy operational problems into clear product and process improvements.
        I improved reporting accuracy by 27% and partnered closely with leadership.

        Experience
        Led reporting redesign and reduced manual work by 12 hours per week
        Built SQL dashboards for leadership teams

        Skills
        SQL
        Analytics
        Stakeholder Management

        Achievements
        Improved reporting accuracy by 27%
        """

        profile = extract_profile_from_text(sample)

        self.assertEqual(profile.full_name, "Riya Patel")
        self.assertIn("Business Analyst", profile.headline)
        self.assertIn("27%", profile.about)
        self.assertIn("SQL", profile.skills)
        self.assertIn("12 hours", profile.experience)

    def test_manual_values_override_imported_values(self) -> None:
        imported = ProfileData(full_name="Imported Name", headline="Imported Headline")
        manual = ProfileData(full_name="Manual Name", target_role="Product Manager")

        merged = merge_profile_data(imported, manual)

        self.assertEqual(merged.full_name, "Manual Name")
        self.assertEqual(merged.headline, "Imported Headline")
        self.assertEqual(merged.target_role, "Product Manager")


if __name__ == "__main__":
    unittest.main()
