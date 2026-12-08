from radar.filters import is_perfect_match, perfect_match_failures
from radar.models import Job


def _perfect(**kw):
    base = dict(source="greenhouse", url="u", employer="Flo Health", title="Partnerships Manager",
                location_raw="London", employer_type="in_house", work_pattern="hybrid",
                salary_min=60000, salary_max=70000, salary_stated=True, sector="womens_health",
                is_sales=False, is_sales_confidence=0.9, fit_score=85, status="live")
    base.update(kw)
    return Job(**base)


def test_perfect(cfg):
    assert is_perfect_match(_perfect(), cfg.criteria)


def test_each_rule_breaks_it(cfg):
    breakers = [
        dict(salary_stated=False), dict(salary_min=58000), dict(work_pattern="remote"),
        dict(sector="media"), dict(employer_type="creative_agency"), dict(fit_score=84),
        dict(is_sales=True), dict(is_sales=None), dict(is_sales_confidence=0.6),
        dict(rejected_reason="agency"),
    ]
    for kw in breakers:
        assert perfect_match_failures(_perfect(**kw), cfg.criteria), kw
