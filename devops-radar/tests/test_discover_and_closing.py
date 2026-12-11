from devops_radar import sources
from devops_radar.discover import slug_candidates
from devops_radar.emailer import DryRunSender
from devops_radar.models import Job
from devops_radar.pipeline import run_daily


def test_slug_candidates():
    c = slug_candidates("Abercrombie & Fitch")
    assert c[:2] == ["abercrombieandfitch", "abercrombie-and-fitch"]
    assert "abercrombie" in c
    assert slug_candidates("Pip & Nut", ["pipandnut"])[0] == "pipandnut"
    assert slug_candidates("Peloton UK")[0] == "peloton"


def _job(title, sid):
    return Job(source="greenhouse", source_job_id=sid, url=f"https://gh/{sid}", employer="Strava",
               title=title, location_raw="London", status="live")


def test_job_missing_from_board_is_closed(store, cfg, tmp_path, monkeypatch):
    board = [_job("Partnerships Manager", "1"), _job("Account Manager", "2")]

    def fake(cfg, ctx):
        ctx.boards_ok.append(("greenhouse", "Strava"))
        yield from board

    monkeypatch.setitem(sources.REGISTRY, "target_brands", fake)
    run_daily(store, cfg, DryRunSender(tmp_path), dry_run=True)
    assert store.count("status = 'live'") == 2

    board.pop()  # Account Manager taken down
    res = run_daily(store, cfg, DryRunSender(tmp_path), dry_run=True)
    assert res["sources"]["_closed_on_boards"]["closed"] == 1
    assert [j.title for j in store.query("status = 'closed'")] == ["Account Manager"]


def test_failed_board_closes_nothing(store, cfg, tmp_path, monkeypatch):
    def ok(cfg, ctx):
        ctx.boards_ok.append(("greenhouse", "Strava"))
        yield _job("Partnerships Manager", "1")

    def down(cfg, ctx):  # board errored: not in boards_ok, so its jobs stay as they were
        ctx.errors["brand:Strava"] = "timeout"
        return iter(())

    monkeypatch.setitem(sources.REGISTRY, "target_brands", ok)
    run_daily(store, cfg, DryRunSender(tmp_path), dry_run=True)
    monkeypatch.setitem(sources.REGISTRY, "target_brands", down)
    res = run_daily(store, cfg, DryRunSender(tmp_path), dry_run=True)
    assert store.count("status = 'live'") == 1 and "brand:Strava" in res["errors"]
