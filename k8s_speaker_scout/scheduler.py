from __future__ import annotations

import logging

from apscheduler.schedulers.blocking import BlockingScheduler

from .config import Config
from .pipeline import Pipeline

logger = logging.getLogger(__name__)


def start_scheduler(config: Config) -> None:
    pipeline = Pipeline(config)
    scheduler = BlockingScheduler(timezone="UTC")

    scheduler.add_job(
        pipeline.run,
        trigger="cron",
        day_of_week=config.schedule_day_of_week,
        hour=config.schedule_hour,
        minute=0,
        id="weekly_scrape",
        misfire_grace_time=3600,
    )

    logger.info(
        "Scheduler started — weekly scrape every %s at %02d:00 UTC",
        config.schedule_day_of_week,
        config.schedule_hour,
    )
    scheduler.start()
