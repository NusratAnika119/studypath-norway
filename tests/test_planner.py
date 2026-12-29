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
    p = plan(applicant_type="resident", permit_type="permanent", level="bachelor", teaching_language="norwegian")
    assert p["norwegian"] is not None
    uio = next(u for u in p["universities"] if u["id"] == "uio")
    assert "Samordna" in uio["apply_via"]
    assert uio["programmes"]["all_url"].startswith("https://utdanning.no/")  # lives in Norway: full list


def test_english_bachelor_uses_its_own_route_and_deadline():
    p = plan(applicant_type="abroad", level="bachelor", teaching_language="english", subject="Electrical Engineering")
    uio = next(u for u in p["universities"] if u["id"] == "uio")
    assert "Søknadsweb" in uio["apply_via"] and uio["deadline"].startswith("1 December")
    assert uio["programmes"]["matches"][0]["name"].startswith("Technology Systems")
    uib = next(u for u in p["universities"] if u["id"] == "uib")
    assert uib["subject_mismatch"] and uib["programmes"]["english_count"] == 0
    assert any("B2" in n for n in uib["programmes"]["notes"])
    oslomet = next(u for u in p["universities"] if u["id"] == "oslomet")
    assert oslomet["subject_mismatch"]
    bi = next(u for u in p["universities"] if u["id"] == "bi")
    assert bi["subject_mismatch"] and "Business Administration" in bi["programmes"]["notes"][0]


def test_deadline_overview_lists_every_university():
    p = plan(applicant_type="abroad", level="master")
    ids = [x["id"] for g in p["deadline_overview"] for x in g["universities"]]
    assert sorted(ids) == sorted(u["id"] for u in p["universities"])
    dates = [g["date"] for g in p["deadline_overview"]]
    assert dates == sorted(dates)
    assert any(len(g["universities"]) > 1 for g in p["deadline_overview"])  # same date grouped together


def test_gsu_rule_for_bangladesh_bachelor():
    p = plan("Bangladesh", applicant_type="abroad", level="bachelor")
    assert "HSC" in p["gsu"]["country_text"] and p["gsu"]["url"].startswith("https://hkdir.no")
    assert p["permit"]["udi_country_url"].endswith("c=bgd")
    assert plan(applicant_type="abroad", level="master")["gsu"] is None


def test_phd_has_no_fixed_deadline():
    p = plan(applicant_type="abroad", level="phd")
    assert all(u["next_deadline"] is None for u in p["universities"])


def test_city_filter():
    assert [u["id"] for u in plan("Nepal", cities=["Bergen"], applicant_type="abroad")["universities"]] == ["uib"]


def test_bachelor_tuition_is_not_the_master_fee():
    p = plan(applicant_type="abroad", level="bachelor")
    bi = next(u for u in p["universities"] if u["id"] == "bi")
    assert bi["tuition"]["amount_nok"] == 144000 and "bachelor" in bi["tuition"]["text"]
    uio = next(u for u in p["universities"] if u["id"] == "uio")
    assert uio["tuition"]["amount_nok"] is None


def test_where_to_apply_bangladesh_goes_through_denmark():
    p = plan("Bangladesh", applicant_type="abroad", level="master")
    w = p["permit"]["where"]
    assert w["represented_by"] == "Denmark" and "Dhaka" in w["hand_in"]
    assert "GP7028" in w["notes"] and "dys.um.dk" in w["notes"]
    assert w["url"].endswith("?r=bgd") and "VFS" in w["fee_text"]


def test_where_to_apply_nepal_and_unknown_country():
    w = plan("Nepal", applicant_type="abroad")["permit"]["where"]
    assert "Kathmandu" in w["hand_in"] and "New Delhi" in w["processed_by"] and w["represented_by"] is None
    w = plan("Bolivia", applicant_type="abroad")["permit"]["where"]
    assert w["hand_in"] is None and w["url"]  # no guess: general text and UDI link
    assert plan("Germany", applicant_type="eu")["permit"]["where"] is None


def test_every_where_to_apply_country_is_known():
    r = planner.rules()["where_to_apply"]["by_country"]
    assert all(k in planner.countries() for k in r) and len(r) >= 30
