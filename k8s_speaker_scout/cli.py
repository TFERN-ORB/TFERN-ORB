from __future__ import annotations

import argparse
import logging
import sys

from .config import Config
from .database import get_stats, init_db
from .email.sender import DigestSender
from .pipeline import Pipeline
from .scheduler import start_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="k8s-speaker-scout",
        description="Scan for UK-based Kubernetes speakers and email digests.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run all scrapers once")
    run_p.add_argument(
        "--force",
        action="store_true",
        help="Send digest email even if no new candidates were found",
    )

    sub.add_parser("schedule", help="Start the weekly scheduler daemon")
    sub.add_parser("status", help="Print database statistics")
    sub.add_parser("test-email", help="Send a test email with dummy data")

    args = parser.parse_args()
    config = Config()

    if args.command == "run":
        pipeline = Pipeline(config)
        result = pipeline.run(force_send=args.force)
        print(f"Done. New candidates: {result['total_new']}  |  Digest sent: {result['digest_sent']}")

    elif args.command == "schedule":
        start_scheduler(config)

    elif args.command == "status":
        init_db(config.db_path)
        stats = get_stats(config.db_path)
        print(f"Total candidates : {stats['total_candidates']}")
        print(f"Unsent           : {stats['unsent']}")
        print(f"Scrape runs      : {stats['total_runs']}")

    elif args.command == "test-email":
        sender = DigestSender(config)
        sender.send_test()
        print(f"Test email sent to {config.email_to}")


if __name__ == "__main__":
    main()
