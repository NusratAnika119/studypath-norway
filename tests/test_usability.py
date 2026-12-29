"""Tests written while testing the app as real users. Each one is a problem a user hit."""
from datetime import date

from app import planner

TODAY = date(2026, 12, 22)


def plan(cit="Bangladesh", edu=None, **kw):
    return planner.build_plan(cit, edu or cit, kw.pop("cities", []), today=TODAY, **kw)


def test_typo_in_country_gets_a_suggestion():
    assert planner.check_country("Bangaldesh") == (False, "Bangladesh")
    assert planner.check_country("Bangla") == (False, "Bangladesh")
    assert planner.check_country("usa") == (True, None)
    w = plan("Bangladesh", "Bangaldesh", applicant_type="abroad")["warnings"]
    assert w and w[0]["suggestion"] == "Bangladesh" and w[0]["field"] == "educationCountry"


def test_correct_input_gives_no_warnings():
    assert plan(applicant_type="abroad", english_test="ielts", english_score=6.5)["warnings"] == []


def test_ielts_score_typed_as_toefl_is_caught():
    p = plan(applicant_type="abroad", english_test="toefl", english_score=6.5)
    assert "IELTS" in p["warnings"][0]["text"]
    assert all(u["meets"] is None for u in p["english"]["per_university"])  # no false "below minimum"


def test_impossible_scores_are_caught():
    assert planner.score_problem("ielts", 75)
    assert planner.score_problem("pte", 5)
    assert planner.score_problem("ielts", 7) is None


def test_missed_deadline_is_explained():
    unis = {u["id"]: u for u in plan(applicant_type="abroad")["universities"]}
    assert unis["uio"]["missed"] == {"date": "2026-12-01", "intake": "August 2027"}
    assert unis["uio"]["starts"] == "August 2028"
    assert unis["bi"]["missed"] is None


def test_old_deadlines_are_not_called_missed():
    # 15 April 2026 was for August 2026, which has already started: nothing to warn about.
    assert all(u["missed"] is None for u in plan("India", applicant_type="resident", permit_type="work")["universities"])


def test_next_deadline_summary():
    nd = plan(applicant_type="abroad")["next_deadline"]
    assert nd["date"] == "2027-03-01" and nd["starts"] == "August 2027"
    assert plan(applicant_type="abroad", level="phd")["next_deadline"] is None


def test_phd_abroad_gets_work_permit_not_study_permit_money_rule():
    p = plan("Nigeria", applicant_type="abroad", level="phd")["permit"]
    assert "funds_per_year_nok" not in p and p["udi_country_url"] is None
    assert "Work permit" in p["headline"]


def test_single_course_abroad_is_not_told_to_get_a_study_permit():
    p = plan("USA", applicant_type="abroad", level="single")
    assert p["permit"]["needs_study_permit"] is None and "funds_per_year_nok" not in p["permit"]
    assert all(u["tuition"]["amount_nok"] in (None, 0) for u in p["universities"])


def test_more_country_names_work():
    for name in ("Czech Republic", "Türkiye", "Kosovo", "Bolivia", "UAE", "Holland"):
        assert planner.check_country(name)[0], name
    assert planner.guess_applicant_type("Czech Republic", False) == "eu"


def test_subject_gives_programme_links():
    p = plan(applicant_type="abroad", subject="Computer Science")
    assert p["subject"] == "Computer Science" and p["top_programmes"]
    uib = next(u for u in p["universities"] if u["id"] == "uib")
    assert "study_level=master" in uib["programmes"]["list_url"]
    assert any(m["name"] == "Informatics" for m in uib["programmes"]["matches"])


def test_related_programmes_when_no_exact_name():
    # OsloMet has no master called "Electrical Engineering", but ACIT has related specialisations.
    names = [m["name"] for m in planner.match_programmes("Electrical Engineering", "oslomet")]
    assert "Electronics and Biomedical Systems (ACIT)" in names and "Robotics and Control (ACIT)" in names


def test_exact_match_comes_first():
    m = planner.match_programmes("Cyber Security")
    assert m[0]["name"] == "Cyber Security (ACIT)" and m[0]["match"] == "exact"


def test_unknown_subject_gives_no_fake_matches():
    assert planner.match_programmes("Basket weaving") == []


def test_every_programme_has_an_official_link():
    for pr in planner.programmes_data()["programmes"]:
        assert pr["url"].startswith("https://") and pr["uni"] in {"uio", "oslomet", "uib", "nmbu", "bi"}


def test_business_school_warns_for_non_business_subject():
    bi = lambda s: next(u for u in plan(applicant_type="abroad", subject=s)["universities"] if u["id"] == "bi")
    assert bi("Nursing")["programmes"]["notes"]
    assert bi("Finance")["programmes"]["notes"] == []


def test_english_bachelor_warning_for_uib():
    uib = next(u for u in plan("Germany", applicant_type="eu", level="bachelor")["universities"] if u["id"] == "uib")
    assert any("Norwegian" in n for n in uib["programmes"]["notes"])
    uio = next(u for u in plan("Germany", applicant_type="eu", level="bachelor")["universities"] if u["id"] == "uio")
    assert [m["name"] for m in uio["programmes"]["matches"]] == ["Technology Systems: Science and Engineering"]


def test_no_subject_still_works():
    p = plan(applicant_type="abroad")
    assert p["subject"] is None and all(u["programmes"]["matches"] == [] for u in p["universities"])


def test_school_without_the_subject_goes_last():
    p = plan(applicant_type="abroad", subject="Nursing")
    ids = [u["id"] for u in p["universities"]]
    assert p["universities"][-1]["subject_mismatch"] and ids.index("bi") > ids.index("uio")
    assert p["next_deadline"]["university"] != "BI Norwegian Business School"
