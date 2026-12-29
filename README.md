# StudyPath Norway

**An AI agent that guides anyone who wants to study in Norway (international students, EU/EEA citizens, people already living in Norway, and Norwegians) through bachelor's, master's, PhD and single-course applications: the right deadlines, tuition and exemptions, language requirements, study permit rules and documents, with a source for every fact.**

![StudyPath screenshot](docs/screenshot.png)

**[▶ Try it live](https://studypath-norway.onrender.com)** · first visit can take about a minute while the free server wakes up

## Demo


https://github.com/user-attachments/assets/49472d34-641e-43eb-8877-4b528c9c4b73



## The problem

Everything a student needs is online, but it is spread across many websites. You have to open every university's page, compare deadlines (OsloMet closes a month before UiO), work out whether your education exempts you from IELTS, check tuition rules that changed in 2023, and then learn how Søknadsweb and the UDI study permit work. It is slow, and one missed detail can cost a whole year.

I went through this myself as an international student in Norway, so I built the guide I wish I'd had.


## Programme data

`app/data/programmes.json` holds about 125 English-taught master's programmes from the five universities' official programme lists, each tagged with subject areas. A free-text subject is matched to these areas, so related programmes show up even when the name is different.

## How it was tested

Besides the unit tests, the app was tested by acting as real users (`tests/test_usability.py`):

| Who | What we checked |
|---|---|
| Typo in country ("Bangaldesh", "Bangla") | Suggests "Bangladesh" with a one-click fix |
| IELTS score typed under TOEFL (6.5) | Caught before the plan is built, no false "below minimum" |
| Applying after a deadline passed | Says which deadline was missed and when the next start is |
| PhD from abroad | Work permit, not the study permit money rule |
| Single course from abroad | Warned that this usually doesn't give a study permit |
| Living in Norway on a family permit | Likely exempt from tuition, no study permit |
| Changing the form after a plan | "Update my plan" banner |
| Phone screen (390 px) | No sideways scrolling |
| Wants "Electrical Engineering" (OsloMet has no master with that name) | Shows related programmes like Electronics and Biomedical Systems and Robotics and Control (ACIT), with direct links |
| Wants Nursing, but BI is a business school | Schools with no matching programme move to the bottom with a warning |
| Wants a bachelor's in English | Each university says how many bachelor's it teaches in English (UiO 1, NMBU 1, BI 3, UiB and OsloMet none), with the source |
| Wants Electrical Engineering as a bachelor's in English | UiO's Technology Systems shows as related, with its own 1 December deadline and fee; the others are marked as not offering it |
| Lives in Norway | Gets a link to every programme at each university, Norwegian-taught ones too (utdanning.no) |
| Bachelor's from Bangladesh | Told that HSC alone is not enough (HSC + 1 year of university, GSU list) and given UDI's page for Bangladesh |
| Applying from Bangladesh, Mexico or Singapore | Told that Denmark represents Norway there: paper form, fee paid to the Danish authorities, plus VFS's service fee |
| Applying from Nepal, Ghana, Peru… | Shown the VFS centre to use and which Norwegian embassy checks the documents (checked for 34 countries; others get UDI's page for their country) |
| Several universities share a deadline | All deadlines shown together, grouped by date, soonest first |

## What it does

- 🧭 **Finds your situation first**: Norwegian/Nordic, EU/EEA/Swiss, living in Norway with a residence permit (permanent, family, protection, work, study), or applying from abroad
- 🎓 **Covers every level**: bachelor's (Samordna opptak), master's (Søknadsweb), PhD (paid positions) and single courses or one-year programmes
- 📅 **Shows the deadline that applies to you**: for example, OsloMet's master's closes 1 November for non-EU applicants abroad, but 15 April for EU citizens and residents
- 💰 **Checks tuition and exemptions**: who pays, and who is exempt (permanent residence, family immigration, protection, EU/EEA family members)
- 🛂 **Checks the permit**: whether you need a study permit at all, UDI's funds requirement, and **reads UDI's country-specific page live** for your citizenship
- 🗣️ **Checks language**: English test exemptions (based on *where you studied*) and the Norwegian B2 requirement for Norwegian-taught programmes
- ✅ **Gives a step-by-step checklist** you can tick off and save as PDF
- 💬 **Answers follow-up questions** in chat, using only verified data and official pages

## Trust first

Wrong information here can cost a student a year, so:

- Every fact in [`app/data/`](app/data) has an **official source link** and a **"checked" date**
- The plan is built by **rule-based code**, not by the AI. The agent explains the plan, it never invents scores, fees or deadlines
- If a value isn't verified, the app says so and links to the official page instead of guessing
- Every page reminds students to confirm on the official site before applying

## How it works

```mermaid
flowchart LR
    S[Student] -->|form or chat| W[Web app]
    W -->|REST| API[FastAPI]
    API --> P[Rule-based planner]
    API --> A[Strands agent]
    A --> T1[build_study_plan]
    A --> T2[check_english_requirement]
    A --> T3[get_university_details]
    A --> T4[get_tuition_and_permit_rules]
    A --> T5[read_udi_country_rules]
    T1 & T2 & T3 & T4 --> P
    P --> D[(Verified data with sources)]
    T5 --> UDI[UDI country page, read live]
    A <-->|Amazon Bedrock| M[Claude on Bedrock]
```

**Why an agent?** Every path is different. A student from Kenya may skip IELTS, a student from Bangladesh needs it. An EU citizen pays no tuition at public universities, a person with a family immigration permit is likely exempt, and a person with a work permit may have to pay. A PhD is a job, not a study place. The agent asks what it needs, picks the right tools, reads UDI live when needed, and explains the result in plain language.

## Universities included (first version)

| University | City | Type | Master's deadline: non-EU abroad | EU/EEA | Living in Norway |
|---|---|---|---|---|---|
| University of Oslo (UiO) | Oslo | Public | 1 December | 1 March | 15 April |
| OsloMet | Oslo | Public | 1 November | 15 April (1 March early) | 15 April (1 March early) |
| NMBU | Ås | Public | 1 December | 15 April | 15 April |
| BI Norwegian Business School | Oslo | Private | 1 March | 1 March | 1 March |
| University of Bergen (UiB) | Bergen | Public | 1 December | 1 March | 15 April |

Bachelor's programmes at public universities go through Samordna opptak (15 April, or 1 March for early admission). Data checked 29 December 2026.

## Tech stack

- **Agent:** [Strands Agents](https://strandsagents.com) (Python) with 4 tools
- **Model:** Amazon Bedrock (Claude) by default. Google Gemini is supported as a free option for local development.
- **Backend:** FastAPI · **Frontend:** plain HTML, CSS and JavaScript
- **Quality:** pytest, ruff, GitHub Actions CI · **Dev environment:** GitHub Codespaces

## Run it

1. **Code → Codespaces → Create codespace on main** (or clone locally and run `make install`)
2. `cp .env.example .env`
   - Amazon Bedrock: keep `MODEL_PROVIDER=bedrock` and use AWS credentials that can call Bedrock
   - Free local option: set `MODEL_PROVIDER=gemini` and add a [Gemini API key](https://aistudio.google.com)
3. `make dev` and open port **8000**

No key? `make mock` runs the app without an AI model. The form and plan still work fully.

**Windows (PowerShell):** `make` is not installed by default, so run the steps directly:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
copy .env.example .env      # then set MODEL_PROVIDER in .env
uvicorn app.main:app --reload --port 8000
```

## Put it online (free)

The repo has a `render.yaml`, so it deploys on [Render](https://render.com)'s free plan:

1. Render → **New → Blueprint** → pick this repo
2. Paste your Gemini key into `GEMINI_API_KEY` when Render asks (it stays in Render, not in the code)
3. Deploy, then open the `onrender.com` link

On the free plan the app sleeps after 15 minutes without visitors, so the first visit after that takes about a minute.
To protect the free key, chat is limited per visitor (`CHAT_PER_HOUR`) and for the whole site (`CHAT_PER_DAY`). The form and plan have no limit and never use the AI.

## Try these

- *I'm from Bangladesh and want to study a master's in Oslo. What do I need?*
- *I live in Norway on a family immigration permit. Can I study a bachelor's for free?*
- *I'm from Germany. When is the deadline at UiO?*
- *How do I get a PhD position in Norway?*
- *Do I need IELTS? I studied in Kenya.*
- *Which deadline is first?*
- *How much money do I need for the study permit?*
- *Is BI cheaper than UiO for me?*

## Roadmap

- [x] Guided plan for every level and applicant type: deadlines, tuition, exemptions, languages, permit, steps
- [x] Live reading of UDI's country-specific study permit page
- [x] Agent with tools that only uses verified data
- [ ] More universities and cities (NTNU, UiS, UiA, USN, HVL)
- [ ] Programme-level search (field of study, programme-specific requirements)
- [ ] Automatic data refresh from official pages, with Amazon Bedrock Knowledge Bases and citations
- [ ] Application tracker and deadline reminders
- [ ] Answers in more languages

## Disclaimer

StudyPath gives guidance only. It is not legal advice, not a guarantee of admission or of a permit, and it is not affiliated with any university or UDI. Immigration decisions are made by UDI. Always confirm requirements, fees and deadlines on the official pages.

## Author

**Nusrat Akter**, Oslo · MSc Applied Computer and Information Technology (cloud-based services and operations), OsloMet · AWS Certified Cloud Practitioner

## License

MIT
