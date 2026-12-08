from datetime import date

import pytest

from radar.config import Config
from radar.sample import sample_jobs
from radar.store import Store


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
    from radar.pipeline import refresh_perfect_flags

    for j in sample_jobs(date(2026, 12, 11)):
        store.upsert_seen(j)
    refresh_perfect_flags(store, cfg)
    return store


@pytest.fixture(autouse=True)
def no_live_sources(monkeypatch):
    """Tests never hit the network: start every test with an empty source registry."""
    from radar import sources

    monkeypatch.setattr(sources, "REGISTRY", {})
    import socket

    def guard(*a, **k):
        raise RuntimeError("network access in tests")

    monkeypatch.setattr(socket.socket, "connect", guard)
