from __future__ import annotations

from linkedin_review.config import load_config
from linkedin_review.free_web import run_dev_server


if __name__ == "__main__":
    run_dev_server(load_config())
