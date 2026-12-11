from datetime import date

import pytest

from devops_radar.config import Config

# The saved ATS fixtures (tests/fixtures/*) were recorded from Rachel's radar's boards, so their
# roles are account-management titles. Reader tests parse them with these stems; the DevOps
# title family itself is tested against config/criteria.yaml.
RECORDED_FAMILY = ["account manag", "account director", "client service", "client success",
                   "client manag", "customer success", "partnership", "partner manag",
                   "relationship manag", "member relations", "brand partner", "project manag",
                   "delivery manag"]
from devops_radar.sample import sample_jobs
from devops_radar.store import Store


@pytest.fixture
def cfg():
    return Config.load()


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.db")
    yield s
    s.close()


@pytest.fixture
def seeded(store, cfg):
    from devops_radar.pipeline import refresh_matches

    for j in sample_jobs(date(2026, 12, 11)):
        store.upsert_seen(j)
    refresh_matches(store, cfg)
    return store


@pytest.fixture(autouse=True)
def no_live_sources(monkeypatch):
    """Tests never hit the network: start every test with an empty source registry."""
    from devops_radar import sources

    monkeypatch.setattr(sources, "REGISTRY", {})
    import socket

    def guard(*a, **k):
        raise RuntimeError("network access in tests")

    monkeypatch.setattr(socket.socket, "connect", guard)


@pytest.fixture(autouse=True)
def email_env(monkeypatch):
    """Tests never see real addresses or the real go-live switch."""
    monkeypatch.setenv("RECIPIENT_EMAIL", "devops-reader@example.com")
    for k in ("CC_EMAIL", "BCC_EMAIL", "ADMIN_EMAIL", "DEVOPS_RADAR_GO_LIVE", "RADAR_GO_LIVE"):
        monkeypatch.delenv(k, raising=False)
