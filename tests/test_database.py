import os
import tempfile

import pytest
from k8s_speaker_scout.database import (
    get_stats,
    get_unsent_candidates,
    init_db,
    mark_candidates_sent,
    upsert_candidate,
)
from k8s_speaker_scout.models.candidate import SpeakerCandidate


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "test.db")
    init_db(path)
    return path


def make_candidate(name="Jane Smith", talk="Kubernetes 101"):
    return SpeakerCandidate(
        name=name,
        event_name="Test Event",
        talk_title=talk,
        source_url="https://example.com",
        bio_raw="Based in London.",
        location_hint="london",
    )


def test_insert_new(db_path):
    c = make_candidate()
    assert upsert_candidate(db_path, c) is True


def test_duplicate_rejected(db_path):
    c = make_candidate()
    upsert_candidate(db_path, c)
    assert upsert_candidate(db_path, c) is False


def test_get_unsent(db_path):
    upsert_candidate(db_path, make_candidate())
    unsent = get_unsent_candidates(db_path)
    assert len(unsent) == 1


def test_mark_sent(db_path):
    c = make_candidate()
    upsert_candidate(db_path, c)
    mark_candidates_sent(db_path, [c.dedup_key])
    assert get_unsent_candidates(db_path) == []


def test_stats(db_path):
    upsert_candidate(db_path, make_candidate("Alice", "Talk A"))
    upsert_candidate(db_path, make_candidate("Bob", "Talk B"))
    stats = get_stats(db_path)
    assert stats["total_candidates"] == 2
    assert stats["unsent"] == 2
