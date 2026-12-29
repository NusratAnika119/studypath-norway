"""Tools the agent can call. Each returns JSON built from verified data or live official pages, with links."""

import json

from strands import tool

from . import planner, udi


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False)


@tool
def build_study_plan(citizenship: str, education_country: str, level: str = "master", applicant_type: str = "",
                     permit_type: str = "", cities: list[str] | None = None, teaching_language: str = "english",
                     english_test: str = "", english_score: float | None = None, subject: str = "") -> str:
    """Build a personal plan for studying in Norway: universities with the right deadlines for this applicant,
    tuition, English and Norwegian requirements, residence/study permit, documents and next steps.

    Args:
        citizenship: Citizenship country, for example "Bangladesh".
        education_country: Where the student finished school and their last degree. English exemptions depend on this.
        level: "bachelor", "master", "phd" or "single" (single courses or one-year programme).
        applicant_type: "nordic" (Norwegian/Nordic citizen), "eu" (EU/EEA/Swiss living abroad),
            "resident" (non-EU living in Norway with a residence permit) or "abroad" (non-EU living outside Norway).
        permit_type: Only for residents: "permanent", "family", "protection", "work" or "study".
        cities: Cities wanted, for example ["Oslo"]. Empty means all of Norway.
        teaching_language: "english", "norwegian" or "both".
        english_test: "ielts", "toefl" or "pte" if taken, else empty.
        english_score: Overall score, for example 6.5.
        subject: What they want to study, for example "Computer Science". Gives programme links per university.
    """
    return _json(planner.build_plan(citizenship, education_country, cities or [], english_test, english_score,
                                    level=level, applicant_type=applicant_type, permit_type=permit_type,
                                    teaching_language=teaching_language, subject=subject))


@tool
def check_english_requirement(education_country: str, english_test: str = "", english_score: float | None = None,
                              university_ids: list[str] | None = None) -> str:
    """Check whether the student likely needs an English test, and compare their score with each university.

    Args:
        education_country: Where the student completed upper secondary school and university.
        english_test: "ielts", "toefl" or "pte", or empty if none yet.
        english_score: Overall score, if they have one.
        university_ids: Optional list like ["uio", "oslomet"]. Empty means all universities.
    """
    return _json(planner.english_status(education_country, english_test, english_score, university_ids))


@tool
def get_university_details(university_id: str) -> str:
    """Get verified details for one university: deadlines per applicant type, tuition, English, documents, links.

    Args:
        university_id: One of "uio", "oslomet", "nmbu", "bi", "uib".
    """
    u = planner.get_university(university_id)
    if not u:
        return _json({"error": "Unknown university", "known": [x["id"] for x in planner.all_universities()]})
    return _json({**u, "checked": planner.universities_data()["checked"]})


@tool
def get_tuition_and_permit_rules(citizenship: str, applicant_type: str = "", permit_type: str = "",
                                 level: str = "master") -> str:
    """Explain who pays tuition, exemption rules, and whether a study permit is needed for this situation.

    Args:
        citizenship: Citizenship country.
        applicant_type: "nordic", "eu", "resident" or "abroad".
        permit_type: For residents: "permanent", "family", "protection", "work" or "study".
        level: "bachelor", "master", "phd" or "single".
    """
    at = applicant_type or planner.guess_applicant_type(citizenship, False)
    r = planner.rules()
    return _json({"fee_status": planner.fee_status(citizenship, at, permit_type, level),
                  "tuition_exemptions": r["tuition_exemptions"],
                  "permit": planner.permit_status(at, permit_type, level),
                  "where_to_apply_and_fees": planner.where_to_apply(citizenship) if at == "abroad" else None,
                  "renewal": r["where_to_apply"]["renewal_text"], "checked": r["checked"]})


@tool
def read_udi_country_rules(citizenship: str) -> str:
    """Read UDI's current study permit page for university studies, personalised for the student's citizenship.
    Use this for non-EU students who need a study permit, to give country-specific rules. Always give the link.

    Args:
        citizenship: Citizenship country, for example "Pakistan".
    """
    return _json(udi.country_rules(citizenship))


ALL_TOOLS = [build_study_plan, check_english_requirement, get_university_details, get_tuition_and_permit_rules,
             read_udi_country_rules]
