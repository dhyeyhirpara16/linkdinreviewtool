from __future__ import annotations

import unittest
import uuid
from pathlib import Path

from linkedin_review.models import ProfileData
from linkedin_review.review_engine import build_heuristic_review
from linkedin_review.storage import ReviewStore


class ReviewStoreTests(unittest.TestCase):
    def test_review_is_saved_and_listed(self) -> None:
        root = Path(__file__).resolve().parent.parent
        db_path = root / "instance" / f"test_review_store_{uuid.uuid4().hex}.db"

        store = ReviewStore(db_path)
        profile = ProfileData(
            project_name="Alex Job Search",
            full_name="Alex",
            current_role="Analyst",
            target_role="Senior Analyst",
        )
        heuristic = build_heuristic_review(profile)

        store.save_review(profile, heuristic, heuristic.summary_markdown, "Heuristic only")
        items = store.list_recent_reviews()

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["project_name"], "Alex Job Search")
        self.assertEqual(items[0]["full_name"], "Alex")
        self.assertEqual(items[0]["mode"], "Heuristic only")


if __name__ == "__main__":
    unittest.main()
