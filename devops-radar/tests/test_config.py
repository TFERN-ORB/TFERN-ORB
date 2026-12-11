def test_configs_load(cfg):
    c = cfg.criteria
    assert (c["salary_floor"], c["day_rate_floor"]) == (70000, 500)      # Tom, 2026-12-11
    assert "senior" in c["senior_levels"] and "lead" in c["senior_levels"]
    assert set(c["employment_allowed"]) >= {"perm", "contract"}           # both
    assert "on behalf of our client" in cfg.blocklist["recruitment_phrases"]
    assert {"Hays", "Harvey Nash", "Hamilton Barnes"} <= set(cfg.blocklist["recruitment_agencies"])
    assert all("ats" in b and "name" in b for b in cfg.brands)


def test_xray_budget_is_its_own(cfg):
    """Shared SerpApi key: this radar has its own monthly cap and never dips into the 15
    searches Rachel's radar keeps in reserve."""
    sc = cfg.sources["search_xray"]
    assert sc["monthly_budget"] == 40 and sc["reserve"] >= 15


def test_no_personal_addresses_in_config(cfg):
    import re

    text = "".join(p.read_text() for p in cfg.config_dir.glob("*.yaml"))
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)


def test_own_db_and_env_names():
    """Own DB at data/radar.db; env overrides can't pick up Rachel's radar's settings."""
    from devops_radar import config

    assert config.DEFAULT_DB.parent.parent.name == "devops-radar" and config.DEFAULT_DB.name == "radar.db"
    src = (config.PROJECT_ROOT / "src" / "devops_radar" / "config.py").read_text()
    assert '"RADAR_DB"' not in src and '"DEVOPS_RADAR_DB"' in src
