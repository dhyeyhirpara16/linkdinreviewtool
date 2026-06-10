from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from linkedin_review.models import ProfileData
from linkedin_review.review_engine import HeuristicReview


class ReviewStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        # Some mounted Windows workspaces do not support SQLite's default journal mode well.
        conn.execute("PRAGMA journal_mode=MEMORY")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    overall_score INTEGER NOT NULL,
                    mode TEXT NOT NULL,
                    project_name TEXT NOT NULL DEFAULT '',
                    full_name TEXT NOT NULL,
                    current_role TEXT NOT NULL,
                    target_role TEXT NOT NULL,
                    headline TEXT NOT NULL,
                    profile_json TEXT NOT NULL,
                    heuristic_json TEXT NOT NULL,
                    review_markdown TEXT NOT NULL
                )
                """
            )
            columns = {row[1] for row in conn.execute("PRAGMA table_info(reviews)")}
            if "project_name" not in columns:
                conn.execute("ALTER TABLE reviews ADD COLUMN project_name TEXT NOT NULL DEFAULT ''")
            conn.commit()

    def save_review(
        self,
        profile: ProfileData,
        heuristic: HeuristicReview,
        review_markdown: str,
        mode: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO reviews (
                    created_at, overall_score, mode, project_name, full_name, current_role, target_role,
                    headline, profile_json, heuristic_json, review_markdown
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    heuristic.overall_score,
                    mode,
                    profile.project_name,
                    profile.full_name,
                    profile.current_role,
                    profile.target_role,
                    profile.headline,
                    json.dumps(profile.to_dict(), ensure_ascii=True),
                    json.dumps(asdict(heuristic), ensure_ascii=True),
                    review_markdown,
                ),
            )
            conn.commit()

    def list_recent_reviews(self, limit: int = 8) -> list[dict[str, str | int]]:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                SELECT created_at, overall_score, mode, project_name, full_name, current_role, target_role, headline
                FROM reviews
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = cursor.fetchall()

        return [
            {
                "created_at": row[0],
                "overall_score": row[1],
                "mode": row[2],
                "project_name": row[3],
                "full_name": row[4],
                "current_role": row[5],
                "target_role": row[6],
                "headline": row[7],
            }
            for row in rows
        ]
