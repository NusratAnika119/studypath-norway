// StudyPath Norway: intake form, personal plan and chat with the agent.

const SUGGESTIONS = [
  "Do I need a study permit?",
  "Do I need IELTS?",
  "Which deadline is first for me?",
  "Do I have to pay tuition?",
];
const ENGLISH_LABEL = { likely_exempt: "Probably no test needed", maybe_exempt: "Maybe exempt", test_needed: "English test needed" };
const ENGLISH_CLASS = { likely_exempt: "ok", maybe_exempt: "info", test_needed: "warn" };

const state = { sessionId: newSessionId(), options: null, planBuilt: false };
const SCORE_RANGE = { ielts: [0, 9, 0.5, "e.g. 6.5"], toefl: [0, 120, 1, "e.g. 90"], pte: [10, 90, 1, "e.g. 62"] };
const $ = (id) => document.getElementById(id);

function newSessionId() { return crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random()); }
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function nok(n) { return n == null ? null : "NOK " + Number(n).toLocaleString("nb-NO"); }
function fmtDate(iso) { return new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }); }
function link(url, text) { return url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)} ↗</a>` : ""; }

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${res.status})`);
  return data;
}

// ---------- Form checks ----------
function fieldMsg(id, html) {
  let el = $(id + "Msg");
  if (!el) {
    el = document.createElement("span");
    el.id = id + "Msg";
    el.className = "field-msg";
    el.setAttribute("role", "alert");
    $(id).insertAdjacentElement("afterend", el);
  }
  el.innerHTML = html || "";
  el.hidden = !html;
  $(id).classList.toggle("invalid", !!html);
}

function editDistance(a, b) {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length][b.length];
}

const ALIASES = { usa: "United States", us: "United States", uk: "United Kingdom", england: "United Kingdom", "czech republic": "Czechia", "türkiye": "Turkey", holland: "Netherlands", uae: "United Arab Emirates", korea: "South Korea" };

function suggestCountry(value) {
  const v = value.trim().toLowerCase();
  const list = state.options?.countries || [];
  if (!v || ALIASES[v] || list.some((c) => c.toLowerCase() === v)) return { known: true };
  const starts = v.length >= 3 && list.find((c) => c.toLowerCase().startsWith(v));
  if (starts) return { known: false, suggestion: starts };
  let best = null, bestD = 3;
  for (const c of list) { const dd = editDistance(v, c.toLowerCase()); if (dd < bestD) { best = c; bestD = dd; } }
  return { known: false, suggestion: best };
}

function checkCountry(id) {
  const value = $(id).value;
  if (!value.trim()) return fieldMsg(id, "");
  const r = suggestCountry(value);
  if (r.known) return fieldMsg(id, "");
  fieldMsg(id, r.suggestion
    ? `We don't know "${esc(value.trim())}". Did you mean <button type="button" class="link-btn" data-fill="${id}" data-value="${esc(r.suggestion)}">${esc(r.suggestion)}</button>?`
    : `We don't know "${esc(value.trim())}". Pick a country from the list.`);
}

function checkScore() {
  const test = $("englishTest").value;
  const raw = $("englishScore").value;
  if (!test || raw === "") return fieldMsg("englishScore", ""), true;
  const v = parseFloat(raw);
  const [lo, hi] = SCORE_RANGE[test];
  if (test === "toefl" && v <= 9) return fieldMsg("englishScore", `${esc(raw)} looks like an IELTS score. TOEFL goes from 0 to 120.`), false;
  if (Number.isNaN(v) || v < lo || v > hi) return fieldMsg("englishScore", `${test.toUpperCase()} scores go from ${lo} to ${hi}.`), false;
  return fieldMsg("englishScore", ""), true;
}

function validateForm() {
  let ok = true, first = null;
  for (const id of ["citizenship", "educationCountry"]) {
    if (!$(id).value.trim()) {
      fieldMsg(id, id === "citizenship" ? "Please write your citizenship." : "Please write where you studied.");
      ok = false; first = first || id;
    }
  }
  if (!checkScore()) { ok = false; first = first || "englishScore"; }
  if (first) $(first).focus();
  return ok;
}

function markStale() {
  if (state.planBuilt) $("staleBanner").hidden = false;
}

// ---------- Form ----------
function applicantType() {
  const o = state.options;
  const c = $("citizenship").value.trim().toLowerCase();
  const inNorway = document.querySelector('input[name="lives"]:checked').value === "norway";
  if (!o || !c) return inNorway ? "resident" : "abroad";
  const match = (list) => list.some((x) => x.toLowerCase() === c);
  if (match(o.nordic)) return "nordic";
  if (match(o.eu_eea_swiss)) return "eu";
  return inNorway ? "resident" : "abroad";
}

function updateForm() {
  const at = applicantType();
  $("permitWrap").hidden = at !== "resident";
  const level = $("level").value;
  $("langWrap").hidden = level === "phd";
  const label = state.options?.applicant_types?.[at];
  $("situation").hidden = !$("citizenship").value.trim();
  $("situation").textContent = label ? `Your situation: ${label}` : "";
}

function readProfile() {
  const at = applicantType();
  const test = $("englishTest").value;
  const score = parseFloat($("englishScore").value);
  return {
    applicant_type: at,
    permit_type: at === "resident" ? $("permitType").value : "",
    level: $("level").value,
    subject: $("subject").value.trim(),
    teaching_language: $("teachingLanguage").value,
    citizenship: $("citizenship").value.trim(),
    education_country: $("educationCountry").value.trim(),
    cities: $("allNorway").checked ? [] : [...document.querySelectorAll("#cityList input:checked")].map((c) => c.value),
    english_test: test,
    english_score: test && !Number.isNaN(score) ? score : null,
  };
}

async function loadOptions() {
  const o = await api("/api/options");
  state.options = o;
  $("checkedBadge").textContent = `Data checked: ${fmtDate(o.checked)}`;
  $("cityList").innerHTML = o.cities.map((c) =>
    `<label class="check"><input type="checkbox" value="${esc(c)}" disabled> ${esc(c)}</label>`).join("");
  $("countries").innerHTML = o.countries.map((c) => `<option value="${esc(c)}">`).join("");
}

// ---------- Plan cards ----------
function englishCard(e) {
  let extra = "";
  if (e.status !== "likely_exempt") {
    if (e.your_score != null && e.highest_minimum != null) {
      const ok = e.your_score >= e.highest_minimum;
      extra = `<p><b>Your ${esc(e.your_test.toUpperCase())} ${esc(e.your_score)}</b> ${ok ? "meets" : "is below"} the highest known minimum (${esc(e.highest_minimum)}).</p>`;
    } else if (e.highest_ielts) {
      extra = `<p>Aim for <b>IELTS ${esc(e.highest_ielts)}</b> or more for the universities with known minimums.</p>`;
    }
  }
  return `<div class="sum ${ENGLISH_CLASS[e.status]}"><h3>English</h3><div class="big">${esc(ENGLISH_LABEL[e.status])}</div>
    <p>${esc(e.text)}</p>${extra}<p class="small">${link(e.national_url, "National language rules (HK-dir)")}<br>${link(e.source_url, "Example exemption list (OsloMet)")}<br>Each university's own rule is in its card below.</p></div>`;
}

function norwegianCard(n) {
  if (!n) return "";
  return `<div class="sum info"><h3>Norwegian</h3><div class="big">B2 for Norwegian-taught</div>
    <p>${esc(n.text)}</p><p class="small">${link(n.url, "Language requirements")}</p></div>`;
}

function feeCard(p) {
  const f = p.fees;
  const big = f.group === "PhD" ? "No tuition, you get a salary" : f.pays_tuition ? "You will likely pay tuition" : "No tuition at public universities";
  const ex = f.pays_tuition && p.applicant_type !== "abroad"
    ? `<details><summary>Who is exempt?</summary><p>${esc(p.tuition_exemptions.text)}</p></details>` : "";
  return `<div class="sum ${f.pays_tuition ? "warn" : "ok"}"><h3>Tuition</h3><div class="big">${esc(big)}</div>
    <p>${esc(f.text)}</p>${ex}<p class="small">${link(p.tuition_exemptions.url, "National tuition rules (Study in Norway)")}<br>Each university's fee is in its card below.</p></div>`;
}

function permitCard(p) {
  const s = p.permit;
  const need = s.needs_study_permit;
  const big = s.headline || (need === true ? "You need a study permit" : need === false ? "No study permit needed" : "Check your permit with UDI");
  const funds = s.funds_per_year_nok
    ? `<p><b>${nok(s.funds_per_year_nok)} per year</b> for living costs, plus tuition.</p>` : "";
  const w = s.where;
  const where = w ? `<div class="where">
      <b>Where to apply from ${esc(w.country)}</b>
      ${w.represented_by ? `<p class="missed">⚠️ Norway is represented by ${esc(w.represented_by)} in ${esc(w.country)}. The form and who you pay are different.</p>` : ""}
      ${w.hand_in ? `<p><span class="muted small">Hand in:</span> ${esc(w.hand_in)}<br><span class="muted small">Checked by:</span> ${esc(w.processed_by)}</p>` : `<p>${esc(w.text)}</p>`}
      ${w.notes ? `<p class="small">${esc(w.notes)}</p>` : ""}
      <p class="small"><b>Fees:</b> ${esc(w.fee_text)} ${link(w.fees_url, "UDI fees")}</p>
      <p class="small">${esc(w.renewal_text)}</p>
      <p class="small">${w.url ? link(w.url, "UDI: where to hand in from " + w.country) : ""} ${w.extra_url ? link(w.extra_url, "Embassy page") : ""}</p>
    </div>` : `<p>Application fee about ${nok(s.application_fee_nok)}.</p>`;
  const udiBtn = s.udi_country_url
    ? `<p class="udi-check">UDI decides every permit. Before you pay any fees, check UDI's page for your citizenship: ${link(s.udi_country_url, "UDI's rules for " + p.citizenship)}</p>
       <button class="ghost-btn no-print" id="udiBtn" type="button">Show UDI's rules here</button><div id="udiBox"></div>` : "";
  return `<div class="sum ${need === true ? "info" : need === false ? "ok" : "warn"}"><h3>Residence and permit</h3>
    <div class="big">${esc(big)}</div><p>${esc(s.text)}</p>${funds}${need === true ? where : ""}
    <p class="small">${link(s.url, "Source")} ${link(s.funds_url, "UDI requirements")}</p>${udiBtn}</div>`;
}

function uniCard(u, eng, level) {
  const e = eng.per_university.find((x) => x.id === u.id);
  const meets = e && e.meets !== null ? `<span class="meets ${e.meets ? "yes" : "no"}">${e.meets ? "✓ You meet this" : "✗ Below minimum"}</span>` : "";
  const fee = u.tuition.amount_nok ? (u.id === "oslomet" ? "Up to " : "") + nok(u.tuition.amount_nok) + " / year" : null;
  const soon = u.days_left != null && u.days_left <= 30;
  const dl = u.next_deadline
    ? `<b>${fmtDate(u.next_deadline)}</b><span class="${soon ? "soon" : ""}">${u.days_left} days left · starts ${esc(u.starts)}</span>`
    : `<b>${esc(u.deadline)}</b>`;
  const missed = u.missed
    ? `<p class="missed">You missed the ${fmtDate(u.missed.date)} deadline for the ${esc(u.missed.intake)} start. The next one is for ${esc(u.starts)}.</p>` : "";
  const showEnglish = level === "master";
  return `<article class="uni${u.subject_mismatch ? " dim" : ""}">
    <div class="uni-top">
      <div>
        <h3>${esc(u.name)} <span class="pill ${u.type.toLowerCase()}">${esc(u.type)}</span></h3>
        <div class="meta">${esc(u.city)} · Apply via ${esc(u.apply_via)} · ${esc(u.max_choices)}</div>
      </div>
      <div class="deadline">${dl}</div>
    </div>
    ${missed}
    ${programmeBlock(u, level)}
    <div class="facts">
      <div><span>Deadline for you</span>${esc(u.deadline)}</div>
      <div><span>Tuition</span>${fee ? `<b>${esc(fee)}</b><br>` : ""}${esc(u.tuition.text)}</div>
      ${showEnglish ? `<div><span>English</span>${esc(u.english.text)} ${meets}</div>` : ""}
      <div><span>Portal opens · Results</span>${esc(u.portal_opens)} · ${esc(u.results)}</div>
    </div>
    <details><summary>Documents (${u.documents.length})</summary><ul>${u.documents.map((d) => `<li>${esc(d)}</li>`).join("")}</ul></details>
    ${u.notes.length ? `<details><summary>Good to know</summary><ul>${u.notes.map((d) => `<li>${esc(d)}</li>`).join("")}</ul></details>` : ""}
    <div class="links">
      ${link(u.deadline_url, "Deadlines source")}
      ${link(u.info_url, "Admission page")}
      ${level !== "phd" ? link(u.tuition.url, "Tuition") : ""}
      ${link(u.apply_url, level === "phd" ? "Find positions" : "Apply")}
    </div>
  </article>`;
}

const UNI_SHORT = { uio: "UiO", oslomet: "OsloMet", uib: "UiB", nmbu: "NMBU", bi: "BI" };

function programmeList(list, withUni) {
  return `<ul class="prog-list">${list.map((m) => `<li>${link(m.url, m.name)}${withUni ? ` <span class="muted">· ${esc(UNI_SHORT[m.uni] || m.uni)}</span>` : ""}
    ${m.match === "exact" ? `<span class="tag exact">Exact match</span>` : m.match === "english" ? `<span class="tag exact">Taught in English</span>` : `<span class="tag">Related</span>`}
    ${m.fee_nok ? `<span class="muted small"> · NOK ${Number(m.fee_nok).toLocaleString("nb-NO")}/year if you pay tuition</span>` : ""}
    ${m.note ? `<div class="muted small">${esc(m.note)}</div>` : ""}</li>`).join("")}</ul>`;
}

function programmeBlock(u, level) {
  const pr = u.programmes;
  if (!pr || level === "phd") return "";
  const notes = pr.notes.map((n) => `<p class="missed">⚠️ ${esc(n)}</p>`).join("");
  const subj = state.lastSubject;
  const head = level === "bachelor" && pr.english_count !== null
    ? `<div class="prog-head">Bachelor's taught in English here: ${pr.english_count === 0 ? "none" : pr.english_count}</div>` : "";
  const matches = pr.matches.length
    ? `${subj && pr.matches[0].match !== "english" ? `<div class="prog-head">Programmes for “${esc(subj)}”</div>` : ""}${programmeList(pr.matches, false)}` : "";
  const body = level === "bachelor" ? (matches || `<div class="small">${esc(pr.english_text || "")}</div>`) : (matches || esc(pr.focus));
  const listLink = level === "bachelor"
    ? link(pr.english_url, "Source: language of teaching")
    : link(pr.list_url, subj ? "See all programmes here" : "Find programmes");
  const all = pr.all_url ? ` · ${link(pr.all_url, "All programmes here, also Norwegian-taught (utdanning.no)")}` : "";
  return `${notes}<div class="programmes"><span>Programmes</span>${head}${body}
    <div class="small">${listLink}${all}</div></div>`;
}

function topProgrammesCard(p) {
  if (!p.subject || p.level !== "master") return "";
  if (!p.top_programmes.length) {
    return `<div class="sum warn" style="margin-top:14px"><h3>Programmes</h3><p>We couldn't match “${esc(p.subject)}” to an English-taught master's at these universities. Try a broader word (for example “computer”, “energy” or “health”), or ${link(p.national_programmes_url, "search all of Norway")}.</p></div>`;
  }
  return `<div class="sum ok" style="margin-top:14px"><h3>Best matches for “${esc(p.subject)}”</h3>
    ${programmeList(p.top_programmes, true)}
    <p class="small">English-taught master's from each university's official list. Always check the programme's admission requirements. ${link(p.national_programmes_url, "More in all of Norway")}</p></div>`;
}

function deadlineOverview(p) {
  const groups = p.deadline_overview || [];
  if (!groups.length) return "";
  const rows = groups.map((g) => {
    const names = g.universities.map((u) => u.fits
      ? `<b>${esc(UNI_SHORT[u.id] || u.name)}</b>`
      : `<span class="unfit" title="No matching programme found">${esc(UNI_SHORT[u.id] || u.name)}</span>`).join(", ");
    return `<li class="${g.all_unfit ? "dim" : ""}"><span class="dl-date">${fmtDate(g.date)}</span>
      <span class="dl-unis">${names}</span>
      <span class="dl-left">${g.days_left} days left · starts ${esc(g.starts)}</span></li>`;
  }).join("");
  const anyUnfit = groups.some((g) => g.universities.some((u) => !u.fits));
  return `<div class="next-dl"><span>Your deadlines</span><ul class="dl-list">${rows}</ul>
    ${anyUnfit ? `<div class="dl-note">Grey: no matching programme found there.</div>` : ""}</div>`;
}

function gsuCard(g) {
  if (!g) return "";
  const own = g.country_text
    ? `<p><b>From ${esc(g.country)}:</b> ${esc(g.country_text)} ${link(g.country_url, "Source")}</p>`
    : `<p>Look up ${esc(g.country)} in the GSU list to see what you need.</p>`;
  return `<div class="sum warn"><h3>School level for a bachelor's</h3><div class="big">Check the GSU list</div>
    <p>${esc(g.text)}</p>${own}<p class="small">${link(g.url, "GSU list (HK-dir)")}</p></div>`;
}

function renderPlan(p) {
  state.lastSubject = p.subject || "";
  $("planEmpty").hidden = true;
  const el = $("planContent");
  el.hidden = false;
  const showEnglish = p.level !== "phd";
  const warnings = p.warnings.length
    ? `<div class="warnbox" role="alert">${p.warnings.map((w) => `<p>⚠️ ${esc(w.text)}${w.suggestion ? ` <button type="button" class="link-btn" data-fill="${w.field}" data-value="${esc(w.suggestion)}" data-rebuild="1">Use ${esc(w.suggestion)}</button>` : ""}</p>`).join("")}</div>` : "";
  const nd = deadlineOverview(p);
  el.innerHTML = `
    <div class="plan-head">
      <div>
        <h2>Your plan: ${esc(p.level_info.name)}${p.subject ? ` in ${esc(p.subject)}` : ""}</h2>
        <p class="muted small">${esc(p.applicant_label)} · citizen of ${esc(p.citizenship)} · studied in ${esc(p.education_country)} · data checked ${fmtDate(p.checked)}</p>
      </div>
      <button class="ghost-btn no-print" id="printBtn">Save as PDF</button>
    </div>
    ${warnings}${nd}${topProgrammesCard(p)}
    <div class="sum info" style="margin-top:14px"><h3>How it works</h3><p>${esc(p.level_info.text)}</p><p class="small">${link(p.level_info.url, "Source")}</p></div>
    <div class="summary">${permitCard(p)}${gsuCard(p.gsu)}${feeCard(p)}${showEnglish ? englishCard(p.english) : ""}${norwegianCard(p.norwegian)}</div>
    <h3 class="section-title">${p.level === "phd" ? "Where to look for PhD positions" : "Universities, soonest deadline first"}</h3>
    ${p.level !== "phd" ? `<p class="small" style="margin-top:-6px">${link(p.national_programmes_url, "Search all English-taught programmes in Norway (Study in Norway)")}</p>` : ""}
    ${p.level === "bachelor" || p.level === "master" ? `<p class="muted small" style="margin-top:-6px">Deadlines shown are the ones for your situation. Next deadlines assume the same dates as this year.</p>` : ""}
    <div class="uni-list">${p.universities.map((u) => uniCard(u, p.english, p.level)).join("") || `<p class="muted">No universities in these cities yet.</p>`}</div>
    <h3 class="section-title">Your next steps <span class="progress" id="stepProgress"></span></h3>
    <ol class="steps">${p.steps.map((s) => `<li><label><input type="checkbox"> <span>${esc(s)}</span></label></li>`).join("")}</ol>
    <div class="disclaimer">⚠️ ${esc(p.disclaimer)}</div>`;
  $("printBtn").addEventListener("click", () => window.print());
  setupSteps(p.level);
  $("udiBtn")?.addEventListener("click", () => loadUdi(p.citizenship));
}

function setupSteps(level) {
  const key = `studypath-steps-${level}`;
  let done = [];
  try { done = JSON.parse(localStorage.getItem(key) || "[]"); } catch { done = []; }
  const boxes = [...document.querySelectorAll(".steps input")];
  const update = () => {
    const n = boxes.filter((b) => b.checked).length;
    $("stepProgress").textContent = `${n} of ${boxes.length} done`;
    try { localStorage.setItem(key, JSON.stringify(boxes.map((b) => b.checked))); } catch { /* storage off */ }
  };
  boxes.forEach((b, i) => { b.checked = !!done[i]; b.addEventListener("change", update); });
  update();
}

async function loadUdi(citizenship) {
  const box = $("udiBox");
  box.className = "udi-box";
  box.textContent = "Reading UDI's page…";
  try {
    const r = await api(`/api/udi?citizenship=${encodeURIComponent(citizenship)}`);
    box.innerHTML = `${r.ok ? `<b>From UDI, read ${esc(r.fetched_at)}:</b>\n` : ""}${esc(r.text)}\n\n${link(r.url, "Open UDI's page for " + r.country)}`;
  } catch (err) {
    box.textContent = err.message;
  }
}

async function buildPlan(e) {
  e?.preventDefault();
  if (!validateForm()) return;
  const btn = $("buildBtn");
  btn.disabled = true;
  btn.textContent = "Building your plan…";
  $("formError").hidden = true;
  try {
    const p = await api("/api/plan", { method: "POST", body: JSON.stringify(readProfile()) });
    renderPlan(p);
    state.planBuilt = true;
    $("staleBanner").hidden = true;
    state.sessionId = newSessionId();
    $("planContent").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    $("formError").textContent = err.message;
    $("formError").hidden = false;
  } finally {
    btn.disabled = false;
    btn.textContent = state.planBuilt ? "Update my plan" : "Build my plan";
  }
}

// ---------- Chat ----------
function addMessage(role, html, tools = []) {
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.innerHTML = (tools.length ? `<div class="tools">${tools.map((t) => `<span class="tool">🔧 ${esc(t.name)}</span>`).join("")}</div>` : "") + html;
  $("messages").appendChild(div);
  $("messages").scrollTop = $("messages").scrollHeight;
  return div;
}
function md(text) {
  const html = window.marked ? marked.parse(text)
    : esc(text).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\n/g, "<br>");
  return window.DOMPurify ? DOMPurify.sanitize(html) : html;
}

async function sendMessage(text) {
  text = text.trim();
  if (!text) return;
  $("chatInput").value = "";
  $("sendBtn").disabled = true;
  addMessage("user", esc(text));
  const typing = addMessage("bot", `<span class="typing"><span></span><span></span><span></span></span>`);
  try {
    const res = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message: text, session_id: state.sessionId, profile: readProfile() }),
    });
    typing.remove();
    addMessage("bot", md(res.reply), res.tool_calls);
  } catch (err) {
    typing.remove();
    addMessage("bot error", esc(err.message));
  } finally {
    $("sendBtn").disabled = false;
    $("chatInput").focus();
  }
}

// ---------- Wiring ----------
async function init() {
  $("intakeForm").addEventListener("submit", buildPlan);
  ["citizenship", "level"].forEach((id) => $(id).addEventListener("input", updateForm));
  document.querySelectorAll('input[name="lives"]').forEach((r) => r.addEventListener("change", updateForm));
  $("allNorway").addEventListener("change", (e) => {
    document.querySelectorAll("#cityList input").forEach((c) => { c.disabled = e.target.checked; if (e.target.checked) c.checked = false; });
  });
  $("englishTest").addEventListener("change", (e) => {
    const r = SCORE_RANGE[e.target.value];
    $("englishScore").disabled = !r;
    if (!r) $("englishScore").value = "";
    if (r) Object.assign($("englishScore"), { min: r[0], max: r[1], step: r[2], placeholder: r[3] });
    checkScore();
  });
  $("englishScore").addEventListener("input", checkScore);
  ["citizenship", "educationCountry"].forEach((id) => {
    $(id).addEventListener("change", () => checkCountry(id));
    $(id).addEventListener("input", () => { if ($(id).classList.contains("invalid")) fieldMsg(id, ""); });
  });
  $("intakeForm").addEventListener("input", markStale);
  $("intakeForm").addEventListener("change", markStale);
  $("staleBanner").addEventListener("click", buildPlan);
  // "Did you mean …?" buttons, in the form and in the plan
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-fill]");
    if (!b) return;
    $(b.dataset.fill).value = b.dataset.value;
    fieldMsg(b.dataset.fill, "");
    updateForm();
    if (b.dataset.rebuild) buildPlan();
  });
  $("suggestions").innerHTML = SUGGESTIONS.map((s) => `<button type="button">${esc(s)}</button>`).join("");
  $("suggestions").addEventListener("click", (e) => e.target.tagName === "BUTTON" && sendMessage(e.target.textContent));
  $("chatForm").addEventListener("submit", (e) => { e.preventDefault(); sendMessage($("chatInput").value); });
  window.addEventListener("beforeprint", () => document.querySelectorAll("details").forEach((d) => (d.open = true)));

  addMessage("bot", md("Hi! I'm **StudyPath**. I help anyone who wants to study in Norway, from abroad or already living here: bachelor's, master's, PhD or single courses.\n\nFill in the form, or just ask me a question."));
  await loadOptions();
  updateForm();
}

init().catch((e) => addMessage("bot error", esc(e.message)));
