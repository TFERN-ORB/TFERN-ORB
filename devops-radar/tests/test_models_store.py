from datetime import date, datetime, timezone

from devops_radar.models import Job, make_job_id


def _job(**kw):
    base = dict(source="greenhouse", url="https://x/1", employer="Strava", title="Account Manager",
                location_raw="London")
    base.update(kw)
    return Job(**base)


def test_id_ignores_suffixes_and_contract_notes():
    a = make_job_id("Strava Ltd", "Account Manager (12-month FTC)", "London")
    b = make_job_id("strava", "Account  Manager", "london")
    assert a == b


def test_roundtrip(store):
    j = _job(salary_min=55000, salary_stated=True, closing_date=date(2027, 1, 5), raw_json={"a": 1})
    store.upsert_seen(j)
    got = store.get(j.id)
    assert got.salary_min == 55000 and got.salary_stated is True
    assert got.closing_date == date(2027, 1, 5) and got.raw_json == {"a": 1}
    assert got.first_seen_at is not None


def test_upsert_keeps_history_and_sent_flags(store):
    j = _job()
    store.upsert_seen(j, now=datetime(2026, 12, 1, tzinfo=timezone.utc))
    stored = store.get(j.id)
    stored.fit_score = 80
    stored.digest_sent_at = datetime(2026, 12, 4, tzinfo=timezone.utc)
    store.save(stored)

    again, is_new = store.upsert_seen(_job(description_text="updated"), now=datetime(2026, 12, 8, tzinfo=timezone.utc))
    assert not is_new
    assert again.first_seen_at.day == 1 and again.last_seen_at.day == 8
    assert again.fit_score == 80 and again.digest_sent_at is not None
    assert again.description_text == "updated"


def test_ats_record_beats_job_board(store):
    store.upsert_seen(_job(url="https://boards.greenhouse.io/strava/1"))
    merged, _ = store.upsert_seen(_job(source="adzuna", url="https://adzuna/xyz"))
    assert merged.source == "greenhouse" and merged.url.startswith("https://boards.greenhouse")
    assert store.url_seen("https://adzuna/xyz")


def test_migrations_idempotent(tmp_path):
    from devops_radar.store import MIGRATIONS, Store

    Store(tmp_path / "a.db").close()
    s = Store(tmp_path / "a.db")
    assert s.conn.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
