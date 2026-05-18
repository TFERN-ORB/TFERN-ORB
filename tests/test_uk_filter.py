import pytest
from k8s_speaker_scout.filters.uk_filter import is_uk_speaker
from k8s_speaker_scout.models.candidate import SpeakerCandidate


def make(bio="", location=""):
    return SpeakerCandidate(
        name="Test Person",
        event_name="Test Event",
        talk_title="Test Talk",
        source_url="https://example.com",
        bio_raw=bio,
        location_hint=location,
    )


def test_london_matches():
    assert is_uk_speaker(make(bio="Platform engineer based in London"))


def test_uk_abbreviation_matches():
    assert is_uk_speaker(make(bio="Engineer in the UK working on k8s"))


def test_new_york_no_match():
    assert not is_uk_speaker(make(bio="Software engineer in New York"))


def test_north_yorkshire_no_match():
    assert not is_uk_speaker(make(bio="Developer from North Yorkshire"))


def test_yorkshire_standalone_matches():
    assert is_uk_speaker(make(bio="Proud Yorkshire lad, works in Sheffield"))


def test_edinburgh_matches():
    assert is_uk_speaker(make(bio="DevOps at a startup in Edinburgh"))


def test_no_uk_signal():
    assert not is_uk_speaker(make(bio="Engineer at Google in San Francisco"))


def test_location_hint_set():
    c = make(bio="Works in Bristol doing platform engineering")
    is_uk_speaker(c)
    assert c.location_hint == "bristol"
