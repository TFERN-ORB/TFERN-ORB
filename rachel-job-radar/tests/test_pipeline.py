from radar.emailer import DryRunSender
from radar.pipeline import build_digest, run_daily, send_digest
from radar import sources


def test_dry_run_alert_does_not_mark(seeded, cfg, tmp_path):
    res = run_daily(seeded, cfg, DryRunSender(tmp_path), dry_run=True)
    assert len(res["alerts"]) == 1
    html = (tmp_path / [p.name for p in tmp_path.iterdir()][0]).read_text()
    assert "Perfect match: [SAMPLE] Senior Partnerships Manager at Example Women's Health Co" in html
    assert seeded.pending_alerts()  # still pending: dry run marks nothing


def test_live_alert_marks_once(seeded, cfg, tmp_path):
    run_daily(seeded, cfg, DryRunSender(tmp_path), dry_run=False)
    assert not seeded.pending_alerts()
    assert run_daily(seeded, cfg, DryRunSender(tmp_path), dry_run=False)["alerts"] == []


def test_digest_order_and_exclusions(seeded, cfg):
    d = build_digest(seeded, cfg)
    assert [j.employer for j in d.perfect] == ["Example Women's Health Co"]
    assert [j.employer for j in d.strong] == ["Example Running App", "Example Education Trust"]
    assert all("Bank" not in j.employer for j in d.perfect + d.strong)
    # sample employers are fictional, so every brand we actively check is "quiet"
    from radar.sources.brands import FETCHERS

    known = [b["name"] for b in cfg.brands if b["ats"] in FETCHERS]
    assert d.quiet_brands == known and {"Strava", "Flo Health", "Peppy"} <= set(known)


def test_digest_marks_sent(seeded, cfg, tmp_path):
    send_digest(seeded, cfg, DryRunSender(tmp_path), dry_run=False)
    assert build_digest(seeded, cfg).total == 0


def test_failing_source_does_not_kill_run(store, cfg, tmp_path, monkeypatch):
    def boom(cfg, ctx):
        raise RuntimeError("down")
        yield

    monkeypatch.setitem(sources.REGISTRY, "greenhouse", boom)
    res = run_daily(store, cfg, DryRunSender(tmp_path), dry_run=True)
    assert "greenhouse" in res["errors"]
    assert store.recent_runs("daily")[0]["ok"] == 0


def test_email_links_go_straight_to_each_role(seeded):
    """Tom, 2026-12-09: results must link directly to the role."""
    import re

    from radar.emailer import render_alert

    jobs = seeded.query("1=1")
    jobs[0].apply_url = jobs[0].url.rstrip("/") + "/apply"   # a separate application form
    jobs[1].apply_url = None
    html = render_alert(jobs[:2]).html
    hrefs = re.findall(r'href="([^"]+)"', html)
    for j in jobs[:2]:
        assert hrefs.count(j.url) >= 2              # title and "View the role"
    assert jobs[0].apply_url in hrefs and "View the role" in html
    assert html.count(">Apply</a>") == 1           # only where it differs from the role page


def test_cc_and_bcc_come_from_env(seeded, cfg, monkeypatch, tmp_path):
    from pathlib import Path

    from radar.emailer import DryRunSender, render_digest
    from radar.pipeline import build_digest

    monkeypatch.setenv("CC_EMAIL", "copy@example.com, second@example.com")
    monkeypatch.setenv("BCC_EMAIL", "")
    email = render_digest(build_digest(seeded, cfg))
    assert email.to == ["rachelbostock19@gmail.com"]
    assert email.cc == ["copy@example.com", "second@example.com"] and email.bcc == []
    text = Path(DryRunSender(tmp_path).send(email)).read_text()
    assert "Cc: copy@example.com, second@example.com" in text and "Bcc: -" in text
