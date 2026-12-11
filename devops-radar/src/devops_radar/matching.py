"""The matching engine (SPEC.md §1, §5 step 3): read a role's description and decide.

`evaluate(job, cfg)` recomputes every judged field from scratch (title rule, agency, AKS and
Terraform evidence, AWS/GCP judgement, location, seniority, pay, perm/contract, watch-out, fit),
so a rule change applies to every stored role on the next run. Evidence is quoted from the
description as written: one line (or sentence) per fact, trimmed around the match.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from devops_radar.config import Config
from devops_radar.filters import (_word_in, apply_agency_filter, excluded_reason, meets_pay_floor,
                                  priority_reasons, rule_reason)
from devops_radar.models import Job
from devops_radar.sources.common import location_flags

MAX_QUOTE = 240

# --- lines and quotes -------------------------------------------------------------------------
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'])")
_BULLET = re.compile(r"\s*[•●▪◦·]\s+")


def lines_of(text: str) -> list[str]:
    """Description -> lines: block breaks first, then bullets, then sentences."""
    out: list[str] = []
    for block in (text or "").splitlines():
        for part in _BULLET.split(block):
            part = part.strip(" \t-*–")
            if not part:
                continue
            out.extend(s.strip() for s in _SENT.split(part) if s.strip())
    return out


def quote(line: str, start: int, end: int) -> str:
    """The line, or a window of it around [start, end) if it is long."""
    line = re.sub(r"\s+", " ", line).strip()
    if len(line) <= MAX_QUOTE:
        return line
    mid = (start + end) // 2
    lo = max(0, mid - MAX_QUOTE // 2)
    hi = min(len(line), lo + MAX_QUOTE)
    lo = max(0, hi - MAX_QUOTE)
    # snap to word boundaries
    if lo > 0:
        lo = line.find(" ", lo) + 1 or lo
    if hi < len(line):
        hi = line.rfind(" ", 0, hi) or hi
    return ("…" if lo > 0 else "") + line[lo:hi].strip() + ("…" if hi < len(line) else "")


def _term_re(term: str, case_sensitive: bool) -> re.Pattern:
    body = re.escape(term).replace(r"\ ", r"[\s-]+")
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", 0 if case_sensitive else re.I)


@dataclass
class Terms:
    aks: list[re.Pattern]
    kubernetes: list[re.Pattern]
    terraform: list[re.Pattern]
    azure: list[re.Pattern]
    other: list[re.Pattern]
    multi: list[re.Pattern]


def terms(criteria: dict[str, Any]) -> Terms:
    cs = {t.lower() for t in criteria.get("case_sensitive_terms", [])}
    upper = {t.lower(): t for t in criteria.get("case_sensitive_terms", [])}

    def pats(words: list[str]) -> list[re.Pattern]:
        return [_term_re(upper.get(w.lower(), w), w.lower() in cs) for w in words]

    return Terms(
        aks=[re.compile(r"(?<![A-Za-z0-9])AKS(?![A-Za-z0-9])"),
             re.compile(r"azure\s+kubernetes\s+services?", re.I)],
        kubernetes=pats(criteria.get("kubernetes_terms", ["kubernetes", "k8s"])),
        terraform=pats(criteria.get("terraform_terms", ["terraform"])),
        azure=pats([w for w in criteria.get("azure_terms", ["azure"]) if w.lower() != "aks"]),
        other=pats(criteria.get("other_cloud_terms", [])),
        multi=pats(criteria.get("multi_cloud_phrases", [])),
    )


def find_first(lines: list[str], patterns: list[re.Pattern], prefer: Optional[list[re.Pattern]] = None
               ) -> Optional[str]:
    """Quote of the first line matching any pattern; a line that also matches `prefer` wins."""
    hits = []
    for ln in lines:
        for p in patterns:
            m = p.search(ln)
            if m:
                hits.append((ln, m))
                break
    if not hits:
        return None
    if prefer:
        for ln, m in hits:
            if any(q.search(ln) for q in prefer):
                return quote(ln, m.start(), m.end())
    ln, m = hits[0]
    return quote(ln, m.start(), m.end())


def count(text: str, patterns: list[re.Pattern]) -> int:
    """Mentions in the text. Overlapping or adjacent terms count once ("Azure DevOps",
    "AWS Lambda" are one mention each)."""
    spans: list[tuple[int, int]] = []
    for p in patterns:
        spans += [m.span() for m in p.finditer(text)]
    spans.sort()
    n, end = 0, -1
    for s, e in spans:
        if s > end + 1 or end < 0:
            n += 1
            end = e
        else:
            end = max(end, e)
    return n


# --- AWS / GCP judgement ----------------------------------------------------------------------
_NICE = re.compile(r"\b(nice[- ]to[- ]have|desirable|bonus|a plus|advantageous|an advantage|"
                   r"beneficial|preferred|ideally|exposure to|familiarity|would be great|"
                   r"not essential|not required|optional)\b", re.I)
_REQUIRED = re.compile(r"\b(essential|required|requirements?|must[- ]haves?|must|you will have|"
                       r"you'll have|you will need|you'll need|what you'll bring|what we're looking for|"
                       r"proven|strong experience|extensive experience|expert|hands-on experience)\b", re.I)
_HEADER_MAX = 60


@dataclass
class CloudVerdict:
    reject: Optional[str] = None           # reason, if AWS/GCP rules the role out
    evidence: Optional[str] = None         # the line naming AWS/GCP (allowed or not)
    other: int = 0
    azure: int = 0


def judge_clouds(lines: list[str], text: str, t: Terms, criteria: dict[str, Any]) -> CloudVerdict:
    v = CloudVerdict(other=count(text, t.other), azure=count(text, t.azure + t.aks))
    for ln in lines:
        for p in t.multi:
            m = p.search(ln)
            if m:
                return CloudVerdict("multi-cloud role", quote(ln, m.start(), m.end()), v.other, v.azure)
    if not v.other:
        return v
    section = "none"
    first_other = None
    for ln in lines:
        if len(ln) <= _HEADER_MAX and not any(p.search(ln) for p in t.other):
            if _NICE.search(ln):
                section = "nice"
            elif _REQUIRED.search(ln):
                section = "required"
        m = next((mm for p in t.other if (mm := p.search(ln))), None)
        if not m:
            continue
        q = quote(ln, m.start(), m.end())
        first_other = first_other or q
        nice = bool(_NICE.search(ln)) or section == "nice"
        # "Azure or AWS": an alternative, so AWS itself is not required
        alternative = any(p.search(ln) for p in t.azure + t.aks) and re.search(r"\bor\b|/", ln)
        required = not nice and not alternative and (bool(_REQUIRED.search(ln)) or section == "required")
        if required:
            return CloudVerdict("AWS/GCP required", q, v.other, v.azure)
    v.evidence = first_other
    max_n = int(criteria.get("other_cloud_max_mentions", 2))
    ratio = float(criteria.get("azure_to_other_ratio", 3))
    if v.other > max_n or v.azure < ratio * v.other:
        v.reject = "AWS/GCP is a main part of the stack"
    return v


# --- seniority, location, pay, contract ---------------------------------------------------------
_LEVELS = [  # first match wins
    ("head", r"head of|director|vp|chief"),
    ("principal", r"principal"),
    ("staff", r"staff"),
    ("lead", r"lead|tech lead"),
    ("manager", r"manager"),
    ("senior", r"senior|sr\.?|snr"),
    ("junior", r"junior|jr\.?|graduate|entry level|associate"),
]


def seniority(title: str) -> str:
    t = title.lower()
    for level, rx in _LEVELS:
        if re.search(rf"(?<![a-z])({rx})(?![a-z])", t):
            return level
    return "mid"


_REMOTE_UK = re.compile(r"\b(remote|home[- ]based|work from home|wfh)\b[^.\n]{0,40}\b(uk|united kingdom|"
                        r"england|britain)\b|\b(uk|united kingdom)\b[^.\n]{0,20}\b(remote|home[- ]based)\b", re.I)
_FULLY_REMOTE = re.compile(r"\b(fully remote|100% remote|remote[- ]first|remote working|work remotely|"
                           r"remote role|remote position)\b", re.I)
_HYBRID = re.compile(r"\bhybrid\b|\b\d\s*(?:-\s*\d\s*)?days? (?:a|per) week (?:in|at) (?:the|our)? ?(?:office|london)", re.I)
_ONSITE = re.compile(r"\b(on[- ]?site|office[- ]based|in[- ]office|5 days (?:a|per) week in)\b", re.I)
_EMEA = re.compile(r"\b(emea|europe|european)\b", re.I)
_NON_LONDON_UK = re.compile(r"\b(manchester|edinburgh|bristol|leeds|birmingham|glasgow|cardiff|belfast|"
                            r"newcastle|sheffield|nottingham|liverpool|reading|cambridge|oxford|milton keynes|"
                            r"brighton|southampton|leicester|york|bath|exeter|swindon|guildford)\b", re.I)


@dataclass
class Place:
    ok: bool
    reason: Optional[str] = None
    is_london: bool = False
    is_uk_remote: bool = False
    pattern: str = "unknown"
    vague: bool = False


def judge_location(location: str, text: str) -> Place:
    if not location.strip():   # some boards leave it empty: use the advert itself
        location = "London" if re.search(r"\blondon\b", text, re.I) else ""
    is_uk, is_london, uk_remote = location_flags(location)
    loc_remote = bool(re.search(r"\b(remote|home[- ]based|anywhere)\b", location, re.I))
    desc_uk_remote = bool(_REMOTE_UK.search(text))
    if not uk_remote and (loc_remote or _FULLY_REMOTE.search(text)) and (is_uk or desc_uk_remote):
        uk_remote = True
    if desc_uk_remote and is_uk:
        uk_remote = True
    hybrid = bool(_HYBRID.search(location) or _HYBRID.search(text))
    onsite = bool(_ONSITE.search(location) or _ONSITE.search(text))
    pattern = "hybrid" if hybrid else "remote" if (uk_remote or loc_remote) else "onsite" if onsite else "unknown"
    if is_london:
        return Place(True, None, True, uk_remote, pattern)
    if uk_remote:
        return Place(True, None, False, True, "remote")
    if loc_remote and _EMEA.search(location):
        return Place(False, "remote outside the UK (EMEA/Europe, UK not named)")
    if not is_uk:
        return Place(False, f"not in the UK: '{location[:60]}'" if location else "no UK location")
    if _NON_LONDON_UK.search(location):
        return Place(False, f"outside London and not UK-remote: '{location[:60]}'")
    # "United Kingdom" with no city: London if the advert says so, else kept and flagged
    if re.search(r"\blondon\b", text, re.I):
        return Place(True, None, True, False, pattern)
    return Place(True, None, False, False, pattern, vague=True)


_MONEY = r"£\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(k|K)?"
_RANGE = re.compile(_MONEY + r"(?:\s?(?:-|–|—|to)\s?" + _MONEY + r")?")
_DAY = re.compile(r"\b(per day|a day|p/?d|daily rate|day rate|per diem)\b|/\s?day\b", re.I)
_HOUR = re.compile(r"\b(per hour|an hour|p/?h)\b|/\s?h(ou)?r\b", re.I)
# A £ figure is not pay when these come straight after it ("£2m funding", "£1,000 learning budget")
# or straight before it ("budget of £1,500", "bonus of up to £10k").
_NOT_PAY_AFTER = re.compile(r"^\s?(m|bn|million|billion|funding|raised|revenue|turnover|budget|valuation|"
                            r"allowance|stipend|pension|learning|training|wellbeing|referral|bonus|"
                            r"annual leave|per month|a month|pcm|/\s?month)\b", re.I)
_NOT_PAY_BEFORE = re.compile(r"\b(budget|allowance|bonus|funding|raised|revenue|turnover|stipend|referral|"
                             r"valuation|pension)\b(?:\s+of)?(?:\s+up\s+to)?\s*$", re.I)


def _amount(num: str, k: Optional[str]) -> float:
    v = float(num.replace(",", ""))
    return v * 1000 if k else v


def parse_pay(text: str) -> Optional[tuple[int, Optional[int], str, str]]:
    """First plausible salary or day rate in the text -> (min, max, period, quoted line).
    Annual figures need 20k-500k; day rates 150-3,000 with day wording nearby."""
    for ln in lines_of(text):
        for m in _RANGE.finditer(ln):
            after = ln[m.end(): m.end() + 30]
            before = ln[max(0, m.start() - 30): m.start()]
            ctx = before + " " + after
            if _NOT_PAY_AFTER.match(after) or _NOT_PAY_BEFORE.search(before):
                continue
            lo = _amount(m.group(1), m.group(2))
            hi = _amount(m.group(3), m.group(4) or m.group(2)) if m.group(3) else None
            if hi is not None and hi < lo:
                hi = None
            if _DAY.search(ctx) and 150 <= lo <= 3000:
                return int(lo), int(hi) if hi else None, "daily", quote(ln, m.start(), m.end())
            if _HOUR.search(ctx):
                continue
            if 20000 <= lo <= 500000:
                return int(lo), int(hi) if hi and hi <= 500000 else None, "annual", quote(ln, m.start(), m.end())
    return None


_CONTRACT = re.compile(r"\b(contract (?:role|position|opportunity|assignment)|\d+[- ]month contract|"
                       r"(?:inside|outside) ir35|ir35|day rate|daily rate|freelance|interim|"
                       r"initial \d+ months?)\b", re.I)
_FTC = re.compile(r"\b(fixed[- ]term|ftc|maternity cover|\d+[- ]months? fixed)\b", re.I)
_PERM = re.compile(r"\b(permanent|perm)\b", re.I)


def employment(job: Job, text: str) -> str:
    title = job.title.lower()
    hint = (job.contract_type or "").lower()
    if re.search(r"\b(ftc|fixed[- ]term)\b", title) or "fixed" in hint:
        return "ftc"
    if re.search(r"\bcontract(or)?\b", title) or "contract" in hint or "freelance" in hint:
        return "contract"
    if re.search(r"\bpermanent\b", title) or "permanent" in hint:
        return "perm"
    if job.salary_period == "daily":
        return "contract"
    if _FTC.search(text):
        return "ftc"
    if _CONTRACT.search(text):
        return "contract"
    if _PERM.search(text) or (job.salary_stated and job.salary_period in ("annual", None)):
        return "perm"
    return "unknown"


# --- the whole judgement -------------------------------------------------------------------------
@dataclass
class Verdict:
    reasons: list[str] = field(default_factory=list)   # all failed rules (first one is stored)
    watch: list[str] = field(default_factory=list)


def evaluate(job: Job, cfg: Config) -> Job:
    """Recompute the judged fields of `job` in place and return it."""
    c = cfg.criteria
    text = job.description_text or ""
    lines = lines_of(text)
    t = terms(c)
    v = Verdict()

    # Title and agency (cheap rules).
    job.rejected_reason = None
    job.employer_type = "unknown"
    if r := rule_reason(job, c):
        v.reasons.append(r)
    apply_agency_filter(job, cfg.blocklist)
    if job.rejected_reason:
        v.reasons.append(job.rejected_reason)
    if job.employer_type == "unknown":
        job.employer_type = "in_house"
    if r := excluded_reason(job, cfg.excluded):
        v.reasons.append(r)

    # Stack.
    job.aks_evidence = find_first(lines, t.aks)
    job.aks_inferred = False
    job.terraform_evidence = find_first(lines, t.terraform)
    cv = judge_clouds(lines, text, t, c)
    job.azure_mentions, job.other_cloud_mentions = cv.azure, cv.other
    job.other_cloud_evidence = cv.evidence
    if not job.aks_evidence and not cv.other and cv.azure >= int(c.get("aks_inferred_min_azure", 3)):
        k8s = find_first(lines, t.kubernetes, prefer=t.azure)
        if k8s:
            job.aks_evidence, job.aks_inferred = k8s, True
    if not job.aks_evidence:
        v.reasons.append("no AKS in the description")
    if not job.terraform_evidence:
        v.reasons.append("no Terraform in the description")
    if cv.reject:
        v.reasons.append(f"{cv.reject}: '{(cv.evidence or '')[:100]}'")
    elif cv.other:
        v.watch.append(f"mentions AWS/GCP once in a mainly-Azure stack: \"{(cv.evidence or '')[:120]}\""
                       if cv.other == 1 else
                       f"mentions AWS/GCP {cv.other} times in a mainly-Azure stack: \"{(cv.evidence or '')[:120]}\"")
    if job.aks_inferred:
        v.watch.append("AKS not named: Kubernetes on an Azure-only stack")

    # Location.
    place = judge_location(job.location_raw or "", text)
    if not place.ok:
        v.reasons.append(place.reason or "location")
    job.is_london, job.is_uk_remote = place.is_london, place.is_uk_remote
    if place.pattern != "unknown" or job.work_pattern == "unknown":
        job.work_pattern = place.pattern if place.pattern != "unknown" else job.work_pattern
    if place.vague:
        v.watch.append("location only says UK: check where the office is")

    # Pay, level, contract type.
    if not job.salary_stated:
        pay = parse_pay("\n".join(filter(None, [job.salary_text, text])))
        if pay:
            lo, hi, period, line = pay
            factor = 220 if period == "daily" else 1
            job.salary_min, job.salary_max = lo * factor, (hi * factor if hi else None)
            job.salary_period, job.salary_stated = period, True
            job.salary_text = job.salary_text or line
    job.seniority = seniority(job.title)
    job.employment = employment(job, text)
    if job.employment not in c.get("employment_allowed", ["perm", "contract", "ftc", "unknown"]):
        v.reasons.append(f"contract type: {job.employment}")
    senior = job.seniority in set(c.get("senior_levels", []))
    if job.salary_stated:
        if not meets_pay_floor(job, c) and not senior:
            v.reasons.append(f"pay below the floor for a {job.seniority}-level role ({job.salary_display})")
        elif meets_pay_floor(job, c) and (job.salary_min or 0) and job.salary_max and \
                job.salary_min < (c["salary_floor"] if job.salary_period != "daily" else c["day_rate_floor"] * 220):
            v.watch.append(f"range starts below the floor ({job.salary_display})")
    else:
        v.watch.append("salary not stated")
    if job.employment == "ftc":
        v.watch.append("fixed-term contract")
    if re.search(r"\binside ir35\b", text, re.I):
        v.watch.append("inside IR35")

    job.rejected_reason = v.reasons[0] if v.reasons else None
    job.watch_outs = "; ".join(v.watch[:2]) or None
    prio = priority_reasons(job, c, cfg.brand(job.employer))
    job.fit_reason = ("Priority: " + ", ".join(prio)) if prio else None
    job.fit_score = fit_score(job, c, prio)
    return job


def fit_score(job: Job, c: dict[str, Any], priorities: list[str] | None = None) -> int:
    """Rule-based, for ordering only. Tom's priorities (£100k+, fintech/payments, 10-1000
    staff) add `priority.points` each, so those roles sort first."""
    s = 20
    if job.aks_evidence and not job.aks_inferred:
        s += 20
    elif job.aks_evidence:
        s += 5
    if job.terraform_evidence:
        s += 10
    s -= 5 * min(job.other_cloud_mentions, 2)
    if job.salary_stated and meets_pay_floor(job, c):
        s += 10
    if job.seniority in set(c.get("senior_levels", [])):
        s += 5
    if job.work_pattern in ("hybrid", "remote"):
        s += 5
    pts = (c.get("priority") or {}).get("points") or {}
    for r in priorities or []:
        s += pts.get("pay" if r.startswith("£") else "sector" if r.startswith("fintech") else "size", 0)
    return max(0, min(100, s))
