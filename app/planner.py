"""Builds a personal study plan from verified data.

Everything here is rule-based and comes from app/data/*.json, where every fact
has an official source link and a "checked" date. The AI agent explains the
plan, it never invents requirements, fees or deadlines.
"""

import difflib
import json
import re
from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from . import config

LEVELS = ("bachelor", "master", "phd", "single")
APPLICANT_TYPES = ("nordic", "eu", "resident", "abroad")
PERMIT_TYPES = ("", "permanent", "family", "protection", "work", "study")


@lru_cache
def universities_data() -> dict:
    return json.loads((config.DATA_DIR / "universities.json").read_text(encoding="utf-8"))


@lru_cache
def rules() -> dict:
    return json.loads((config.DATA_DIR / "rules.json").read_text(encoding="utf-8"))


@lru_cache
def programmes_data() -> dict:
    return json.loads((config.DATA_DIR / "programmes.json").read_text(encoding="utf-8"))


@lru_cache
def countries() -> dict:
    return json.loads((config.DATA_DIR / "countries.json").read_text(encoding="utf-8"))


_ALIASES = {"usa": "United States", "us": "United States", "america": "United States", "uk": "United Kingdom",
            "england": "United Kingdom", "great britain": "United Kingdom", "scotland": "United Kingdom",
            "wales": "United Kingdom", "czech republic": "Czechia", "türkiye": "Turkey", "turkiye": "Turkey",
            "côte d'ivoire": "Ivory Coast", "cote d'ivoire": "Ivory Coast", "holland": "Netherlands",
            "the netherlands": "Netherlands", "uae": "United Arab Emirates", "korea": "South Korea",
            "dr congo": "Democratic Republic of the Congo", "drc": "Democratic Republic of the Congo",
            "congo": "Republic of the Congo", "macedonia": "North Macedonia", "bosnia": "Bosnia and Herzegovina",
            "burma": "Myanmar", "persia": "Iran"}

# Allowed overall score range for each English test, so a TOEFL score typed as "6.5" is caught.
SCORE_RANGES = {"ielts": (0, 9), "toefl": (0, 120), "pte": (10, 90)}


def norm_country(country: str) -> str:
    c = (country or "").strip()
    if c.lower() in _ALIASES:
        return _ALIASES[c.lower()]
    for name in countries():
        if name.lower() == c.lower():
            return name
    return c


def check_country(country: str) -> tuple[bool, str | None]:
    """Is this a country we know? If not, suggest the closest name (for typos like 'Bangaldesh')."""
    c = norm_country(country)
    if c in countries():
        return True, None
    names = list(countries())
    lower = {n.lower(): n for n in names}
    # "Starts with" first ('Bangla' -> 'Bangladesh'), then spelling mistakes ('Bangaldesh' -> 'Bangladesh').
    close = [n for n in lower if len(c) >= 3 and n.startswith(c.lower())][:1]
    close = close or difflib.get_close_matches(c.lower(), lower, n=1, cutoff=0.6)
    return False, (lower[close[0]] if close else None)


def score_problem(test: str, score: float | None) -> str | None:
    t = (test or "").lower()
    if t not in SCORE_RANGES or score is None:
        return None
    lo, hi = SCORE_RANGES[t]
    if t == "toefl" and score <= 9:
        return (f"{score:g} looks like an IELTS score, but you chose TOEFL (0 to 120). "
                "Pick IELTS, or type your TOEFL total.")
    if not lo <= score <= hi:
        return f"{t.upper()} overall scores go from {lo} to {hi}. Check the score you typed ({score:g})."
    return None


def cities() -> list[str]:
    return sorted({u["city"] for u in universities_data()["universities"]})


def all_universities() -> list[dict]:
    return universities_data()["universities"]


def get_university(uni_id: str) -> dict | None:
    return next((u for u in all_universities() if u["id"] == uni_id), None)


def guess_applicant_type(citizenship: str, lives_in_norway: bool) -> str:
    c = norm_country(citizenship)
    if c in rules()["nordic"]:
        return "nordic"
    if lives_in_norway:
        return "resident" if c not in rules()["eu_eea_swiss"] else "eu"
    return "eu" if c in rules()["eu_eea_swiss"] else "abroad"


# ---------- Tuition ----------
def fee_status(citizenship: str, applicant_type: str = "", permit_type: str = "", level: str = "master") -> dict:
    c = norm_country(citizenship)
    r = rules()
    if level == "phd":
        return {"pays_tuition": False, "group": "PhD",
                "text": "PhD candidates are employed and paid a salary. There is no tuition fee."}
    if c in r["eu_eea_swiss"] or applicant_type == "nordic":
        return {"pays_tuition": False, "group": "EU/EEA/Swiss or Nordic",
                "text": f"As a citizen of {c} you do not pay tuition at public universities, only a small semester "
                        "fee. Private schools like BI still charge their normal fee."}
    if applicant_type == "resident" and permit_type in r["tuition_exemptions"]["exempt_permits"]:
        label = r["permit_types"][permit_type].lower()
        return {"pays_tuition": False, "group": "Likely exempt",
                "text": f"With a {label} permit you are likely exempt from tuition at public universities. "
                        "You must apply for the exemption, with documents, after you accept an offer."}
    extra = (" You may still qualify for an exemption, so check the list." if applicant_type == "resident" else
             " Some people living in Norway, or with close connections to Norway, can be exempt.")
    return {"pays_tuition": True, "group": "Outside EU/EEA/Switzerland",
            "text": f"As a citizen of {c}, you will normally pay tuition.{extra}"}


# ---------- English ----------
def english_status(education_country: str, test: str = "", score: float | None = None,
                   uni_ids: list[str] | None = None) -> dict:
    """English test check. Exemption depends on WHERE you studied, not on citizenship."""
    c = norm_country(education_country)
    ex = rules()["english_exempt"]
    selected = [get_university(u) for u in (uni_ids or [])] or all_universities()
    selected = [u for u in selected if u]

    if c in ex["upper_secondary_countries"]:
        status, text = "likely_exempt", (f"Upper secondary school in {c} usually means you do not need an English "
                                         "test. You must still upload proof, like your school certificate.")
    elif c in ex["conditional"]:
        status, text = "maybe_exempt", ex["conditional"][c]
    elif c in rules()["nordic"] or c == "Netherlands":
        status, text = "maybe_exempt", ex["nordic_or_netherlands_degree"]
    else:
        status, text = "test_needed", f"Education from {c} usually needs an English test (IELTS, TOEFL or PTE)."

    t = (test or "").lower()
    if score_problem(t, score):
        score = None
    per_uni = []
    for u in selected:
        req = u["english"].get(t) if t in {"ielts", "toefl", "pte"} else None
        per_uni.append({"university": u["name"], "id": u["id"], "requirement": u["english"]["text"],
                        "url": u["english"]["url"], "minimum": req,
                        "meets": (score >= req) if (req is not None and score is not None) else None})
    known = [m["minimum"] for m in per_uni if m["minimum"] is not None]
    ielts_known = [u["english"]["ielts"] for u in selected if u["english"]["ielts"]]
    return {"status": status, "text": text, "your_test": test or None, "your_score": score,
            "highest_minimum": max(known) if known else None,
            "highest_ielts": max(ielts_known) if ielts_known else None,
            "per_university": per_uni, "source": ex["source"], "source_url": ex["url"],
            "national_url": ex["national_url"],
            "note": "English test minimums shown are for master's programmes. Bachelor's level uses the national "
                    "GSU list."}


# ---------- Permit ----------
def permit_status(applicant_type: str, permit_type: str = "", level: str = "master") -> dict:
    pr = rules()["permit_rules"]
    if applicant_type == "nordic":
        out = dict(pr["nordic"])
    elif applicant_type == "eu":
        out = dict(pr["eu"])
    elif applicant_type == "resident":
        key = {"permanent": "resident_other_grounds", "family": "resident_other_grounds",
               "protection": "resident_other_grounds", "work": "resident_work",
               "study": "resident_study"}.get(permit_type, "resident_work")
        out = dict(pr[key])
    else:
        out = dict(pr["abroad"])
        sp = rules()["study_permit"]
        out.update({"funds_per_year_nok": sp["funds_per_year_nok"], "funds_per_month_nok": sp["funds_per_month_nok"],
                    "application_fee_nok": sp["application_fee_nok"], "funds_text": sp["text"], "funds_url": sp["url"]})
        if level == "phd":
            out = {"needs_study_permit": False, "url": out["url"],
                   "headline": "Work permit, not a study permit",
                   "text": ("A PhD position is a paid job, so after you get an offer you apply to UDI for a "
                            "work-related residence permit, not a study permit. The study permit money rule does "
                            "not apply to you.")}
        elif level == "single":
            out = {"needs_study_permit": None, "url": out["url"],
                   "headline": "Single courses usually aren't possible for you",
                   "text": ("Single courses don't give a study permit, and many universities don't accept "
                            "applicants who need one. To study in Norway from abroad, look at a full bachelor's "
                            "or master's programme instead.")}
    return out


def where_to_apply(country: str) -> dict:
    """Where someone applying from this country hands in a residence permit application, and what it costs."""
    w = rules()["where_to_apply"]
    name = norm_country(country)
    code = countries().get(name)
    own = w["by_country"].get(name)
    return {"country": name, "text": w["text"], "fee_text": w["fee_text"], "renewal_text": w["renewal_text"],
            "visa_free_text": w["visa_free_text"], "fees_url": w["fees_url"], "checked": w["checked"],
            "url": w["url"].format(code=code) if code else None,
            "hand_in": own["hand_in"] if own else None, "processed_by": own["processed_by"] if own else None,
            "represented_by": own.get("represented_by") if own else None,
            "notes": own.get("notes") if own else None, "extra_url": own.get("extra_url") if own else None}


def udi_country_url(citizenship: str) -> str | None:
    code = countries().get(norm_country(citizenship))
    return rules()["udi_country_url"].format(code=code) if code else None


# ---------- Deadlines ----------
def _next_deadline(month_day: list[int] | None, today: date) -> date | None:
    if not month_day:
        return None
    m, d = month_day
    dl = date(today.year, m, d)
    return dl if dl >= today else date(today.year + 1, m, d)


def _intake_year(dl: date) -> int:
    """Studies start in August. A deadline in autumn is for the next year's August start."""
    return dl.year + 1 if dl.month >= 9 else dl.year


def _missed(month_day: list[int] | None, today: date) -> dict | None:
    """A deadline that passed this year, while its August start is still ahead (so it hurts to miss it)."""
    if not month_day:
        return None
    dl = date(today.year, *month_day)
    if dl < today and date(_intake_year(dl), 8, 1) > today:
        return {"date": dl.isoformat(), "intake": f"August {_intake_year(dl)}"}
    return None


def _tuition_for(u: dict, fees: dict, level: str = "master") -> dict:
    if fees["group"] == "PhD":
        return {"amount_nok": 0, "text": "No tuition: PhD candidates are paid employees.", "url": u["tuition"]["url"]}
    if fees["pays_tuition"]:
        if level == "single":
            return {"amount_nok": None, "url": u["tuition"]["url"],
                    "text": "Single courses have their own fees, different from full programmes. See the fee page."}
        if level == "bachelor":
            return u.get("bachelor_tuition") or {
                "amount_nok": None, "url": u["tuition"]["url"],
                "text": "Bachelor's fees are set per programme. Where we know it, the fee is shown next to the programme."}
        return u["tuition"]
    if u["type"] == "Private":
        return {"amount_nok": None, "url": u["tuition"]["url"],
                "text": "Private school: everyone pays tuition. Non-EU students pay about 30% more. See the fee page."}
    return {"amount_nok": 0, "url": u["tuition"]["url"],
            "text": "No tuition fee for you at this public university (only a small semester fee)."}


_GENERIC_WORDS = {"engineering", "science", "sciences", "studies", "study", "master", "masters", "bachelor",
                  "msc", "bsc", "degree", "programme", "program", "and", "of", "in", "the", "technology"}


def subject_topics(subject: str) -> set[str]:
    """Which subject areas a free-text subject belongs to, e.g. 'Electrical Engineering' -> {'electrical'}."""
    text = f" {subject.lower()} "
    found = set()
    for topic, words in programmes_data()["topics"].items():
        if any(re.search(rf"\b{re.escape(w)}\b", text) for w in words):
            found.add(topic)
    return found


def match_programmes(subject: str, uni_id: str | None = None, limit: int = 5,
                     pool: list[dict] | None = None) -> list[dict]:
    """Programmes that fit the subject. An exact name match comes first, then related programmes."""
    subject = subject.strip()
    if not subject:
        return []
    s_low = subject.lower()
    topics = subject_topics(subject)
    words = {w for w in re.findall(r"[a-z]+", s_low) if len(w) > 2 and w not in _GENERIC_WORDS}
    out = []
    for p in (pool if pool is not None else programmes_data()["programmes"]):
        if uni_id and p.get("uni", uni_id) != uni_id:
            continue
        name = p["name"].lower()
        exact = s_low in name or (len(name) > 4 and name.split(" (")[0] in s_low)
        shared = topics & set(p["tags"])
        word_hit = any(re.search(rf"\b{w}", name) for w in words)
        main = 2 if p["tags"][0] in topics else 0  # the programme's main subject is the one asked for
        score = (10 if exact else 0) + 2 * len(shared) + main + (1 if word_hit else 0)
        if score:
            out.append({**p, "match": "exact" if exact else "related", "score": score})
    out.sort(key=lambda x: (-x["score"], x["name"]))
    return out[:limit]


def _programmes(u: dict, level: str, subject: str, teaching_language: str, applicant_type: str = "") -> dict:
    """Programmes in the person's subject, plus warnings when the subject or language won't fit."""
    subject = subject.strip()
    list_url = u.get("programmes_master_url") if level == "master" else None
    out = {"list_url": list_url or u["programmes_url"], "focus": u["focus"], "matches": [], "notes": [],
           "mismatch": False, "english_count": None, "english_text": None, "english_url": None,
           "all_url": None, "uni_short": u["id"]}
    in_norway = applicant_type in ("resident", "nordic")
    wants_norwegian = teaching_language in ("norwegian", "both")
    if level in ("bachelor", "master") and (in_norway or wants_norwegian):
        out["all_url"] = u.get("all_programmes_url")
    if subject and level == "master":
        out["matches"] = match_programmes(subject, u["id"])
        if not out["matches"]:
            out["mismatch"] = True
            out["notes"].append(f"We found no English-taught master's here that matches {subject}. "
                                "Browse the full list to be sure.")
    elif level == "bachelor":
        be = u.get("bachelor_english") or {"count": 0, "programmes": [], "text": "", "url": u["programmes_url"]}
        out.update(english_count=be["count"], english_text=be["text"], english_url=be["url"], list_url=be["url"])
        pool = [{**p, "uni": u["id"]} for p in be["programmes"]]
        if teaching_language == "english":
            if not pool:
                out["mismatch"] = True
                out["notes"].append(f"No bachelor's taught in English at {u['name']}. "
                                    "You need Norwegian at B2 level for its programmes.")
            elif subject:
                out["matches"] = match_programmes(subject, u["id"], pool=pool)
                if not out["matches"]:
                    out["mismatch"] = True
                    names = ", ".join(p["name"] for p in pool)
                    out["notes"].append(f"No English-taught bachelor's in {subject} here. In English it offers: {names}.")
            else:
                out["matches"] = [{**p, "match": "english", "score": 0} for p in pool]
        elif subject:
            kw = u.get("subject_keywords")
            if kw and not any(k in subject.lower() for k in kw):
                out["mismatch"] = True
                out["notes"].append(f"{u['name']} is a business school, so it may not offer {subject}.")
    elif subject:
        kw = u.get("subject_keywords")
        if kw and not any(k in subject.lower() for k in kw):
            out["mismatch"] = True
            out["notes"].append(f"{u['name']} is a business school, so it may not offer {subject}.")
    return out


def _card(u: dict, level: str, applicant_type: str, fees: dict, today: date,
          subject: str = "", teaching_language: str = "english") -> dict:
    base = {k: u[k] for k in ("id", "name", "city", "type", "info_url", "notes")}
    base["tuition"] = _tuition_for(u, fees, level)
    base["programmes"] = _programmes(u, level, subject, teaching_language, applicant_type)
    md_for_missed = None
    base["english"] = u["english"]
    if level == "master":
        md = u["master_deadlines"][applicant_type]
        dl = _next_deadline(md["deadline_month_day"], today)
        md_for_missed = md["deadline_month_day"]
        base.update({"apply_via": u["apply_via"], "apply_url": u["apply_url"], "max_choices": u["max_choices"],
                     "portal_opens": md["portal_opens"], "deadline": md["deadline"], "results": md["results"],
                     "deadline_url": md["url"], "documents": u["documents"]})
    elif level == "bachelor":
        b = u["bachelor"]
        route = (u.get("bachelor_english") or {}).get("route") if teaching_language == "english" else None
        if route:
            b = {**b, "apply_via": route["apply_via"], "deadline_text": route["deadline_text"],
                 "deadline_month_day": route["deadline_month_day"], "url": route["url"]}
        dl = _next_deadline(b["deadline_month_day"][applicant_type], today)
        md_for_missed = b["deadline_month_day"][applicant_type]
        base.update({"apply_via": b["apply_via"], "apply_url": b["url"],
                     "max_choices": "See Samordna opptak" if "Samordna" in b["apply_via"] else "See the application page",
                     "portal_opens": "15 October" if route else "1 February", "deadline": b["deadline_text"],
                     "results": "See the application page" if route else "July",
                     "deadline_url": b["url"], "documents": ["Upper secondary diploma and transcripts",
                                                             "Language documentation (Norwegian and/or English)",
                                                             "Passport or ID"],
                     "notes": [b["note"]]})
    elif level == "phd":
        dl = None
        base.update({"apply_via": "Job vacancy (often on Jobbnorge)", "apply_url": u["phd_url"],
                     "max_choices": "Apply to as many positions as you like", "portal_opens": "All year",
                     "deadline": "Each position has its own deadline", "results": "After interviews",
                     "deadline_url": u["phd_url"], "documents": ["CV", "Master's diploma and transcript",
                                                                 "Motivation letter or project description",
                                                                 "References"], "notes": []})
    else:
        dl = None
        base.update({"apply_via": "Søknadsweb (single courses)", "apply_url": u["single_url"],
                     "max_choices": "Courses with free places", "portal_opens": "Varies by semester",
                     "deadline": "See the university's single-course page", "results": "Varies",
                     "deadline_url": u["single_url"], "documents": ["Diploma and transcripts",
                                                                     "Language documentation"], "notes": []})
    base["next_deadline"] = dl.isoformat() if dl else None
    base["days_left"] = (dl - today).days if dl else None
    base["starts"] = f"August {_intake_year(dl)}" if dl else None
    base["missed"] = _missed(md_for_missed, today)
    return base


def deadline_groups(cards: list[dict]) -> list[dict]:
    """All deadlines on one list: same date together, soonest first. Schools without the subject are flagged."""
    groups: dict[str, dict] = {}
    for c in cards:
        if not c.get("next_deadline"):
            continue
        g = groups.setdefault(c["next_deadline"], {"date": c["next_deadline"], "days_left": c["days_left"],
                                                    "starts": c["starts"], "universities": []})
        g["universities"].append({"id": c["id"], "name": c["name"], "fits": not c["subject_mismatch"]})
    out = sorted(groups.values(), key=lambda g: g["date"])
    for g in out:
        g["universities"].sort(key=lambda x: not x["fits"])
        g["all_unfit"] = not any(x["fits"] for x in g["universities"])
    return out


# ---------- Plan ----------
def build_plan(citizenship: str, education_country: str, city_choice: list[str] | None = None,
               english_test: str = "", english_score: float | None = None, today: date | None = None,
               level: str = "master", applicant_type: str = "", permit_type: str = "",
               teaching_language: str = "english", subject: str = "") -> dict:
    today = today or datetime.now(ZoneInfo("Europe/Oslo")).date()
    level = level if level in LEVELS else "master"
    applicant_type = applicant_type if applicant_type in APPLICANT_TYPES else guess_applicant_type(citizenship, False)
    r = rules()
    warnings = []
    for label, value in (("citizenship", citizenship), ("where you studied", education_country)):
        known, suggestion = check_country(value)
        if not known:
            hint = f' Did you mean "{suggestion}"?' if suggestion else ""
            warnings.append({"field": "citizenship" if label == "citizenship" else "educationCountry",
                             "suggestion": suggestion,
                             "text": f'We don\'t recognise "{value.strip()}" ({label}), so parts of this plan '
                                     f"may be too general.{hint}"})
    sp = score_problem(english_test, english_score)
    if sp:
        warnings.append({"field": "englishScore", "suggestion": None, "text": sp})

    wanted = [c.lower() for c in (city_choice or []) if c and c.lower() not in {"all", "anywhere", "norway"}]
    unis = [u for u in all_universities() if not wanted or any(w in u["city"].lower() for w in wanted)]

    fees = fee_status(citizenship, applicant_type, permit_type, level)
    eng = english_status(education_country, english_test, english_score, [u["id"] for u in unis])
    permit = permit_status(applicant_type, permit_type, level)
    permit["udi_country_url"] = (udi_country_url(citizenship)
                                 if applicant_type == "abroad" and level in ("bachelor", "master") else None)
    permit["where"] = where_to_apply(citizenship) if applicant_type == "abroad" and level != "single" else None

    subject = (subject or "").strip()[:80]
    cards = [_card(u, level, applicant_type, fees, today, subject, teaching_language) for u in unis]
    for c in cards:
        c["subject_mismatch"] = c["programmes"]["mismatch"]
    # Schools that probably don't teach the subject go last, then soonest deadline first.
    cards.sort(key=lambda x: (x["subject_mismatch"], x["days_left"] is None, x["days_left"] or 0))

    upcoming = [c for c in cards if c["days_left"] is not None and not c["subject_mismatch"]]
    next_deadline = ({"university": upcoming[0]["name"], "date": upcoming[0]["next_deadline"],
                      "days_left": upcoming[0]["days_left"], "starts": upcoming[0]["starts"]} if upcoming else None)
    deadline_overview = deadline_groups(cards)

    gsu = None
    if level == "bachelor" and applicant_type != "nordic":
        g = r["gsu"]
        own = g["by_country"].get(norm_country(education_country))
        gsu = {"text": g["text"], "url": g["url"], "country": norm_country(education_country),
               "country_text": own["text"] if own else None, "country_url": own["url"] if own else None}

    norwegian_needed = level in ("bachelor", "single") or teaching_language in ("norwegian", "both")
    steps = r["steps_by_level"].get(level, r["steps"])
    if level in ("bachelor", "master") and not permit.get("needs_study_permit"):
        steps = [s for s in steps if "UDI" not in s]

    return {
        "checked": universities_data()["checked"],
        "level": level, "level_info": r["levels"][level],
        "applicant_type": applicant_type, "applicant_label": r["applicant_types"][applicant_type],
        "permit_type": permit_type or None,
        "subject": subject or None,
        "subject_topics": sorted(subject_topics(subject)) if subject else [],
        "top_programmes": ([{k: m[k] for k in ("uni", "name", "url", "match", "note") if k in m}
                            for m in match_programmes(subject, limit=40)
                            if m["uni"] in {u["id"] for u in unis}][:8] if subject and level == "master" else []),
        "national_programmes_url": universities_data()["national_programmes_url"],
        "citizenship": norm_country(citizenship), "education_country": norm_country(education_country),
        "fees": fees, "tuition_rule": r["tuition_rule"], "tuition_exemptions": r["tuition_exemptions"],
        "english": eng,
        "norwegian": r["norwegian_requirement"] if norwegian_needed else None,
        "permit": permit,
        "universities": cards,
        "next_deadline": next_deadline,
        "deadline_overview": deadline_overview,
        "gsu": gsu,
        "warnings": warnings,
        "steps": steps,
        "disclaimer": "Requirements, fees and deadlines change every year. Always confirm on the official page "
                      "before you apply.",
    }
