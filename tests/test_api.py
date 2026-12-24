from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
PROFILE = {"citizenship": "Bangladesh", "education_country": "Bangladesh", "cities": ["Oslo"],
           "english_test": "ielts", "english_score": 6.5, "applicant_type": "abroad", "level": "master"}


def test_health():
    assert client.get("/api/health").json()["status"] == "ok"


def test_options():
    o = client.get("/api/options").json()
    assert "Oslo" in o["cities"] and o["checked"] and "Bangladesh" in o["countries"]


def test_plan():
    p = client.post("/api/plan", json=PROFILE).json()
    assert p["fees"]["pays_tuition"] is True
    assert p["permit"]["funds_per_year_nok"] == 170368
    assert len(p["universities"]) >= 3


def test_plan_needs_basic_details():
    assert client.post("/api/plan", json={"citizenship": ""}).status_code == 422


def test_bad_test_type_rejected():
    assert client.post("/api/plan", json={**PROFILE, "english_test": "duolingo"}).status_code == 422


def test_chat_mock():
    r = client.post("/api/chat", json={"message": "Help me", "session_id": "t1", "profile": PROFILE})
    assert r.status_code == 200 and "Mock mode" in r.json()["reply"]


def test_index_served():
    assert "StudyPath" in client.get("/").text


def test_plan_for_resident_bachelor():
    p = client.post("/api/plan", json={**PROFILE, "applicant_type": "resident", "permit_type": "family",
                                       "level": "bachelor"}).json()
    assert p["fees"]["pays_tuition"] is False and p["norwegian"]


def test_bad_level_rejected():
    assert client.post("/api/plan", json={**PROFILE, "level": "diploma"}).status_code == 422


def test_udi_endpoint_always_returns_link():
    r = client.get("/api/udi", params={"citizenship": "Nepal"}).json()
    assert r["url"].endswith("?c=npl")
