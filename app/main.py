"""FastAPI app: plan API for the web form, the chat endpoint, and the static web app."""

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, config, planner, udi

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("studypath")

app = FastAPI(title="StudyPath Norway", version="0.3.0")
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class Profile(BaseModel):
    applicant_type: str = Field(default="", pattern="^(|nordic|eu|resident|abroad)$")
    permit_type: str = Field(default="", pattern="^(|permanent|family|protection|work|study)$")
    level: str = Field(default="master", pattern="^(bachelor|master|phd|single)$")
    teaching_language: str = Field(default="english", pattern="^(english|norwegian|both)$")
    citizenship: str = Field(default="", max_length=60)
    education_country: str = Field(default="", max_length=60)
    cities: list[str] = Field(default_factory=list, max_length=10)
    english_test: str = Field(default="", pattern="^(|ielts|toefl|pte)$")
    english_score: float | None = Field(default=None, ge=0, le=120)
    subject: str = Field(default="", max_length=80)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str = Field(min_length=1, max_length=100)
    profile: Profile = Field(default_factory=Profile)


@app.get("/api/health")
def health():
    return {"status": "ok", "model_provider": config.MODEL_PROVIDER}


@app.get("/api/options")
def options():
    r = planner.rules()
    return {"cities": planner.cities(), "checked": planner.universities_data()["checked"],
            "countries": sorted(planner.countries()), "applicant_types": r["applicant_types"],
            "permit_types": r["permit_types"], "eu_eea_swiss": r["eu_eea_swiss"], "nordic": r["nordic"]}


@app.post("/api/plan")
def plan(profile: Profile):
    if not profile.citizenship or not profile.education_country:
        raise HTTPException(422, "Please fill in your citizenship and where you studied.")
    return planner.build_plan(profile.citizenship, profile.education_country, profile.cities,
                              profile.english_test, profile.english_score, level=profile.level,
                              applicant_type=profile.applicant_type, permit_type=profile.permit_type,
                              teaching_language=profile.teaching_language, subject=profile.subject)


@app.get("/api/udi")
def udi_rules(citizenship: str):
    return udi.country_rules(citizenship)


@app.post("/api/chat")
def chat(body: ChatRequest):
    try:
        return agent.chat(body.session_id, body.profile.model_dump(), body.message)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    except Exception:
        log.exception("Chat failed")
        raise HTTPException(502, "The AI model did not answer. Check your model settings and try again.")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")
