"""FastAPI app: plan API for the web form, the chat endpoint, and the static web app."""

import logging
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, config, planner, udi

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("studypath")

app = FastAPI(title="StudyPath Norway", version="0.6.0")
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


_hits: dict[str, deque] = defaultdict(deque)
_day = {"date": "", "count": 0}
_rate_lock = threading.Lock()
BUSY = "The AI assistant is busy right now. Your plan above still works. Please try the chat again later."


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def check_chat_limit(ip: str, now: float | None = None) -> None:
    """Raise 429 when one visitor, or the whole site, has used up its chat messages."""
    now = time.time() if now is None else now
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    with _rate_lock:
        if _day["date"] != today:
            _day.update(date=today, count=0)
        if _day["count"] >= config.CHAT_PER_DAY:
            raise HTTPException(429, "The chat has reached today's limit. Your plan still works. Try again tomorrow.")
        q = _hits[ip]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= config.CHAT_PER_HOUR:
            raise HTTPException(429, "You have sent many messages this hour. Please wait a little and try again.")
        q.append(now)
        _day["count"] += 1
        if len(_hits) > 5000:
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 3600]:
                del _hits[k]


@app.post("/api/chat")
def chat(body: ChatRequest, request: Request):
    if config.MODEL_PROVIDER != "mock":
        check_chat_limit(_client_ip(request))
    try:
        return agent.chat(body.session_id, body.profile.model_dump(), body.message)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        text = str(e).lower()
        if "429" in text or "resource_exhausted" in text or "throttl" in text or "quota" in text:
            log.warning("Model rate limit: %s", e)
            raise HTTPException(429, BUSY)
        log.exception("Chat failed")
        raise HTTPException(502, "The AI model did not answer. Please try again in a moment.")


@app.middleware("http")
async def no_stale_files(request: Request, call_next):
    """Make browsers check for a new version of the page, styles and script, so updates show at once."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")
