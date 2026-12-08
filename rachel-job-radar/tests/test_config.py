def test_configs_load(cfg):
    assert cfg.criteria["salary_floor"] == 52000
    assert cfg.criteria["perfect_salary_floor"] == 60000
    names = {b["name"] for b in cfg.brands}
    assert {"Strava", "Flo Health", "Peppy"} <= names
    assert all("sector" in b and "ats" in b for b in cfg.brands)
    assert "on behalf of our client" in cfg.blocklist["recruitment_phrases"]


def test_sector_values_are_valid(cfg):
    from typing import get_args

    from radar.models import Sector

    valid = set(get_args(Sector))
    assert {b["sector"] for b in cfg.brands} <= valid
    assert set(cfg.criteria["perfect_sectors"]) <= valid
