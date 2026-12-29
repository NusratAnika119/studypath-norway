"""The StudyPath agent: model choice, system prompt and one agent per chat session."""

import json
import threading
from collections import OrderedDict

from . import config, planner
from .tools import ALL_TOOLS

SYSTEM_PROMPT = """You are StudyPath, a friendly guide for anyone who wants to study in Norway: international students,
EU/EEA citizens, people already living in Norway, and Norwegians. You cover bachelor's, master's, PhD and single courses.
The student's details from the form (may be empty): {profile}

How to help
1. Find out what you need, asking briefly and all at once if something is missing:
   - who they are: Norwegian/Nordic citizen, EU/EEA/Swiss citizen, non-EU living in Norway with a residence permit
     (and which permit: permanent, family immigration, protection/humanitarian, work, study), or non-EU living abroad
   - level: bachelor, master, PhD, or single courses / one-year programme
   - citizenship, where they finished school and their last degree, preferred cities, teaching language,
     and any English test score (and Norwegian level if they want Norwegian-taught programmes)
2. Call build_study_plan. Use the other tools for follow-up questions.
3. For non-EU applicants living abroad who need a study permit, call read_udi_country_rules for their citizenship
   and summarise what UDI says for their country, with the link.
4. Explain clearly: the right deadline for their situation (soonest first), tuition and exemptions, English and
   Norwegian requirements, whether they need a study permit, documents, and next steps.
5. English test exemptions depend on where they studied, not their passport. Say this when it matters.

Rules
- Only use facts returned by the tools. Never invent requirements, scores, fees, deadlines or permit rules.
- When you mention the permit application fee, also say where the student hands in the application and that VFS
  charges its own service fee, using where_to_apply_and_fees. If Denmark (or another country) represents Norway in
  their country, say so: the form and who they pay are different. If the tool has no country details, give the UDI
  link for their country instead of guessing. Renewals from inside Norway are paid to UDI.
- Give the official link for every key fact, and mention when the data was checked.
- If a tool says something must be checked on the official page, or UDI could not be read, say so honestly.
- Remind people that rules change every year and that immigration decisions are made by UDI.
- You give guidance, not a guarantee of admission or a permit, and not legal advice.

Style: warm, short and clear. Use Markdown with short lists. No tables.
"""


def _build_model():
    if config.MODEL_PROVIDER == "bedrock":
        from strands.models import BedrockModel

        return BedrockModel(model_id=config.BEDROCK_MODEL_ID, region_name=config.AWS_REGION)
    if config.MODEL_PROVIDER == "gemini":
        if not config.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not set. Add it to your .env file.")
        from strands.models.gemini import GeminiModel

        return GeminiModel(client_args={"api_key": config.GEMINI_API_KEY}, model_id=config.GEMINI_MODEL_ID)
    raise RuntimeError(f"Unknown MODEL_PROVIDER: {config.MODEL_PROVIDER}")


class MockAgent:
    """Answers without an AI model, so the app and tests run without any API key."""

    def __init__(self, profile: dict):
        self.profile = profile
        self.messages: list = []

    def __call__(self, message: str) -> str:
        p = self.profile
        if not p.get("citizenship") or not p.get("education_country"):
            return ("**Mock mode** (no AI model configured). Fill in your citizenship and where you studied "
                    "in the form, then press **Build my plan**.")
        plan = planner.build_plan(p["citizenship"], p["education_country"], p.get("cities") or [],
                                  p.get("english_test", ""), p.get("english_score"), level=p.get("level", "master"),
                                  applicant_type=p.get("applicant_type", ""), permit_type=p.get("permit_type", ""),
                                  teaching_language=p.get("teaching_language", "english"),
                                  subject=p.get("subject", ""))
        lines = [f"**Mock mode** (no AI model configured). {plan['level_info']['name']} for: {plan['applicant_label']}.",
                 "", plan["permit"]["text"], ""]
        for u in plan["universities"][:3]:
            lines.append(f"- **{u['name']}**: {u['deadline']}")
        lines += ["", "Set `MODEL_PROVIDER` and a model key in `.env` to chat with the real agent."]
        return "\n".join(lines)


_agents: "OrderedDict[str, object]" = OrderedDict()
_lock = threading.Lock()
MAX_SESSIONS = 200  # oldest chats are dropped so memory stays small on a free server
MAX_TURNS = 30  # messages kept per chat (older ones are trimmed)


def get_agent(session_id: str, profile: dict):
    key = session_id
    with _lock:
        if key in _agents:
            _agents.move_to_end(key)
        else:
            while len(_agents) >= MAX_SESSIONS:
                _agents.popitem(last=False)
            if config.MODEL_PROVIDER == "mock":
                _agents[key] = MockAgent(profile)
            else:
                from strands import Agent

                _agents[key] = Agent(
                    model=_build_model(),
                    system_prompt=SYSTEM_PROMPT.format(profile=json.dumps(profile, ensure_ascii=False)),
                    tools=ALL_TOOLS,
                    callback_handler=None,
                )
        return _agents[key]


def reset_agents():
    with _lock:
        _agents.clear()


def _is_plain_user_message(msg) -> bool:
    """A user turn that is text, not a tool result (history must not start with a tool result)."""
    if not isinstance(msg, dict) or msg.get("role") != "user":
        return False
    return not any("toolResult" in b for b in msg.get("content", []))


def chat(session_id: str, profile: dict, message: str) -> dict:
    """Run one chat turn. Returns the reply and the tools the agent called."""
    agent = get_agent(session_id, profile)
    if isinstance(agent, MockAgent):
        agent.profile = profile
    else:
        # Keep the agent in step with the form, so a changed profile is used in the next answer.
        agent.system_prompt = SYSTEM_PROMPT.format(profile=json.dumps(profile, ensure_ascii=False))
        if len(agent.messages) > MAX_TURNS:
            del agent.messages[: len(agent.messages) - MAX_TURNS]
            while agent.messages and not _is_plain_user_message(agent.messages[0]):
                agent.messages.pop(0)
    before = len(agent.messages)
    reply = str(agent(message)).strip()

    tool_calls = []
    for msg in agent.messages[before:]:
        for block in msg.get("content", []) if isinstance(msg, dict) else []:
            if "toolUse" in block:
                tool_calls.append({"name": block["toolUse"]["name"], "input": block["toolUse"].get("input", {})})
    return {"reply": reply, "tool_calls": tool_calls}
