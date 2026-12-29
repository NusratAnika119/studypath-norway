from datetime import date

from app import planner

TODAY = date(2026, 12, 22)


def plan(citizenship="Bangladesh", **kw):
    return planner.build_plan(citizenship, kw.pop("edu", citizenship), kw.pop("cities", []), today=TODAY, **kw)


def test_every_university_has_sources():
    for u in planner.all_universities():
        assert u["info_url"].startswith("https://") and u["apply_url"].startswith("https://")
        assert u["tuition"]["url"].startswith("https://") and u["english"]["url"].startswith("https://")
        for d in u["master_deadlines"].values():
            assert d["url"].startswith("https://")


def test_english_exemption_depends_on_where_you_studied():
    assert planner.english_status("Kenya")["status"] == "likely_exempt"
    assert planner.english_status("usa")["status"] == "likely_exempt"
    assert planner.english_status("Philippines")["status"] == "maybe_exempt"
    e = planner.english_status("Bangladesh", "ielts", 6.0)
    assert e["status"] == "test_needed" and e["highest_minimum"] == 7.0  # NMBU asks for IELTS 7.0
    nmbu = next(x for x in e["per_university"] if x["id"] == "nmbu")
    assert nmbu["minimum"] == 7.0 and nmbu["meets"] is False


def test_no_missing_english_or_deadline_values():
    for u in planner.all_universities():
        for t in ("ielts", "toefl"):
            assert u["english"][t], f"{u['id']} {t}"
        for k, d in u["master_deadlines"].items():
            assert d["deadline_month_day"], f"{u['id']} {k}"


def test_nmbu_programme_fee_shown():
    m = planner.match_programmes("Data Science", "nmbu")
    assert m and m[0]["name"] == "Data Science" and m[0]["fee_nok"] == 150000


def test_applicant_type_guess():
    assert planner.guess_applicant_type("Norway", True) == "nordic"
    assert planner.guess_applicant_type("Germany", False) == "eu"
    assert planner.guess_applicant_type("India", True) == "resident"
    assert planner.guess_applicant_type("India", False) == "abroad"


def test_master_deadline_depends_on_applicant_type():
    abroad = {u["id"]: u for u in plan(applicant_type="abroad")["universities"]}
    eu = {u["id"]: u for u in plan("Germany", applicant_type="eu")["universities"]}
    res = {u["id"]: u for u in plan(applicant_type="resident", permit_type="work")["universities"]}
    assert abroad["oslomet"]["next_deadline"] == "2027-11-01"
    assert eu["uio"]["next_deadline"] == "2027-03-01"
    assert res["uib"]["next_deadline"] == "2027-04-15"


def test_tuition_exemptions():
    assert plan("Germany", applicant_type="eu")["fees"]["pays_tuition"] is False
    assert plan(applicant_type="resident", permit_type="family")["fees"]["pays_tuition"] is False
    assert plan(applicant_type="resident", permit_type="work")["fees"]["pays_tuition"] is True
    assert plan(applicant_type="abroad", level="phd")["fees"]["pays_tuition"] is False


def test_private_school_still_charges_eu():
    bi = next(u for u in plan("Germany", applicant_type="eu")["universities"] if u["id"] == "bi")
    assert bi["tuition"]["amount_nok"] is None


def test_permit_logic():
    assert plan(applicant_type="abroad")["permit"]["needs_study_permit"] is True
    assert plan(applicant_type="abroad")["permit"]["funds_per_year_nok"] == 170368
    assert plan(applicant_type="resident", permit_type="protection")["permit"]["needs_study_permit"] is False
    assert plan(applicant_type="resident", permit_type="work")["permit"]["needs_study_permit"] is None
    assert plan("Norway", applicant_type="nordic")["permit"]["needs_study_permit"] is False


def test_udi_country_link():
    p = plan("Pakistan", applicant_type="abroad")
    assert p["permit"]["udi_country_url"].endswith("?c=pak")
    assert plan("Germany", applicant_type="eu")["permit"]["udi_country_url"] is None


def test_bachelor_needs_norwegian_and_uses_samordna():
    p = plan(applicant_type="resident", permit_type="permanent", level="bachelor")
    assert p["norwegian"] is not None
    uio = next(u for u in p["universities"] if u["id"] == "uio")
    assert "Samordna" in uio["apply_via"]


def test_phd_has_no_fixed_deadline():
    p = plan(applicant_type="abroad", level="phd")
    assert all(u["next_deadline"] is None for u in p["universities"])


def test_city_filter():
    assert [u["id"] for u in plan("Nepal", cities=["Bergen"], applicant_type="abroad")["universities"]] == ["uib"]
