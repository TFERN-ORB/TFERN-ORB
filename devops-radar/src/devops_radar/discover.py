"""Brand discovery: find which public ATS a brand uses by probing likely board slugs.

Prints every hit with sample titles/locations so a human can confirm it is the right
company before it goes into target_brands.yaml (slugs collide: "represent" may be anyone).
"""
from __future__ import annotations

import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Optional

from devops_radar.sources.http import NotFound, PoliteSession


def slug_candidates(name: str, extra: list[str] | None = None) -> list[str]:
    base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = base.replace("&", "and").replace("'", "")
    words = re.findall(r"[a-z0-9]+", base)
    drop = {"uk", "the", "ltd", "limited", "group"}
    core = [w for w in words if w not in drop] or words
    cands = ["".join(core), "-".join(core), "".join(words)]
    if len(core) > 1:
        cands.append(core[0])
    cands += [c + "uk" for c in cands[:1]]
    cands += [c + "careers" for c in cands[:1]]
    out = []
    for c in (extra or []) + cands:
        if c and c not in out:
            out.append(c)
    return out


@dataclass
class Hit:
    ats: str
    slug: str
    total: int
    company: str = ""
    samples: list[str] = field(default_factory=list)


def _gh(region: Optional[str]) -> Callable[[PoliteSession, str], Optional[Hit]]:
    host = "https://boards-api.eu.greenhouse.io" if region else "https://boards-api.greenhouse.io"

    def probe(s: PoliteSession, slug: str) -> Optional[Hit]:
        jobs = s.get_json(f"{host}/v1/boards/{slug}/jobs").get("jobs", [])
        try:
            company = s.get_json(f"{host}/v1/boards/{slug}").get("name", "")
        except Exception:
            company = ""
        return Hit("greenhouse_eu" if region else "greenhouse", slug, len(jobs), company,
                   [f"{j['title']} — {(j.get('location') or {}).get('name', '')}" for j in jobs[:4]])
    return probe


def _lever(region: Optional[str]) -> Callable[[PoliteSession, str], Optional[Hit]]:
    host = "https://api.eu.lever.co" if region else "https://api.lever.co"

    def probe(s: PoliteSession, slug: str) -> Optional[Hit]:
        jobs = s.get_json(f"{host}/v0/postings/{slug}?mode=json")
        if not isinstance(jobs, list):
            return None
        return Hit("lever_eu" if region else "lever", slug, len(jobs), "",
                   [f"{j['text']} — {(j.get('categories') or {}).get('location', '')}" for j in jobs[:4]])
    return probe


def _ashby(s: PoliteSession, slug: str) -> Optional[Hit]:
    jobs = s.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}").get("jobs", [])
    return Hit("ashby", slug, len(jobs), "", [f"{j['title']} — {j.get('location', '')}" for j in jobs[:4]])


def _smartrecruiters(s: PoliteSession, slug: str) -> Optional[Hit]:
    d = s.get_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=4")
    if not d.get("totalFound"):
        return None  # SmartRecruiters answers 200/empty for unknown companies
    c = d["content"]
    return Hit("smartrecruiters", slug, d["totalFound"], (c[0].get("company") or {}).get("name", ""),
               [f"{j['name']} — {(j.get('location') or {}).get('city', '')}" for j in c])


def _workable(s: PoliteSession, slug: str) -> Optional[Hit]:
    d = s.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{slug}")
    jobs = d.get("jobs", [])
    return Hit("workable", slug, len(jobs), d.get("name", ""),
               [f"{j.get('title')} — {j.get('city', '')}" for j in jobs[:4]])


PROBES: dict[str, Callable[[PoliteSession, str], Optional[Hit]]] = {
    "greenhouse": _gh(None), "greenhouse_eu": _gh("eu"), "lever": _lever(None),
    "lever_eu": _lever("eu"), "ashby": _ashby, "smartrecruiters": _smartrecruiters,
    "workable": _workable,
}


def discover_brand(s: PoliteSession, brand: dict[str, Any], slugs_per_ats: int = 4) -> list[Hit]:
    hits: list[Hit] = []
    slugs = slug_candidates(brand["name"], brand.get("slug_hints"))[:slugs_per_ats]
    for ats, probe in PROBES.items():
        for slug in slugs:
            try:
                h = probe(s, slug)
            except NotFound:
                continue
            except Exception:
                continue
            if h is not None:
                hits.append(h)
                break  # first slug that works on this ATS is enough
    return hits


def discover(brands: list[dict[str, Any]], workers: int = 8, delay: float = 0.4) -> dict[str, list[dict]]:
    """Probe all brands. Per-host politeness is enforced by the shared session."""
    s = PoliteSession(delay=delay, retries=1, timeout=15)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda b: (b["name"], discover_brand(s, b)), brands))
    return {name: [asdict(h) for h in hits] for name, hits in results}


def format_report(results: dict[str, list[dict]]) -> str:
    lines = []
    for name, hits in results.items():
        if not hits:
            lines.append(f"✗ {name}: no public Greenhouse/Lever/Ashby/SmartRecruiters/Workable board")
            continue
        for h in hits:
            lines.append(f"✓ {name}: {h['ats']}/{h['slug']} — {h['total']} jobs"
                         + (f" — board name '{h['company']}'" if h["company"] else ""))
            lines += [f"      {x}" for x in h["samples"]]
    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover
    print(json.dumps(slug_candidates("Abercrombie & Fitch")))
