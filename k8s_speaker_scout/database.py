from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .models.candidate import SpeakerCandidate


def _connect(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str) -> None:
    with _connect(db_path) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS candidates (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                dedup_key       TEXT    UNIQUE NOT NULL,
                name            TEXT,
                event_name      TEXT,
                talk_title      TEXT,
                source_url      TEXT,
                date_found      TEXT,
                linkedin_url    TEXT,
                github_url      TEXT,
                github_confidence REAL DEFAULT 0,
                email           TEXT,
                twitter_handle  TEXT,
                location_hint   TEXT,
                bio_raw         TEXT,
                emailed         INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS scrape_runs (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                scraper_name        TEXT,
                run_at              TEXT,
                candidates_found    INTEGER DEFAULT 0,
                status              TEXT,
                error_msg           TEXT
            );
        """)
        conn.commit()


def upsert_candidate(db_path: str, candidate: SpeakerCandidate) -> bool:
    """Returns True if newly inserted, False if duplicate."""
    try:
        with _connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO candidates
                    (dedup_key, name, event_name, talk_title, source_url, date_found,
                     linkedin_url, github_url, github_confidence, email, twitter_handle,
                     location_hint, bio_raw, emailed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    candidate.dedup_key,
                    candidate.name,
                    candidate.event_name,
                    candidate.talk_title,
                    candidate.source_url,
                    candidate.date_found.isoformat(),
                    candidate.linkedin_url,
                    candidate.github_url,
                    candidate.github_confidence,
                    candidate.email,
                    candidate.twitter_handle,
                    candidate.location_hint,
                    candidate.bio_raw,
                ),
            )
            conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def get_unsent_candidates(db_path: str) -> list[SpeakerCandidate]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM candidates WHERE emailed = 0 ORDER BY date_found DESC"
        ).fetchall()
    return [_row_to_candidate(r) for r in rows]


def mark_candidates_sent(db_path: str, dedup_keys: list[str]) -> None:
    if not dedup_keys:
        return
    placeholders = ",".join("?" * len(dedup_keys))
    with _connect(db_path) as conn:
        conn.execute(
            f"UPDATE candidates SET emailed = 1 WHERE dedup_key IN ({placeholders})",
            dedup_keys,
        )
        conn.commit()


def log_run(
    db_path: str,
    scraper_name: str,
    candidates_found: int,
    status: str,
    error_msg: str | None = None,
) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO scrape_runs (scraper_name, run_at, candidates_found, status, error_msg) VALUES (?, ?, ?, ?, ?)",
            (scraper_name, datetime.utcnow().isoformat(), candidates_found, status, error_msg),
        )
        conn.commit()


def get_stats(db_path: str) -> dict:
    with _connect(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]
        unsent = conn.execute("SELECT COUNT(*) FROM candidates WHERE emailed = 0").fetchone()[0]
        runs = conn.execute("SELECT COUNT(*) FROM scrape_runs").fetchone()[0]
    return {"total_candidates": total, "unsent": unsent, "total_runs": runs}


def get_last_youtube_run(db_path: str) -> str | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT run_at FROM scrape_runs WHERE scraper_name = 'youtube_cncf' AND status = 'ok' ORDER BY run_at DESC LIMIT 1"
        ).fetchone()
    return row["run_at"] if row else None


def _row_to_candidate(row: sqlite3.Row) -> SpeakerCandidate:
    return SpeakerCandidate(
        name=row["name"],
        event_name=row["event_name"],
        talk_title=row["talk_title"],
        source_url=row["source_url"],
        date_found=datetime.fromisoformat(row["date_found"]),
        bio_raw=row["bio_raw"] or "",
        linkedin_url=row["linkedin_url"],
        github_url=row["github_url"],
        github_confidence=row["github_confidence"] or 0.0,
        email=row["email"],
        twitter_handle=row["twitter_handle"],
        location_hint=row["location_hint"] or "",
    )
