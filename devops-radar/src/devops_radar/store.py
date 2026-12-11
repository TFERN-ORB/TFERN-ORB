"""SQLite store with simple numbered migrations (PRAGMA user_version)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

from devops_radar.models import Job

# Fields the scraper owns: refreshed every time the job is seen again.
SCRAPED_FIELDS = {
    "source", "source_job_id", "url", "apply_url", "employer", "title", "contract_type",
    "description_text", "location_raw", "is_london", "is_uk_remote", "work_pattern",
    "salary_text", "salary_min", "salary_max", "salary_currency", "salary_period",
    "salary_stated", "salary_is_ote", "posted_at", "closing_date", "raw_json",
    "is_target_brand",
}

# Higher wins: the employer's own ATS is the main record (spec §5.3).
SOURCE_PRIORITY = {
    "greenhouse": 100, "lever": 100, "ashby": 100, "workable": 100, "smartrecruiters": 100,
    "workday": 100, "teamtailor": 100, "successfactors": 100, "custom_pages": 90,
    "personio": 100, "recruitee": 100, "oracle": 100,
    "search_xray": 60, "adzuna": 30, "reed": 30,
}

MIGRATIONS: list[str] = [
    # 1: initial schema (SPEC.md §4)
    """
    CREATE TABLE jobs (
        id TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        source_job_id TEXT,
        url TEXT NOT NULL,
        apply_url TEXT,
        employer TEXT NOT NULL,
        employer_type TEXT NOT NULL DEFAULT 'unknown',
        title TEXT NOT NULL,
        contract_type TEXT,
        description_text TEXT NOT NULL DEFAULT '',
        location_raw TEXT NOT NULL DEFAULT '',
        is_london INTEGER,
        is_uk_remote INTEGER,
        work_pattern TEXT NOT NULL DEFAULT 'unknown',
        salary_text TEXT,
        salary_min INTEGER,
        salary_max INTEGER,
        salary_currency TEXT NOT NULL DEFAULT 'GBP',
        salary_period TEXT,
        salary_stated INTEGER NOT NULL DEFAULT 0,
        salary_is_ote INTEGER NOT NULL DEFAULT 0,
        sector TEXT NOT NULL DEFAULT 'unknown',
        is_target_brand INTEGER NOT NULL DEFAULT 0,
        rejected_reason TEXT,
        seniority TEXT,
        employment TEXT NOT NULL DEFAULT 'unknown',
        aks_evidence TEXT,
        aks_inferred INTEGER NOT NULL DEFAULT 0,
        terraform_evidence TEXT,
        azure_mentions INTEGER NOT NULL DEFAULT 0,
        other_cloud_mentions INTEGER NOT NULL DEFAULT 0,
        other_cloud_evidence TEXT,
        fit_score INTEGER,
        fit_reason TEXT,
        watch_outs TEXT,
        is_strong_match INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'unknown',
        live_note TEXT,
        first_seen_at TEXT,
        last_seen_at TEXT,
        last_checked_at TEXT,
        posted_at TEXT,
        closing_date TEXT,
        alert_sent_at TEXT,
        digest_sent_at TEXT,
        raw_json TEXT
    );
    CREATE INDEX idx_jobs_status ON jobs(status);
    CREATE INDEX idx_jobs_digest ON jobs(digest_sent_at);
    CREATE INDEX idx_jobs_source ON jobs(source, source_job_id);

    CREATE TABLE runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        dry_run INTEGER NOT NULL DEFAULT 0,
        ok INTEGER,
        counts_json TEXT,
        errors_json TEXT
    );

    CREATE TABLE seen_urls (
        url TEXT PRIMARY KEY,
        job_id TEXT,
        source TEXT,
        first_seen_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL
    );
    """,
    # 2: X-ray search (phase 5): every paid search, and the job boards it found
    """
    CREATE TABLE xray_searches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT NOT NULL,
        ran_at TEXT NOT NULL,
        deep INTEGER NOT NULL DEFAULT 0,
        results INTEGER NOT NULL DEFAULT 0,
        ats_hits INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX idx_xray_searches_ran ON xray_searches(ran_at);

    CREATE TABLE xray_boards (
        ats TEXT NOT NULL,
        board TEXT NOT NULL,
        employer TEXT NOT NULL,
        first_hit_at TEXT NOT NULL,
        last_hit_at TEXT NOT NULL,
        last_read_at TEXT,
        last_jobs INTEGER,
        last_error TEXT,
        PRIMARY KEY (ats, board)
    );
    """,
]

_BOOL_COLS = {
    "is_london", "is_uk_remote", "salary_stated", "salary_is_ote", "is_target_brand",
    "aks_inferred", "is_strong_match",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _to_db(key: str, value: Any) -> Any:
    if value is None:
        return None
    if key == "raw_json":
        return json.dumps(value, default=str)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _row_to_job(row: sqlite3.Row) -> Job:
    d = dict(row)
    for k in _BOOL_COLS:
        if d.get(k) is not None:
            d[k] = bool(d[k])
    if d.get("raw_json"):
        d["raw_json"] = json.loads(d["raw_json"])
    return Job.model_validate(d)


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.migrate()

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self.conn:
            yield self.conn

    def migrate(self) -> None:
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
            with self.tx() as c:
                c.executescript(sql)
                c.execute(f"PRAGMA user_version = {i}")

    # ---- jobs -----------------------------------------------------------------
    def get(self, job_id: str) -> Optional[Job]:
        row = self.conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _row_to_job(row) if row else None

    def save(self, job: Job) -> None:
        """Write the job exactly as given (insert or replace)."""
        data = {k: _to_db(k, v) for k, v in job.model_dump().items()}
        cols = ", ".join(data)
        marks = ", ".join("?" for _ in data)
        with self.tx() as c:
            c.execute(f"INSERT OR REPLACE INTO jobs ({cols}) VALUES ({marks})", list(data.values()))

    def upsert_seen(self, job: Job, now: Optional[datetime] = None) -> tuple[Job, bool]:
        """Record a job seen by a source. Keeps history, classification and sent flags.

        Returns (stored job, is_new).
        """
        now = now or utcnow()
        existing = self.get(job.id)
        if existing is None:
            job.first_seen_at = job.first_seen_at or now
            job.last_seen_at = now
            self.save(job)
            self._mark_url(job, now)
            return job, True

        merged = existing.model_copy()
        keep_existing_source = SOURCE_PRIORITY.get(existing.source, 0) > SOURCE_PRIORITY.get(
            job.source, 0
        )
        if not keep_existing_source:
            for k in SCRAPED_FIELDS:
                v = getattr(job, k)
                if v not in (None, "", False):
                    setattr(merged, k, v)
        if job.status == "live":  # seen on a live board again (re-opened roles too)
            merged.status = "live"
        merged.last_seen_at = now
        self.save(merged)
        self._mark_url(job, now)
        return merged, False

    def _mark_url(self, job: Job, now: datetime) -> None:
        with self.tx() as c:
            c.execute(
                """INSERT INTO seen_urls (url, job_id, source, first_seen_at, last_seen_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(url) DO UPDATE SET last_seen_at = excluded.last_seen_at""",
                (job.url, job.id, job.source, now.isoformat(), now.isoformat()),
            )

    def url_seen(self, url: str) -> bool:
        return self.conn.execute("SELECT 1 FROM seen_urls WHERE url = ?", (url,)).fetchone() is not None

    def query(self, where: str = "1=1", params: Iterable[Any] = (), order: str = "") -> list[Job]:
        sql = f"SELECT * FROM jobs WHERE {where}" + (f" ORDER BY {order}" if order else "")
        return [_row_to_job(r) for r in self.conn.execute(sql, list(params))]

    def pending_alerts(self) -> list[Job]:
        return self.query(
            "is_strong_match = 1 AND status = 'live' AND alert_sent_at IS NULL "
            "AND rejected_reason IS NULL",
            order="fit_score DESC",
        )

    def digest_candidates(self, min_fit: int) -> list[Job]:
        return self.query(
            "status = 'live' AND rejected_reason IS NULL AND digest_sent_at IS NULL "
            "AND fit_score >= ?",
            (min_fit,),
            order="is_strong_match DESC, fit_score DESC, first_seen_at DESC",
        )

    def closing_soon(self, today: date, days: int) -> list[Job]:
        return self.query(
            "status = 'live' AND digest_sent_at IS NOT NULL AND closing_date IS NOT NULL "
            "AND closing_date >= ? AND closing_date <= ?",
            (today.isoformat(), (today + timedelta(days=days)).isoformat()),
            order="closing_date ASC",
        )

    def close_missing(self, source: str, employer: str, seen_ids: set[str],
                      now: Optional[datetime] = None) -> int:
        """A board fetched fine but no longer lists these jobs: they are closed (spec 5.6)."""
        now = now or utcnow()
        live = self.conn.execute(
            "SELECT id FROM jobs WHERE source = ? AND employer = ? AND status = 'live'",
            (source, employer)).fetchall()
        gone = [r[0] for r in live if r[0] not in seen_ids]
        with self.tx() as c:
            c.executemany("UPDATE jobs SET status = 'closed', last_checked_at = ? WHERE id = ?",
                          [(now.isoformat(), i) for i in gone])
        return len(gone)

    def mark(self, job_ids: Iterable[str], field: str, when: Optional[datetime] = None) -> None:
        assert field in {"alert_sent_at", "digest_sent_at"}
        when = when or utcnow()
        with self.tx() as c:
            c.executemany(
                f"UPDATE jobs SET {field} = ? WHERE id = ?",
                [(when.isoformat(), i) for i in job_ids],
            )

    def employers_seen_since(self, since: datetime) -> set[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT employer FROM jobs WHERE first_seen_at >= ? AND rejected_reason IS NULL",
            (since.isoformat(),),
        )
        return {r[0] for r in rows}

    def count(self, where: str = "1=1", params: Iterable[Any] = ()) -> int:
        return self.conn.execute(f"SELECT COUNT(*) FROM jobs WHERE {where}", list(params)).fetchone()[0]

    # ---- runs -----------------------------------------------------------------
    def start_run(self, kind: str, dry_run: bool) -> int:
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO runs (kind, started_at, dry_run) VALUES (?, ?, ?)",
                (kind, utcnow().isoformat(), int(dry_run)),
            )
            return int(cur.lastrowid)

    def finish_run(self, run_id: int, ok: bool, counts: dict, errors: dict) -> None:
        with self.tx() as c:
            c.execute(
                "UPDATE runs SET finished_at = ?, ok = ?, counts_json = ?, errors_json = ? WHERE id = ?",
                (utcnow().isoformat(), int(ok), json.dumps(counts), json.dumps(errors), run_id),
            )

    def last_successful_run(self, kind: str, dry_run: bool = False) -> Optional[datetime]:
        row = self.conn.execute(
            "SELECT finished_at FROM runs WHERE kind = ? AND ok = 1 AND dry_run = ? "
            "ORDER BY id DESC LIMIT 1",
            (kind, int(dry_run)),
        ).fetchone()
        return datetime.fromisoformat(row[0]) if row and row[0] else None

    def recent_runs(self, kind: str, limit: int = 3) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM runs WHERE kind = ? AND finished_at IS NOT NULL ORDER BY id DESC LIMIT ?",
            (kind, limit),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["counts"] = json.loads(d.pop("counts_json") or "{}")
            d["errors"] = json.loads(d.pop("errors_json") or "{}")
            out.append(d)
        return out

    # ---- X-ray search (phase 5) -------------------------------------------------
    def xray_record_search(self, query: str, deep: bool, results: int, ats_hits: int,
                           now: Optional[datetime] = None) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO xray_searches (query, ran_at, deep, results, ats_hits) "
                      "VALUES (?, ?, ?, ?, ?)",
                      (query, (now or utcnow()).isoformat(), int(deep), results, ats_hits))

    def xray_searches_since(self, since: datetime) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM xray_searches WHERE ran_at >= ?",
                                 (since.isoformat(),)).fetchone()[0]

    def xray_last_ran(self) -> dict[str, str]:
        """query -> when it last ran (ISO text, sorts correctly)."""
        rows = self.conn.execute("SELECT query, MAX(ran_at) FROM xray_searches GROUP BY query")
        return {r[0]: r[1] for r in rows}

    def xray_board(self, ats: str, board: str) -> Optional[dict]:
        row = self.conn.execute("SELECT * FROM xray_boards WHERE ats = ? AND board = ?",
                                (ats, board)).fetchone()
        return dict(row) if row else None

    def xray_hit_board(self, ats: str, board: str, employer: str,
                       now: Optional[datetime] = None) -> None:
        t = (now or utcnow()).isoformat()
        with self.tx() as c:
            c.execute("""INSERT INTO xray_boards (ats, board, employer, first_hit_at, last_hit_at)
                         VALUES (?, ?, ?, ?, ?)
                         ON CONFLICT(ats, board) DO UPDATE SET last_hit_at = excluded.last_hit_at""",
                      (ats, board, employer, t, t))

    def xray_boards_hit_since(self, since: datetime) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM xray_boards WHERE last_hit_at >= ? "
                                 "ORDER BY last_hit_at DESC", (since.isoformat(),))
        return [dict(r) for r in rows]

    def xray_read_board(self, ats: str, board: str, jobs: Optional[int], error: Optional[str],
                        now: Optional[datetime] = None) -> None:
        with self.tx() as c:
            c.execute("UPDATE xray_boards SET last_read_at = ?, last_jobs = ?, last_error = ? "
                      "WHERE ats = ? AND board = ?",
                      ((now or utcnow()).isoformat(), jobs, error, ats, board))
