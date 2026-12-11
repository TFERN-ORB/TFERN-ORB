"""Phase 10: live senders, tested against a fake HTTP session (no network)."""
import base64
import email as email_lib
import email.policy

import pytest

from devops_radar import emailer
from devops_radar.emailer import Email, GmailSender, ResendSender, SendError, get_sender, live_sender


class Resp:
    def __init__(self, status, payload):
        self.status_code, self._payload = status, payload

    def json(self):
        return self._payload


class FakeHTTP:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return self.responses.pop(0)


def sample():
    return Email(subject="🔥 Hot to trot", html='<p>Hi <a href="https://x.test/job">Role</a></p>',
                 to=["reader@example.com"], cc=["tom@example.com"], bcc=["b@example.com"])


def test_gmail_refreshes_token_then_sends_mime():
    http = FakeHTTP(Resp(200, {"access_token": "AT"}), Resp(200, {"id": "m1"}))
    out = GmailSender("cid", "sec", "rt", session=http).send(sample())
    assert out == "gmail:m1"
    token_url, token_kw = http.calls[0]
    assert token_url == emailer.GMAIL_TOKEN_URL and token_kw["data"]["grant_type"] == "refresh_token"
    send_url, send_kw = http.calls[1]
    assert send_url == emailer.GMAIL_SEND_URL
    assert send_kw["headers"]["Authorization"] == "Bearer AT"
    msg = email_lib.message_from_bytes(policy=email_lib.policy.default, s=base64.urlsafe_b64decode(send_kw["json"]["raw"]))
    assert msg["To"] == "reader@example.com" and msg["Cc"] == "tom@example.com"
    assert msg.get_content_type() == "multipart/alternative"
    parts = [p.get_content_type() for p in msg.iter_parts()]
    assert parts == ["text/plain", "text/html"]
    assert "Role (https://x.test/job)" in msg.get_body(("plain",)).get_content()


def test_gmail_token_reused_for_second_email():
    http = FakeHTTP(Resp(200, {"access_token": "AT"}), Resp(200, {"id": "1"}), Resp(200, {"id": "2"}))
    s = GmailSender("c", "s", "r", session=http)
    s.send(sample()); s.send(sample())
    assert len(http.calls) == 3


def test_gmail_errors_never_include_secrets():
    http = FakeHTTP(Resp(400, {"error": "invalid_grant"}))
    with pytest.raises(SendError) as e:
        GmailSender("cid", "SECRET", "REFRESH", session=http).send(sample())
    assert "SECRET" not in str(e.value) and "REFRESH" not in str(e.value)


def test_resend_payload():
    http = FakeHTTP(Resp(200, {"id": "r1"}))
    out = ResendSender("KEY", "Radar <radar@example.com>", session=http).send(sample())
    assert out == "resend:r1"
    url, kw = http.calls[0]
    assert url == emailer.RESEND_URL and kw["headers"]["Authorization"] == "Bearer KEY"
    assert kw["json"]["cc"] == ["tom@example.com"] and kw["json"]["bcc"] == ["b@example.com"]
    assert "Role" in kw["json"]["text"]


def test_live_sending_needs_go_live_switch(monkeypatch, tmp_path):
    for k in ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN"):
        monkeypatch.setenv(k, "x")
    monkeypatch.delenv("DEVOPS_RADAR_GO_LIVE", raising=False)
    monkeypatch.setenv("RADAR_GO_LIVE", "1")   # Rachel's switch must not count here
    with pytest.raises(SystemExit, match="go live"):
        get_sender(False, tmp_path)
    monkeypatch.setenv("DEVOPS_RADAR_GO_LIVE", "1")
    assert isinstance(get_sender(False, tmp_path), GmailSender)
    assert not isinstance(get_sender(True, tmp_path), GmailSender)


def test_live_sender_picks_provider(monkeypatch):
    for k in ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN", "RESEND_API_KEY", "EMAIL_FROM"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(SystemExit, match="No email credentials"):
        live_sender()
    monkeypatch.setenv("RESEND_API_KEY", "k")
    with pytest.raises(SystemExit, match="EMAIL_FROM"):
        live_sender()
    monkeypatch.setenv("EMAIL_FROM", "radar@example.com")
    assert isinstance(live_sender(), ResendSender)


def test_test_email_goes_to_admin_only(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "tom@example.com")
    t = emailer.test_email(sample())
    assert t.to == ["tom@example.com"] and t.cc == [] and t.bcc == []
    assert t.subject.startswith("[TEST]")


def test_cli_test_email_dry_run(monkeypatch, tmp_path):
    from devops_radar.main import cli
    monkeypatch.setenv("ADMIN_EMAIL", "tom@example.com")
    assert cli(["--out", str(tmp_path), "test-email", "--dry-run"]) == 0
    files = list(tmp_path.glob("test-*.html"))
    assert len(files) == 1
    text = files[0].read_text()
    assert "To: tom@example.com" in text and "devops-reader" not in text.split("-->")[0]


def test_empty_digest_is_not_sent_live(tmp_path):
    from devops_radar.config import Config
    from devops_radar.pipeline import send_digest
    from devops_radar.store import Store

    class Boom:
        def send(self, e):
            raise AssertionError("should not send")

    store = Store(tmp_path / "t.db")
    out = send_digest(store, Config.load(None), Boom(), dry_run=False)
    assert out["output"] == "nothing to send"
