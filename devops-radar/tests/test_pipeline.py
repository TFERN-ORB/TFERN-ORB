from devops_radar import sources
from devops_radar.emailer import DryRunSender
from devops_radar.pipeline import build_digest, run_daily, send_digest


def test_dry_run_alert_does_not_mark(seeded, cfg, tmp_path):
    res = run_daily(seeded, cfg, DryRunSender(tmp_path), dry_run=True)
    assert len(res["alerts"]) == 1
    html = next(tmp_path.glob("alert-*.html")).read_text(encoding="utf-8")
    # AKS named, Terraform, no AWS/GCP, pay stated over the floor: the £85-95k perm role and
    # the £600/day contract (both allowed, Tom 2026-12-11), in one combined email
    assert "Subject: 2 strong matches: [SAMPLE] Senior Platform Engineer (Azure) at Example Payments Ltd" in html
    assert "[SAMPLE] DevOps Engineer – AKS migration" in html
    assert seeded.pending_alerts()  # still pending: dry run marks nothing


def test_live_alert_marks_once(seeded, cfg, tmp_path):
    run_daily(seeded, cfg, DryRunSender(tmp_path), dry_run=False)
    assert not seeded.pending_alerts()
    assert run_daily(seeded, cfg, DryRunSender(tmp_path), dry_run=False)["alerts"] == []


def test_digest_order_and_exclusions(seeded, cfg):
    d = build_digest(seeded, cfg)
    assert [j.employer for j in d.strong] == ["Example Payments Ltd", "Example Retail Group"]
    assert [j.employer for j in d.matches] == ["Example Media Co", "Example Health Trust"]
    assert all("Recruiters" not in j.employer for j in d.strong + d.matches)


def test_digest_marks_sent_once(seeded, cfg, tmp_path):
    send_digest(seeded, cfg, DryRunSender(tmp_path), dry_run=False)
    assert build_digest(seeded, cfg).total == 0


def test_empty_digest_is_never_sent(store, cfg, tmp_path):
    out = tmp_path / "out"
    res = send_digest(store, cfg, DryRunSender(out), dry_run=False)
    assert res["output"] == "nothing to send" and not out.exists()


def test_failing_source_does_not_kill_run(store, cfg, tmp_path, monkeypatch):
    def boom(cfg, ctx):
        raise RuntimeError("down")
        yield

    monkeypatch.setitem(sources.REGISTRY, "greenhouse", boom)
    res = run_daily(store, cfg, DryRunSender(tmp_path), dry_run=True)
    assert "greenhouse" in res["errors"]
    assert store.recent_runs("daily")[0]["ok"] == 0


def test_email_links_go_straight_to_each_role(seeded):
    import re

    from devops_radar.emailer import render_alert

    jobs = seeded.query("rejected_reason IS NULL")
    jobs[0].apply_url = jobs[0].url.rstrip("/") + "/apply"   # a separate application form
    jobs[1].apply_url = None
    html = render_alert(jobs[:2]).html
    hrefs = re.findall(r'href="([^"]+)"', html)
    for j in jobs[:2]:
        assert hrefs.count(j.url) >= 2              # title and "Open the role"
    assert jobs[0].apply_url in hrefs and "Open the role" in html
    assert html.count(">Apply</a>") == 1           # only where it differs from the role page


def test_cards_show_evidence_pay_and_type(seeded, cfg):
    from devops_radar.emailer import render_digest

    html = render_digest(build_digest(seeded, cfg)).html
    assert "Azure Kubernetes Service (AKS) across two regions" in html          # AKS line quoted
    assert "Write and review Terraform modules for all Azure infrastructure." in html
    assert "£85k–£95k" in html and "£600/day" in html and "Contract" in html
    assert "Salary not stated" in html and "(salary not stated)" not in html   # flagged once
    assert "Remote (UK) &middot; Remote (UK)" not in html
    assert "AKS (inferred" in html                                              # marked


def test_digest_has_no_emoji(seeded, cfg):
    import re

    from devops_radar.emailer import render_alert, render_digest

    for email in (render_digest(build_digest(seeded, cfg)), render_alert(seeded.pending_alerts())):
        assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", email.subject + email.html)


def test_addresses_come_from_env(seeded, cfg, monkeypatch, tmp_path):
    from pathlib import Path

    from devops_radar.emailer import render_digest

    monkeypatch.setenv("CC_EMAIL", "copy@example.com, second@example.com")
    email = render_digest(build_digest(seeded, cfg))
    assert email.to == ["devops-reader@example.com"]
    assert email.cc == ["copy@example.com", "second@example.com"] and email.bcc == []
    text = Path(DryRunSender(tmp_path).send(email)).read_text()
    assert "Cc: copy@example.com, second@example.com" in text and "Bcc: -" in text


def test_no_recipient_refuses_live_send(seeded, cfg, monkeypatch):
    import pytest

    from devops_radar.emailer import GmailSender, SendError, render_digest

    monkeypatch.delenv("RECIPIENT_EMAIL")
    email = render_digest(build_digest(seeded, cfg))
    with pytest.raises(SendError, match="RECIPIENT_EMAIL"):
        GmailSender("i", "s", "r", session=object()).send(email)
