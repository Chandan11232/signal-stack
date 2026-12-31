// Signal Stack — Interactive Mission Control SPA
const API = "/api";

const state = {
  companies: [],
  activeCompanyId: null,
  company: null,
  view: "setup",
  interview: { questions: [], total: 10 },
  sources: [],
  crawlRuns: [],
  uploads: [],
  signals: [],
  briefs: [],
  selectedBriefId: null,
  audits: [],
  jobLogs: [],
  health: null,
  stackTab: "all",
  feedFilters: {
    category: "",
    competitor_id: "",
    sentiment: "",
    urgency: "",
    verification_status: "",
    min_relevance: 0,
    sort_by: "rank",
    search: "",
  },
};

function esc(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showBanner(msg, type = "info", loading = false) {
  const el = document.getElementById("status-banner");
  const styles = {
    info: "bg-indigo-950/90 text-indigo-100 border border-indigo-500/40",
    success: "bg-emerald-950/90 text-emerald-100 border border-emerald-500/40",
    error: "bg-rose-950/90 text-rose-100 border border-rose-500/40",
  };
  el.className = `mx-6 mt-4 px-4 py-3 rounded-xl text-sm flex items-center gap-3 shadow-lg ${styles[type] || styles.info}`;
  el.innerHTML = `${loading ? '<span class="spinner"></span>' : type === "success" ? "<span>✨</span>" : type === "error" ? "<span>⚠️</span>" : "<span>📡</span>"}<span>${esc(msg)}</span>`;
  el.classList.remove("hidden");
  if (!loading) {
    clearTimeout(window._bannerTimer);
    window._bannerTimer = setTimeout(() => el.classList.add("hidden"), 5500);
  }
}

function hideBanner() {
  document.getElementById("status-banner").classList.add("hidden");
}

async function apiFetch(path, options = {}) {
  const res = await fetch(API + path, options);
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`HTTP ${res.status}: ${txt.slice(0, 220)}`);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("application/json") ? res.json() : res.text();
}

const VIEW_META = {
  setup: ["🚀 Company Setup & Verified Research", "Onboard any company, crawl public pages, and separate verified facts from assumptions."],
  profile: ["🧬 Company Intelligence Profile", "Living strategic DNA. Edit priorities anytime and trigger Signal Stack reassessment."],
  interview: ["🎙️ Adaptive Founder Interview", "10 bespoke questions that adapt to your business and prior answers in real time."],
  stack: ["📡 Live Signal Stack", "Interactive 4-quadrant radar across Customers, Competitors, Market & Internal data."],
  sources: ["🛰️ Source Manager & Health", "Approve discoveries, inspect robots.txt/HTTP health, crawl runs & monthly audits."],
  feed: ["⚡ Ranked Intelligence Feed", "Evidence separated from AI strategy, scored on Reliability, Evidence & Relevance."],
  brief: ["📰 Monday Morning Intelligence Brief", "CEO-grade 10-section briefing with action tracking and email-ready export."],
  settings: ["⚙️ Automation & Scheduler", "Configure weekly brief delivery, monthly health audits, and monitor job logs."],
};

// ---------------- Interactive SVG Radar Component ----------------
function buildSignalRadarSVG(counts = { customers: 6, competitors: 8, market: 6, internal: 1 }) {
  const mkBlips = (n, xRange, yRange, color, cat) => {
    const count = Math.min(8, Math.max(1, n));
    let out = "";
    for (let i = 0; i < count; i++) {
      const seed = (i + 1) * 1.618;
      const cx = Math.round(xRange[0] + ((seed * 37) % 1) * (xRange[1] - xRange[0]));
      const cy = Math.round(yRange[0] + ((seed * 71) % 1) * (yRange[1] - yRange[0]));
      const delay = (i * 0.35).toFixed(2);
      out += `<circle class="blip cursor-pointer" onclick="jumpToCategory('${cat}')" cx="${cx}" cy="${cy}" r="4.2" fill="${color}" style="animation-delay:${delay}s"><title>${cat.toUpperCase()} (${n} sources) — Click to filter feed</title></circle>`;
    }
    return out;
  };

  return `
    <svg viewBox="0 0 240 240" class="w-52 h-52 mx-auto select-none">
      <defs>
        <radialGradient id="sweepGrad" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stop-color="#06b6d4" stop-opacity="0.32" />
          <stop offset="100%" stop-color="#6366f1" stop-opacity="0" />
        </radialGradient>
      </defs>
      <circle cx="120" cy="120" r="106" fill="rgba(15,23,42,0.75)" stroke="rgba(99,102,241,0.3)" stroke-width="1.2"/>
      <circle cx="120" cy="120" r="74" fill="none" stroke="rgba(148,163,184,0.18)" stroke-dasharray="3 3"/>
      <circle cx="120" cy="120" r="42" fill="none" stroke="rgba(148,163,184,0.18)" stroke-dasharray="3 3"/>
      <line x1="120" y1="14" x2="120" y2="226" stroke="rgba(148,163,184,0.16)"/>
      <line x1="14" y1="120" x2="226" y2="120" stroke="rgba(148,163,184,0.16)"/>

      <!-- Rotating radar beam -->
      <g class="radar-sweep">
        <path d="M120,120 L120,14 A106,106 0 0,1 212,67 Z" fill="url(#sweepGrad)"/>
        <line x1="120" y1="120" x2="120" y2="14" stroke="#22d3ee" stroke-width="1.5" opacity="0.8"/>
      </g>

      <!-- Quadrant Labels -->
      <text x="58" y="34" fill="#818cf8" font-size="8.5" font-weight="700" text-anchor="middle" class="cursor-pointer" onclick="jumpToCategory('customers')">CUSTOMERS</text>
      <text x="182" y="34" fill="#fb7185" font-size="8.5" font-weight="700" text-anchor="middle" class="cursor-pointer" onclick="jumpToCategory('competitors')">COMPETITORS</text>
      <text x="58" y="214" fill="#34d399" font-size="8.5" font-weight="700" text-anchor="middle" class="cursor-pointer" onclick="jumpToCategory('market')">MARKET</text>
      <text x="182" y="214" fill="#fbbf24" font-size="8.5" font-weight="700" text-anchor="middle" class="cursor-pointer" onclick="jumpToCategory('internal')">INTERNAL</text>

      ${mkBlips(counts.customers, [38, 106], [46, 106], "#818cf8", "customers")}
      ${mkBlips(counts.competitors, [134, 202], [46, 106], "#fb7185", "competitors")}
      ${mkBlips(counts.market, [38, 106], [134, 194], "#34d399", "market")}
      ${mkBlips(counts.internal, [134, 196], [134, 194], "#fbbf24", "internal")}

      <circle cx="120" cy="120" r="5" fill="#22d3ee"/>
    </svg>
  `;
}

window.jumpToCategory = (cat) => {
  state.feedFilters.category = cat;
  switchView("feed");
};

function scoreRingSVG(score) {
  const s = Math.max(0, Math.min(100, Math.round(score || 0)));
  const r = 18;
  const circ = 2 * Math.PI * r;
  const offset = circ - (s / 100) * circ;
  const color = s >= 78 ? "#34d399" : s >= 60 ? "#38bdf8" : s >= 45 ? "#fbbf24" : "#94a3b8";
  return `
    <div class="relative w-12 h-12 flex items-center justify-center shrink-0">
      <svg class="w-12 h-12 -rotate-90" viewBox="0 0 44 44">
        <circle cx="22" cy="22" r="${r}" fill="none" stroke="rgba(148,163,184,0.18)" stroke-width="3.5"/>
        <circle cx="22" cy="22" r="${r}" fill="none" stroke="${color}" stroke-width="3.5" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}" stroke-linecap="round"/>
      </svg>
      <span class="absolute font-mono-num text-[11px] font-bold text-white">${s}</span>
    </div>
  `;
}

function miniBar(label, val, colorClass) {
  const v = Math.max(0, Math.min(100, Number(val || 0)));
  return `
    <div class="flex-1 min-w-[115px]">
      <div class="flex justify-between text-[10px] text-slate-400 mb-1">
        <span>${label}</span><span class="font-mono-num text-slate-200 font-semibold">${v}</span>
      </div>
      <div class="h-1.5 rounded-full bg-slate-800 overflow-hidden">
        <div class="h-full rounded-full ${colorClass}" style="width:${v}%"></div>
      </div>
    </div>
  `;
}

// ---------------- Command Palette (Cmd+K) ----------------
window.openCommandPalette = () => {
  const modal = document.getElementById("cmd-modal");
  const input = document.getElementById("cmd-input");
  modal.classList.remove("hidden");
  input.value = "";
  renderCommandList("");
  setTimeout(() => input.focus(), 20);
};

window.closeCommandPalette = () => {
  document.getElementById("cmd-modal").classList.add("hidden");
};

function renderCommandList(q) {
  const query = q.toLowerCase().trim();
  const actions = [
    ...Object.entries(VIEW_META).map(([id, [label]]) => ({
      title: `Go to ${label}`,
      tag: "VIEW",
      run: () => switchView(id),
    })),
    ...state.companies.map((c) => ({
      title: `Switch target → ${c.name} (${c.signals_count} signals)`,
      tag: "COMPANY",
      run: () => selectCompany(c.id),
    })),
    { title: "⚡ Crawl & Analyze Approved Sources Now", tag: "ACTION", run: () => runCrawlNow() },
    { title: "📰 Generate Monday Morning Brief Now", tag: "ACTION", run: () => generateBriefNow(false) },
    { title: "🛰️ Run Monthly Source-Health Audit", tag: "ACTION", run: () => runMonthlyAuditNow() },
  ].filter((a) => !query || a.title.toLowerCase().includes(query) || a.tag.toLowerCase().includes(query));

  window._cmdActions = actions;
  document.getElementById("cmd-list").innerHTML = actions
    .map(
      (a, idx) => `
      <button onclick="execCmd(${idx})" class="w-full text-left px-3 py-2.5 rounded-lg hover:bg-indigo-500/20 text-slate-200 hover:text-white flex items-center justify-between transition">
        <span>${esc(a.title)}</span>
        <span class="badge bg-slate-800 text-cyan-300 font-mono-num text-[10px]">${a.tag}</span>
      </button>
    `
    )
    .join("") || `<div class="p-4 text-center text-slate-500">No matching commands</div>`;
}

window.execCmd = (idx) => {
  closeCommandPalette();
  window._cmdActions?.[idx]?.run();
};

document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    const modal = document.getElementById("cmd-modal");
    modal.classList.contains("hidden") ? openCommandPalette() : closeCommandPalette();
  } else if (e.key === "Escape") {
    closeCommandPalette();
  }
});

// ---------------- Boot & Navigation ----------------
async function init() {
  document.getElementById("cmd-input").addEventListener("input", (e) => renderCommandList(e.target.value));

  try {
    state.health = await apiFetch("/health");
    document.getElementById("system-status").innerHTML = `
      <div class="flex items-center justify-between">
        <span class="flex items-center gap-1.5 text-emerald-400 font-semibold">
          <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span> Engine Live
        </span>
        <span class="font-mono-num text-[10px] text-cyan-400">${state.health.scheduled_jobs.length} cron jobs</span>
      </div>
      <div class="mt-1.5 text-[10px] text-slate-400 truncate">LLM: <span class="text-slate-200">${esc(state.health.llm.model)}</span></div>
    `;
  } catch (e) {
    document.getElementById("system-status").textContent = "Backend unreachable";
  }

  document.querySelectorAll("#sidebar-nav .nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.getElementById("company-switcher").addEventListener("change", async (e) => {
    state.activeCompanyId = e.target.value ? Number(e.target.value) : null;
    state.selectedBriefId = null;
    await loadActiveCompany();
    renderCurrentView();
  });

  await loadCompanies();
  renderCurrentView();
}

async function loadCompanies() {
  state.companies = await apiFetch("/companies");
  const sel = document.getElementById("company-switcher");
  if (!state.companies.length) {
    sel.innerHTML = `<option value="">No companies yet</option>`;
    state.activeCompanyId = null;
    state.company = null;
    return;
  }
  if (!state.activeCompanyId || !state.companies.some((c) => c.id === state.activeCompanyId)) {
    state.activeCompanyId = state.companies[0].id;
  }
  sel.innerHTML = state.companies
    .map((c) => `<option value="${c.id}" ${c.id === state.activeCompanyId ? "selected" : ""}>${esc(c.name)} (${c.signals_count} signals)</option>`)
    .join("");
  await loadActiveCompany();
}

async function loadActiveCompany() {
  if (!state.activeCompanyId) {
    state.company = null;
    return;
  }
  state.company = await apiFetch(`/companies/${state.activeCompanyId}`);
  const counts = state.company.counts || {};
  const setB = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
  setB("nav-badge-src", counts.sources_approved ?? "04");
  setB("nav-badge-sig", counts.signals_total ?? "06");
  setB("nav-badge-br", counts.briefs_total ?? "07");
}

async function switchView(view) {
  state.view = view;
  document.querySelectorAll("#sidebar-nav .nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === view);
  });
  const [title, sub] = VIEW_META[view] || [view, ""];
  document.getElementById("view-title").textContent = title;
  document.getElementById("view-subtitle").textContent = sub;
  const vc = document.getElementById("view-container");
  vc.classList.remove("view-enter");
  void vc.offsetWidth;
  vc.classList.add("view-enter");
  await renderCurrentView();
}

async function renderCurrentView() {
  const container = document.getElementById("view-container");
  const topActions = document.getElementById("top-actions");
  topActions.innerHTML = "";

  if (state.view === "setup") return renderSetupView(container);
  if (!state.activeCompanyId || !state.company) {
    container.innerHTML = `<div class="glass rounded-2xl p-10 text-center text-slate-400">Create or select a company in <strong class="text-white">Company Setup</strong> first.</div>`;
    return;
  }

  if (state.view === "profile") return renderProfileView(container);
  if (state.view === "interview") return renderInterviewView(container);
  if (state.view === "stack") return renderStackView(container, topActions);
  if (state.view === "sources") return renderSourcesView(container, topActions);
  if (state.view === "feed") return renderFeedView(container, topActions);
  if (state.view === "brief") return renderBriefView(container, topActions);
  if (state.view === "settings") return renderSettingsView(container);
}

// ==================== 1. COMPANY SETUP ====================
function renderSetupView(el) {
  const c = state.company;
  const research = c?.initial_research || {};
  const verified = research.verified_facts || [];
  const assumptions = research.assumptions || [];

  el.innerHTML = `
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <!-- Left: Add + Target Roster -->
      <div class="space-y-5">
        <div class="glass rounded-2xl p-5">
          <div class="flex items-center gap-2 mb-1">
            <span class="text-lg">✨</span>
            <h2 class="font-bold text-white">Launch New Target</h2>
          </div>
          <p class="text-xs text-slate-400 mb-4">Drop any company name & URL to crawl its site and map verified facts.</p>
          <form id="new-company-form" class="space-y-3">
            <div>
              <label class="block text-[11px] font-semibold text-slate-300 mb-1">Company Name</label>
              <input id="nc-name" required placeholder="e.g., MeetUniversity" class="w-full input-dark px-3 py-2 text-sm" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-slate-300 mb-1">Website URL</label>
              <input id="nc-url" required placeholder="https://www.meetuniversity.com" class="w-full input-dark px-3 py-2 text-sm" />
            </div>
            <button type="submit" class="w-full btn-glow py-2.5 rounded-xl text-sm">
              Scan & Run Initial Research →
            </button>
          </form>
        </div>

        <div class="glass rounded-2xl p-5">
          <h3 class="text-[11px] font-bold uppercase tracking-widest text-slate-400 mb-3">Monitored Companies (${state.companies.length})</h3>
          <div class="space-y-2.5">
            ${state.companies.map((co) => `
              <div onclick="selectCompany(${co.id})" class="p-3.5 rounded-xl cursor-pointer transition border ${co.id === state.activeCompanyId ? "border-indigo-500/70 bg-indigo-500/15 shadow-lg shadow-indigo-500/10" : "border-slate-800 bg-slate-900/50 hover:border-slate-600"}">
                <div class="flex items-center justify-between">
                  <div class="font-bold text-sm text-white truncate">${esc(co.name)}</div>
                  ${co.id === state.activeCompanyId ? `<span class="badge bg-indigo-500/30 text-indigo-200 border border-indigo-400/40">Active</span>` : `<span class="text-[11px] text-cyan-400">Open →</span>`}
                </div>
                <div class="text-[11px] text-slate-400 truncate mt-0.5">${esc(co.industry || co.website)}</div>
                <div class="flex flex-wrap gap-2 mt-2 text-[10px] font-mono-num text-slate-300">
                  <span class="px-1.5 py-0.5 rounded bg-slate-800/90">${co.approved_sources} src</span>
                  <span class="px-1.5 py-0.5 rounded bg-slate-800/90">${co.competitors_count} comp</span>
                  <span class="px-1.5 py-0.5 rounded bg-cyan-950/80 text-cyan-300">${co.signals_count} signals</span>
                  <span class="px-1.5 py-0.5 rounded bg-emerald-950/80 text-emerald-300">${co.briefs_count} brief</span>
                </div>
              </div>
            `).join("") || `<div class="text-xs text-slate-500">No companies configured yet.</div>`}
          </div>
        </div>
      </div>

      <!-- Right: Active Company Intelligence Briefing Card -->
      <div class="lg:col-span-2 space-y-5">
        ${c ? `
          <div class="glass rounded-2xl p-6">
            <div class="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-5">
              <div class="max-w-xl">
                <div class="flex items-center gap-2.5">
                  <h2 class="text-2xl font-bold text-white">${esc(c.name)}</h2>
                  <span class="badge bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 uppercase">${esc(c.status)}</span>
                </div>
                <a href="${esc(c.website)}" target="_blank" class="text-xs text-cyan-400 hover:underline mt-0.5 inline-block">${esc(c.website)} ↗</a>
                <p class="text-sm text-slate-300 mt-3 leading-relaxed">${esc(research.company_summary || "Run initial research to inspect verified facts and assumptions.")}</p>
              </div>
              <div class="flex flex-col gap-2 shrink-0">
                <button onclick="switchView('interview')" class="btn-glow px-4 py-2 rounded-xl text-xs">Continue to AI Interview →</button>
                <button onclick="runResearch()" class="px-4 py-2 rounded-xl bg-slate-800/90 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700 transition">🔄 Refresh Research</button>
              </div>
            </div>

            <!-- Interactive Quick-Jump KPI Strip -->
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-5">
              <button onclick="switchView('stack')" class="glass-hover p-3 rounded-xl bg-slate-900/70 border border-slate-800 text-left">
                <div class="text-[10px] uppercase tracking-wider text-slate-400">Approved Sources</div>
                <div class="text-2xl font-mono-num font-bold text-indigo-400 mt-0.5">${c.counts?.sources_approved || 0}</div>
              </button>
              <button onclick="switchView('stack')" class="glass-hover p-3 rounded-xl bg-slate-900/70 border border-slate-800 text-left">
                <div class="text-[10px] uppercase tracking-wider text-slate-400">Competitors</div>
                <div class="text-2xl font-mono-num font-bold text-rose-400 mt-0.5">${(c.competitors || []).length}</div>
              </button>
              <button onclick="switchView('feed')" class="glass-hover p-3 rounded-xl bg-slate-900/70 border border-slate-800 text-left">
                <div class="text-[10px] uppercase tracking-wider text-slate-400">Signals Tracked</div>
                <div class="text-2xl font-mono-num font-bold text-cyan-400 mt-0.5">${c.counts?.signals_total || 0}</div>
              </button>
              <button onclick="switchView('brief')" class="glass-hover p-3 rounded-xl bg-slate-900/70 border border-slate-800 text-left">
                <div class="text-[10px] uppercase tracking-wider text-slate-400">Monday Briefs</div>
                <div class="text-2xl font-mono-num font-bold text-emerald-400 mt-0.5">${c.counts?.briefs_total || 0}</div>
              </button>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mt-5">
              <div class="rounded-xl p-4 bg-emerald-950/35 border border-emerald-500/30">
                <h3 class="text-xs font-bold uppercase tracking-wider text-emerald-300 mb-3 flex items-center gap-1.5">
                  <span>✅</span> Verified Facts (${verified.length})
                </h3>
                <ul class="space-y-3 text-xs">
                  ${verified.map((f) => `
                    <li class="border-b border-emerald-500/15 pb-2.5 last:border-0">
                      <div class="font-semibold text-white">${esc(f.fact)}</div>
                      <div class="text-slate-400 mt-1 italic">"${esc(f.evidence_snippet || "")}"</div>
                      ${f.source_url ? `<a href="${esc(f.source_url)}" target="_blank" class="text-emerald-400 hover:underline break-all mt-0.5 inline-block">${esc(f.source_url)} ↗</a>` : ""}
                    </li>
                  `).join("") || `<li class="text-slate-500">No verified facts yet.</li>`}
                </ul>
              </div>

              <div class="rounded-xl p-4 bg-amber-950/30 border border-amber-500/30">
                <h3 class="text-xs font-bold uppercase tracking-wider text-amber-300 mb-3 flex items-center gap-1.5">
                  <span>🔎</span> Assumptions to Verify (${assumptions.length})
                </h3>
                <ul class="space-y-3 text-xs">
                  ${assumptions.map((a) => `
                    <li class="border-b border-amber-500/15 pb-2.5 last:border-0">
                      <div class="font-semibold text-white">${esc(a.assumption)}</div>
                      <div class="text-slate-400 mt-1">Rationale: ${esc(a.rationale || "")}</div>
                      ${a.verify_in_interview ? `<div class="text-amber-300 mt-1">Interview probe: ${esc(a.verify_in_interview)}</div>` : ""}
                    </li>
                  `).join("") || `<li class="text-slate-500">No assumptions logged yet.</li>`}
                </ul>
              </div>
            </div>
          </div>
        ` : `<div class="glass rounded-2xl p-12 text-center text-slate-400">Create a company on the left to begin scanning.</div>`}
      </div>
    </div>
  `;

  document.getElementById("new-company-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = document.getElementById("nc-name").value.trim();
    const website = document.getElementById("nc-url").value.trim();
    try {
      showBanner(`Scanning ${name} and crawling public pages for verified facts...`, "info", true);
      const created = await apiFetch("/companies", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, website }),
      });
      state.activeCompanyId = created.id;
      await apiFetch(`/companies/${created.id}/research`, { method: "POST" });
      await loadCompanies();
      showBanner(`Initial research complete for ${name}! Ready for the Adaptive AI Interview.`, "success");
      renderCurrentView();
    } catch (err) {
      showBanner(`Failed: ${err.message}`, "error");
    }
  });
}

window.selectCompany = async (id) => {
  state.activeCompanyId = id;
  document.getElementById("company-switcher").value = String(id);
  await loadActiveCompany();
  renderCurrentView();
};

window.runResearch = async () => {
  try {
    showBanner("Crawling website & public search to refresh verified facts...", "info", true);
    await apiFetch(`/companies/${state.activeCompanyId}/research`, { method: "POST" });
    await loadCompanies();
    showBanner("Initial research refreshed.", "success");
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

// ==================== 2. INTELLIGENCE PROFILE ====================
async function renderProfileView(el) {
  const p = state.company.profile || {};
  state.audits = await apiFetch(`/companies/${state.activeCompanyId}/audits`);
  const reassessments = state.audits.filter((a) => a.audit_type === "context_reassessment");
  const listToText = (arr) => (Array.isArray(arr) ? arr.join("\n") : "");

  el.innerHTML = `
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <div class="lg:col-span-2 glass rounded-2xl p-6">
        <div class="flex items-center justify-between mb-5">
          <div class="flex items-center gap-2.5">
            <h2 class="font-bold text-white text-base">Strategic Company DNA</h2>
            <span class="badge bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 font-mono-num">v${state.company.context_version || 1}</span>
          </div>
          <span class="text-xs text-slate-400">Edits immediately steer AI analysis</span>
        </div>

        <form id="profile-form" class="space-y-4 text-sm">
          <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div><label class="text-[11px] font-semibold text-slate-400">Industry</label><input id="pf-industry" value="${esc(p.industry || "")}" class="mt-1 w-full input-dark px-3 py-2 text-xs" /></div>
            <div><label class="text-[11px] font-semibold text-slate-400">Sub-Industry</label><input id="pf-sub" value="${esc(p.sub_industry || "")}" class="mt-1 w-full input-dark px-3 py-2 text-xs" /></div>
            <div><label class="text-[11px] font-semibold text-slate-400">Geography</label><input id="pf-geo" value="${esc(p.geography || "")}" class="mt-1 w-full input-dark px-3 py-2 text-xs" /></div>
          </div>
          <div><label class="text-[11px] font-semibold text-slate-400">Executive Summary</label><textarea id="pf-summary" rows="2" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(p.summary || "")}</textarea></div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div><label class="text-[11px] font-semibold text-slate-400">Products & Services (one per line)</label><textarea id="pf-products" rows="3" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(listToText(p.products_services))}</textarea></div>
            <div><label class="text-[11px] font-semibold text-slate-400">Target Customer Segments</label><textarea id="pf-segments" rows="3" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(listToText(p.target_customer_segments))}</textarea></div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div><label class="text-[11px] font-semibold text-slate-400">Positioning</label><textarea id="pf-pos" rows="2" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(p.positioning || "")}</textarea></div>
            <div><label class="text-[11px] font-semibold text-slate-400">Business Model</label><textarea id="pf-biz" rows="2" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(p.business_model || "")}</textarea></div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div><label class="text-[11px] font-semibold text-slate-400">6–12 Month Growth Priorities</label><textarea id="pf-growth" rows="3" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(listToText(p.growth_priorities))}</textarea></div>
            <div><label class="text-[11px] font-semibold text-slate-400">Key Customer Problems</label><textarea id="pf-problems" rows="3" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(listToText(p.key_customer_problems))}</textarea></div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div><label class="text-[11px] font-semibold text-slate-400">Differentiators</label><textarea id="pf-diff" rows="2" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(listToText(p.differentiators))}</textarea></div>
            <div><label class="text-[11px] font-semibold text-slate-400">Founder Decision Priorities</label><textarea id="pf-dec" rows="2" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(listToText(p.decision_priorities))}</textarea></div>
          </div>
          <div><label class="text-[11px] font-semibold text-slate-400">Strategic Pivot / Context Notes</label><textarea id="pf-notes" rows="2" class="mt-1 w-full input-dark px-3 py-2 text-xs">${esc(p.founder_context_notes || "")}</textarea></div>

          <div class="rounded-xl p-4 bg-gradient-to-r from-indigo-950/80 to-cyan-950/60 border border-indigo-500/40">
            <label class="text-xs font-bold text-cyan-300 block mb-1.5">⚡ Strategic Shift Note (triggers automatic Signal Stack Reassessment)</label>
            <input id="pf-change-summary" placeholder="e.g., Expanding focus from UK/US to Germany STEM programs & AI visa readiness" class="w-full input-dark px-3 py-2 text-xs" />
            <div class="flex flex-wrap items-center gap-3 mt-3">
              <button type="button" onclick="saveProfile(true)" class="btn-glow px-4 py-2 rounded-xl text-xs">Save & Reassess Signal Stack ↻</button>
              <button type="button" onclick="saveProfile(false)" class="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold border border-slate-700">Save Profile Only</button>
            </div>
          </div>
        </form>
      </div>

      <div class="glass rounded-2xl p-5">
        <h3 class="font-bold text-white text-sm mb-1">🔄 Context Reassessment Log</h3>
        <p class="text-xs text-slate-400 mb-4">Tracks how Signal Stack adapts whenever your business strategy pivots.</p>
        <div class="space-y-3">
          ${reassessments.map((r) => `
            <div class="rounded-xl p-3.5 text-xs bg-slate-900/75 border border-slate-800">
              <div class="font-mono-num text-[10px] text-cyan-400">${esc(r.created_at.slice(0, 16).replace("T", " "))} UTC</div>
              <p class="mt-1.5 text-slate-200 leading-relaxed">${esc(r.summary)}</p>
              <div class="mt-2.5 flex flex-wrap gap-1.5">
                <span class="badge bg-amber-500/20 text-amber-300">Flagged: ${r.report.flagged_count || 0}</span>
                <span class="badge bg-slate-700 text-slate-300">Archived: ${r.report.archived_count || 0}</span>
                <span class="badge bg-emerald-500/20 text-emerald-300">+${r.report.new_pending_sources_count || 0} New Sources</span>
              </div>
            </div>
          `).join("") || `<div class="text-xs text-slate-500 py-6 text-center">No strategy pivots recorded yet.</div>`}
        </div>
      </div>
    </div>
  `;
}

window.saveProfile = async (reassess) => {
  const splitLines = (id) => document.getElementById(id).value.split("\n").map((s) => s.trim()).filter(Boolean);
  const updated = {
    ...(state.company.profile || {}),
    industry: document.getElementById("pf-industry").value.trim(),
    sub_industry: document.getElementById("pf-sub").value.trim(),
    geography: document.getElementById("pf-geo").value.trim(),
    summary: document.getElementById("pf-summary").value.trim(),
    products_services: splitLines("pf-products"),
    target_customer_segments: splitLines("pf-segments"),
    positioning: document.getElementById("pf-pos").value.trim(),
    business_model: document.getElementById("pf-biz").value.trim(),
    growth_priorities: splitLines("pf-growth"),
    key_customer_problems: splitLines("pf-problems"),
    differentiators: splitLines("pf-diff"),
    decision_priorities: splitLines("pf-dec"),
    founder_context_notes: document.getElementById("pf-notes").value.trim(),
  };
  const changeSummary = document.getElementById("pf-change-summary").value.trim();
  try {
    showBanner(reassess ? "Saving DNA & reassessing Signal Stack relevance..." : "Saving profile...", "info", true);
    await apiFetch(`/companies/${state.activeCompanyId}/profile`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile: updated, reassess_stack: reassess, change_summary: changeSummary }),
    });
    await loadActiveCompany();
    showBanner(reassess ? "Profile updated & Signal Stack reassessed! Inspect new sources in Source Manager." : "Profile saved.", "success");
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

// ==================== 3. ADAPTIVE AI INTERVIEW ====================
async function renderInterviewView(el) {
  state.interview = await apiFetch(`/companies/${state.activeCompanyId}/interview`);
  const qs = state.interview.questions || [];
  const answeredCount = qs.filter((q) => q.answer_text || q.is_skipped).length;
  const activeQ = qs.find((q) => !q.answer_text && !q.is_skipped);
  const done = answeredCount >= 10;

  el.innerHTML = `
    <div class="max-w-4xl mx-auto space-y-5">
      <!-- Progress Header -->
      <div class="glass rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div class="flex items-center gap-4">
          ${scoreRingSVG(answeredCount * 10)}
          <div>
            <div class="font-bold text-white text-base">Adaptive Interview — ${esc(state.company.name)}</div>
            <div class="text-xs text-slate-400 mt-0.5">${answeredCount} of 10 questions completed · Every question adapts to your prior answers</div>
            <div class="flex gap-1 mt-2">
              ${Array.from({ length: 10 }, (_, i) => {
                const q = qs[i];
                const cls = q?.answer_text ? "bg-emerald-400" : q?.is_skipped ? "bg-amber-400" : q ? "bg-cyan-400 animate-pulse" : "bg-slate-800";
                return `<span class="h-1.5 w-6 rounded-full ${cls}"></span>`;
              }).join("")}
            </div>
          </div>
        </div>
        <div class="flex gap-2">
          ${!activeQ && !done ? `<button onclick="startNextQuestion()" class="btn-glow px-4 py-2.5 rounded-xl text-xs">${qs.length ? "Generate Next Question →" : "Start Interview (Q1) →"}</button>` : ""}
          ${done ? `<button onclick="buildStackAndGo()" class="btn-glow px-4 py-2.5 rounded-xl text-xs">✨ Build Custom Signal Stack →</button>` : ""}
        </div>
      </div>

      ${activeQ ? `
        <div class="glass rounded-2xl p-6 border border-cyan-500/50 shadow-xl shadow-cyan-500/10">
          <div class="flex flex-wrap items-center gap-2 mb-3">
            <span class="badge bg-gradient-to-r from-indigo-500 to-cyan-500 text-white font-mono-num">QUESTION ${activeQ.question_number} / 10</span>
            <span class="badge bg-slate-800 text-cyan-300 border border-slate-700">${esc(activeQ.topic)}</span>
            ${activeQ.is_followup ? `<span class="badge bg-purple-500/25 text-purple-200 border border-purple-400/30">⚡ Adaptive Follow-up</span>` : ""}
          </div>
          <h3 class="text-lg font-bold text-white leading-snug">${esc(activeQ.question_text)}</h3>
          ${activeQ.rationale ? `<p class="text-xs text-slate-400 mt-2">💡 Why this matters: ${esc(activeQ.rationale)}</p>` : ""}
          <textarea id="iq-answer" rows="4" placeholder="Share your founder perspective... (Press ⌘+Enter to submit)" class="mt-4 w-full input-dark p-3.5 text-sm"></textarea>
          <div class="flex items-center justify-between mt-3">
            <button onclick="submitAnswer(${activeQ.id}, true)" class="text-xs text-slate-400 hover:text-amber-300 transition">Skip (Confidential)</button>
            <button onclick="submitAnswer(${activeQ.id}, false)" class="btn-glow px-5 py-2 rounded-xl text-sm">Submit & Next Question →</button>
          </div>
        </div>
      ` : ""}

      <!-- Transcript Cards -->
      <div class="space-y-3">
        ${qs.filter((q) => q.answer_text || q.is_skipped).map((q) => `
          <div class="glass glass-hover rounded-2xl p-4">
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <span class="badge bg-indigo-500/20 text-indigo-300 font-mono-num">Q${q.question_number}</span>
                <span class="text-xs font-bold text-cyan-300">${esc(q.topic)}</span>
              </div>
              <button onclick="editOldAnswer(${q.id})" class="text-xs text-slate-400 hover:text-white transition">✏️ Edit</button>
            </div>
            <p class="text-sm font-semibold text-white mt-2">${esc(q.question_text)}</p>
            <div id="ans-display-${q.id}" class="mt-2.5 text-xs leading-relaxed ${q.is_skipped ? "italic text-amber-300/80 bg-amber-950/25 border border-amber-500/20" : "text-slate-200 bg-slate-900/80 border border-slate-800"} p-3.5 rounded-xl">
              ${q.is_skipped ? "🔒 Skipped (marked confidential by founder)" : esc(q.answer_text)}
            </div>
          </div>
        `).join("")}
      </div>
    </div>
  `;

  const ansBox = document.getElementById("iq-answer");
  if (ansBox && activeQ) {
    ansBox.focus();
    ansBox.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") submitAnswer(activeQ.id, false);
    });
  }
}

window.startNextQuestion = async () => {
  try {
    showBanner("Crafting next tailored founder question from company research...", "info", true);
    await apiFetch(`/companies/${state.activeCompanyId}/interview/next`, { method: "POST" });
    hideBanner();
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

window.submitAnswer = async (qid, skip) => {
  const answer_text = skip ? null : document.getElementById("iq-answer").value.trim();
  if (!skip && !answer_text) return showBanner("Type an answer or click Skip.", "error");
  try {
    showBanner("Updating Company DNA and generating next adaptive question...", "info", true);
    await apiFetch(`/companies/${state.activeCompanyId}/interview/answer`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question_id: qid, answer_text, skip }),
    });
    await loadActiveCompany();
    hideBanner();
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

window.editOldAnswer = (qid) => {
  const q = state.interview.questions.find((x) => x.id === qid);
  const box = document.getElementById(`ans-display-${qid}`);
  box.innerHTML = `
    <textarea id="edit-ans-${qid}" rows="3" class="w-full input-dark p-2.5 text-xs">${esc(q.answer_text || "")}</textarea>
    <div class="mt-2 flex gap-2">
      <button onclick="saveEditedAnswer(${qid})" class="btn-glow px-3.5 py-1.5 rounded-lg text-xs">Save & Re-synthesize</button>
      <button onclick="renderCurrentView()" class="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs">Cancel</button>
    </div>
  `;
};

window.saveEditedAnswer = async (qid) => {
  const val = document.getElementById(`edit-ans-${qid}`).value.trim();
  try {
    showBanner("Re-synthesizing Company Intelligence Profile...", "info", true);
    await apiFetch(`/companies/${state.activeCompanyId}/interview/answer`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question_id: qid, answer_text: val, skip: false }),
    });
    await loadActiveCompany();
    showBanner("Answer & profile updated.", "success");
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

window.buildStackAndGo = async () => {
  try {
    showBanner("Discovering competitors & building 4-quadrant Signal Stack...", "info", true);
    await apiFetch(`/companies/${state.activeCompanyId}/signal-stack/build`, { method: "POST" });
    await loadCompanies();
    showBanner("Signal Stack built!", "success");
    switchView("stack");
  } catch (err) {
    showBanner(err.message, "error");
  }
};

// ==================== 4. SIGNAL STACK ====================
async function renderStackView(el, topActions) {
  [state.sources, state.uploads] = await Promise.all([
    apiFetch(`/companies/${state.activeCompanyId}/sources`),
    apiFetch(`/companies/${state.activeCompanyId}/internal-uploads`),
  ]);
  const comps = state.company.competitors || [];

  topActions.innerHTML = `
    <button onclick="buildStackNow()" class="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold border border-slate-700">🔭 Discover / Rebuild</button>
    <button onclick="runCrawlNow()" class="btn-glow px-4 py-2 rounded-xl text-xs">⚡ Crawl & Analyze</button>
  `;

  const byCat = { customers: [], competitors: [], market: [], internal: [] };
  state.sources.filter((s) => s.status !== "archived").forEach((s) => (byCat[s.category] = byCat[s.category] || []).push(s));

  const renderSrcList = (list) =>
    list.map((s) => `
      <div class="glass-hover p-3.5 rounded-xl bg-slate-900/75 border border-slate-800">
        <div class="flex items-start justify-between gap-2">
          <div class="font-semibold text-sm text-white">${esc(s.name)}</div>
          <div class="flex gap-1 shrink-0">
            <span class="badge bg-slate-800 text-slate-300 font-mono-num">${esc(s.source_type)}</span>
            <span class="badge ${s.status === "approved" ? "bg-emerald-500/20 text-emerald-300" : s.status === "pending" ? "bg-cyan-500/20 text-cyan-300" : "bg-amber-500/20 text-amber-300"}">${esc(s.status)}</span>
          </div>
        </div>
        <div class="text-[11px] text-cyan-400/90 break-all mt-1 font-mono-num">${esc(s.url)}</div>
        <div class="text-xs text-slate-300 mt-2"><span class="text-slate-400">Why:</span> ${esc(s.reason_for_inclusion)}</div>
        <div class="mt-2.5 flex items-center gap-3 text-[10px] font-mono-num text-slate-400">
          <span>Credibility <strong class="text-white">${s.credibility_score}</strong></span>
          <span>Relevance <strong class="text-cyan-300">${s.relevance_score}</strong></span>
          <span>Items <strong class="text-emerald-300">${s.items_collected}</strong></span>
        </div>
      </div>
    `).join("") || `<div class="text-xs text-slate-500">No sources yet. Click "Discover / Rebuild".</div>`;

  el.innerHTML = `
    <!-- Interactive Signal Radar Hero -->
    <div class="glass rounded-2xl p-6 mb-6 grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
      <div class="text-center">
        ${buildSignalRadarSVG({
          customers: byCat.customers.length,
          competitors: byCat.competitors.length,
          market: byCat.market.length,
          internal: Math.max(1, state.uploads.length),
        })}
        <div class="text-[11px] text-slate-400 mt-1">Click any quadrant blip to jump to its live feed</div>
      </div>

      <div class="lg:col-span-2 grid grid-cols-2 gap-3.5">
        <button onclick="jumpToCategory('customers')" class="glass-hover p-4 rounded-xl bg-indigo-950/35 border border-indigo-500/30 text-left">
          <div class="text-xs font-semibold text-indigo-300">👥 A. Customers</div>
          <div class="text-3xl font-mono-num font-bold text-white mt-1">${byCat.customers.length}</div>
          <div class="text-[11px] text-slate-400 mt-1">Problem spaces, reviews & unmet needs</div>
        </button>
        <button onclick="jumpToCategory('competitors')" class="glass-hover p-4 rounded-xl bg-rose-950/30 border border-rose-500/30 text-left">
          <div class="text-xs font-semibold text-rose-300">⚔️ B. Competitors</div>
          <div class="text-3xl font-mono-num font-bold text-white mt-1">${comps.length} <span class="text-base text-slate-400 font-normal">/ ${byCat.competitors.length} src</span></div>
          <div class="text-[11px] text-slate-400 mt-1">Launches, pricing, funding & positioning</div>
        </button>
        <button onclick="jumpToCategory('market')" class="glass-hover p-4 rounded-xl bg-emerald-950/30 border border-emerald-500/30 text-left">
          <div class="text-xs font-semibold text-emerald-300">🌍 C. Market & Policy</div>
          <div class="text-3xl font-mono-num font-bold text-white mt-1">${byCat.market.length}</div>
          <div class="text-[11px] text-slate-400 mt-1">Regulations, macro & industry shifts</div>
        </button>
        <button onclick="jumpToCategory('internal')" class="glass-hover p-4 rounded-xl bg-amber-950/30 border border-amber-500/30 text-left">
          <div class="text-xs font-semibold text-amber-300">📂 D. Internal Intel</div>
          <div class="text-3xl font-mono-num font-bold text-white mt-1">${state.uploads.length} <span class="text-base text-slate-400 font-normal">files</span></div>
          <div class="text-[11px] text-slate-400 mt-1">CSV, Excel, PDF & transcript uploads</div>
        </button>
      </div>
    </div>

    <!-- Discovered Competitors -->
    <div class="mb-6">
      <h2 class="text-xs font-bold uppercase tracking-widest text-slate-400 mb-3">⚔️ Tracked Competitors & Substitutes (${comps.length})</h2>
      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
        ${comps.map((cp) => `
          <div class="glass glass-hover rounded-2xl p-4">
            <div class="flex items-center justify-between">
              <div class="font-bold text-sm text-white">${esc(cp.name)}</div>
              <span class="badge bg-rose-500/20 text-rose-300 border border-rose-500/30">${esc(cp.category)}</span>
            </div>
            ${cp.website ? `<a href="${esc(cp.website)}" target="_blank" class="text-[11px] text-cyan-400 hover:underline mt-0.5 inline-block">${esc(cp.website)} ↗</a>` : ""}
            <p class="text-xs text-slate-400 mt-2 leading-relaxed">${esc(cp.description)}</p>
            <div class="text-xs text-slate-200 mt-2.5 bg-slate-900/90 border border-slate-800 p-2.5 rounded-lg">
              <span class="text-rose-300 font-semibold">Why it matters:</span> ${esc(cp.why_it_matters)}
            </div>
          </div>
        `).join("") || `<div class="text-xs text-slate-500">No competitors discovered yet.</div>`}
      </div>
    </div>

    <!-- 4 Quadrants -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div class="glass rounded-2xl p-5">
        <h3 class="font-bold text-indigo-300 mb-3.5">👥 A. Customers (${byCat.customers.length})</h3>
        <div class="space-y-2.5">${renderSrcList(byCat.customers)}</div>
      </div>

      <div class="glass rounded-2xl p-5">
        <h3 class="font-bold text-rose-300 mb-3.5">⚔️ B. Competitors (${byCat.competitors.length})</h3>
        <div class="space-y-2.5">${renderSrcList(byCat.competitors)}</div>
      </div>

      <div class="glass rounded-2xl p-5">
        <h3 class="font-bold text-emerald-300 mb-3.5">🌍 C. Market & Regulatory (${byCat.market.length})</h3>
        <div class="space-y-2.5">${renderSrcList(byCat.market)}</div>
      </div>

      <div class="glass rounded-2xl p-5">
        <h3 class="font-bold text-amber-300 mb-1.5">📂 D. Internal Intelligence (CSV / XLSX / PDF / TXT)</h3>
        <p class="text-xs text-slate-400 mb-3.5">Upload CRM logs, sales transcripts, or support tickets to extract objections, lost deals & feature requests.</p>
        <form id="internal-upload-form" class="flex flex-wrap items-center gap-2 mb-4 bg-slate-900/80 p-3 rounded-xl border border-dashed border-amber-500/40">
          <input type="file" id="internal-file" accept=".csv,.xlsx,.pdf,.txt,.md" required class="text-xs text-slate-300 flex-1 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-amber-500/20 file:text-amber-200 file:font-semibold hover:file:bg-amber-500/30 cursor-pointer" />
          <button type="submit" class="px-4 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold transition">Upload & Extract</button>
        </form>
        <div class="space-y-2.5">
          ${state.uploads.map((u) => `
            <div class="bg-slate-900/80 rounded-xl border border-slate-800 p-3.5 text-xs">
              <div class="flex items-center justify-between">
                <span class="font-bold text-white">${esc(u.filename)}</span>
                <span class="badge bg-amber-500/20 text-amber-300 font-mono-num">${esc(u.file_type.toUpperCase())} · ${u.row_or_page_count}</span>
              </div>
              <p class="text-slate-300 mt-1.5">${esc(u.extracted_summary)}</p>
              ${(u.insights?.recurring_objections || []).length ? `<div class="mt-2 text-rose-300"><strong>Objections:</strong> ${esc(u.insights.recurring_objections.join("; "))}</div>` : ""}
              ${(u.insights?.lost_deal_reasons || []).length ? `<div class="mt-1 text-amber-300"><strong>Lost Deals:</strong> ${esc(u.insights.lost_deal_reasons.join("; "))}</div>` : ""}
              ${(u.insights?.product_requests || []).length ? `<div class="mt-1 text-cyan-300"><strong>Product Requests:</strong> ${esc(u.insights.product_requests.join("; "))}</div>` : ""}
            </div>
          `).join("") || `<div class="text-xs text-slate-500">No internal files uploaded yet.</div>`}
        </div>
      </div>
    </div>
  `;

  document.getElementById("internal-upload-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("internal-file");
    if (!fileInput.files.length) return;
    const fd = new FormData();
    fd.append("file", fileInput.files[0]);
    try {
      showBanner(`Parsing & extracting internal intelligence from ${fileInput.files[0].name}...`, "info", true);
      const res = await apiFetch(`/companies/${state.activeCompanyId}/internal-upload`, { method: "POST", body: fd });
      await loadCompanies();
      showBanner(`Extracted ${res.signals_created} internal intelligence signals from ${res.filename}!`, "success");
      renderCurrentView();
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}

window.buildStackNow = async () => {
  try {
    showBanner("Running live competitor & source discovery for Signal Stack...", "info", true);
    const res = await apiFetch(`/companies/${state.activeCompanyId}/signal-stack/build`, { method: "POST" });
    await loadCompanies();
    showBanner(`Signal Stack ready: ${res.total_competitors} competitors and ${res.total_sources} justified sources.`, "success");
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

window.runCrawlNow = async () => {
  try {
    showBanner("Crawling approved sources, deduplicating & running AI analysis...", "info", true);
    const res = await apiFetch(`/companies/${state.activeCompanyId}/crawl?analyze=true`, { method: "POST" });
    await loadCompanies();
    showBanner(`Crawl complete: checked ${res.crawl.sources_checked} sources, +${res.crawl.signals_created} new signals (${res.crawl.duplicates_skipped} dupes skipped), analyzed ${res.analysis.analyzed}.`, "success");
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

// ==================== 5. SOURCE MANAGER ====================
async function renderSourcesView(el, topActions) {
  [state.sources, state.crawlRuns, state.audits] = await Promise.all([
    apiFetch(`/companies/${state.activeCompanyId}/sources`),
    apiFetch(`/companies/${state.activeCompanyId}/crawl-runs`),
    apiFetch(`/companies/${state.activeCompanyId}/audits`),
  ]);

  topActions.innerHTML = `
    <button onclick="runMonthlyAuditNow()" class="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold border border-slate-700">🩺 Monthly Health Audit</button>
    <button onclick="runCrawlNow()" class="btn-glow px-4 py-2 rounded-xl text-xs">⚡ Crawl Approved</button>
  `;

  el.innerHTML = `
    <div class="glass rounded-2xl p-5 mb-6">
      <h2 class="font-bold text-sm text-white mb-3">➕ Add Custom Intelligence Source</h2>
      <form id="add-source-form" class="grid grid-cols-1 md:grid-cols-6 gap-2.5 text-xs">
        <select id="as-cat" class="input-dark px-2.5 py-2">
          <option value="customers">Customers</option>
          <option value="competitors">Competitors</option>
          <option value="market">Market</option>
        </select>
        <select id="as-type" class="input-dark px-2.5 py-2">
          <option value="webpage">Webpage</option>
          <option value="rss">RSS Feed</option>
          <option value="google_news_rss">Google News RSS</option>
          <option value="web_search">Web Search Query</option>
          <option value="hn_api">HN Algolia API</option>
        </select>
        <input id="as-name" required placeholder="Source Name" class="input-dark px-3 py-2" />
        <input id="as-url" required placeholder="URL or search://web?q=..." class="input-dark px-3 py-2 md:col-span-2" />
        <button type="submit" class="btn-glow rounded-xl px-3 py-2">Add Source</button>
        <input id="as-reason" required placeholder="Reason for inclusion (required)" class="input-dark px-3 py-2 md:col-span-6" />
      </form>
    </div>

    <div class="glass rounded-2xl overflow-hidden mb-6">
      <div class="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
        <h2 class="font-bold text-sm text-white">All Monitored Sources (${state.sources.length})</h2>
        <span class="text-xs text-slate-400">Approve discoveries, archive declining feeds, or verify HTTP/robots health.</span>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-left text-xs">
          <thead class="bg-slate-900/90 text-slate-400 border-b border-slate-800 uppercase text-[10px] tracking-wider">
            <tr>
              <th class="px-4 py-3">Source & Rationale</th>
              <th class="px-3 py-3">Category</th>
              <th class="px-3 py-3">Status</th>
              <th class="px-3 py-3">Health</th>
              <th class="px-3 py-3">Score / Yield</th>
              <th class="px-4 py-3 text-right">Controls</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-800/70">
            ${state.sources.map((s) => `
              <tr class="hover:bg-slate-800/35 transition">
                <td class="px-4 py-3 max-w-md">
                  <div class="font-semibold text-white">${esc(s.name)} <span class="text-slate-500 font-mono-num text-[10px]">(${esc(s.source_type)})</span></div>
                  <div class="text-[11px] text-cyan-400/90 truncate font-mono-num">${esc(s.url)}</div>
                  <div class="text-[11px] text-slate-400 mt-0.5">${esc(s.reason_for_inclusion)}</div>
                </td>
                <td class="px-3 py-3"><span class="badge bg-slate-800 text-slate-200">${esc(s.category)}</span></td>
                <td class="px-3 py-3"><span class="badge ${s.status === "approved" ? "bg-emerald-500/20 text-emerald-300" : s.status === "pending" ? "bg-cyan-500/20 text-cyan-300" : s.status === "flagged" ? "bg-amber-500/20 text-amber-300" : "bg-slate-700 text-slate-400"}">${esc(s.status)}</span></td>
                <td class="px-3 py-3">
                  <span class="badge ${s.health_status === "healthy" ? "bg-emerald-500/15 text-emerald-300" : s.health_status === "dead" || s.health_status === "blocked_robots" ? "bg-rose-500/20 text-rose-300" : "bg-slate-800 text-slate-400"}">${esc(s.health_status)}</span>
                  ${s.last_http_status ? `<div class="text-[10px] font-mono-num text-slate-500 mt-0.5">HTTP ${s.last_http_status}</div>` : ""}
                </td>
                <td class="px-3 py-3 font-mono-num">
                  <div>Rel <strong class="text-white">${s.relevance_score}</strong> · Cred ${s.credibility_score}</div>
                  <div class="text-cyan-400">${s.items_collected} items</div>
                </td>
                <td class="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                  ${s.status !== "approved" ? `<button onclick="setSourceStatus(${s.id}, 'approved')" class="px-2.5 py-1 rounded-lg bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/35 font-semibold">Approve</button>` : ""}
                  ${s.status !== "archived" ? `<button onclick="setSourceStatus(${s.id}, 'archived')" class="px-2.5 py-1 rounded-lg bg-slate-800 text-slate-300 hover:bg-slate-700">Archive</button>` : ""}
                  <button onclick="deleteSource(${s.id})" class="px-2.5 py-1 rounded-lg bg-rose-500/15 text-rose-300 hover:bg-rose-500/30">Delete</button>
                </td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div class="glass rounded-2xl p-5">
        <h3 class="font-bold text-sm text-white mb-3">📜 Historical Crawl Runs (${state.crawlRuns.length})</h3>
        <div class="space-y-2.5 text-xs">
          ${state.crawlRuns.map((r) => `
            <div class="bg-slate-900/75 border border-slate-800 rounded-xl p-3.5 flex items-center justify-between">
              <div>
                <div class="font-semibold text-white font-mono-num">#${r.id} · ${esc(r.run_type)} <span class="badge ${r.status === "completed" ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"}">${esc(r.status)}</span></div>
                <div class="text-slate-500 mt-0.5 font-mono-num text-[10px]">${esc(r.started_at.slice(0, 19).replace("T", " "))} UTC</div>
              </div>
              <div class="text-right font-mono-num text-slate-300">
                <div>Checked ${r.sources_checked} · Failed ${r.sources_failed}</div>
                <div class="text-cyan-300">+${r.signals_created} new · ${r.duplicates_skipped} dupes</div>
              </div>
            </div>
          `).join("") || `<div class="text-slate-500">No crawl runs yet.</div>`}
        </div>
      </div>

      <div class="glass rounded-2xl p-5">
        <h3 class="font-bold text-sm text-white mb-3">🩺 Audits & Reassessments (${state.audits.length})</h3>
        <div class="space-y-2.5 text-xs">
          ${state.audits.map((a) => `
            <div class="bg-slate-900/75 border border-slate-800 rounded-xl p-3.5">
              <div class="flex items-center justify-between">
                <span class="badge bg-indigo-500/20 text-indigo-300">${esc(a.audit_type)}</span>
                <span class="text-slate-500 font-mono-num text-[10px]">${esc(a.created_at.slice(0, 16).replace("T", " "))} UTC</span>
              </div>
              <p class="mt-2 text-slate-200 leading-relaxed">${esc(a.summary)}</p>
            </div>
          `).join("") || `<div class="text-slate-500">No audits run yet.</div>`}
        </div>
      </div>
    </div>
  `;

  document.getElementById("add-source-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch(`/companies/${state.activeCompanyId}/sources`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category: document.getElementById("as-cat").value,
          source_type: document.getElementById("as-type").value,
          name: document.getElementById("as-name").value.trim(),
          url: document.getElementById("as-url").value.trim(),
          reason_for_inclusion: document.getElementById("as-reason").value.trim(),
        }),
      });
      showBanner("Source added to Signal Stack.", "success");
      renderCurrentView();
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}

window.setSourceStatus = async (sid, status) => {
  await apiFetch(`/companies/${state.activeCompanyId}/sources/${sid}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  renderCurrentView();
};

window.deleteSource = async (sid) => {
  await apiFetch(`/companies/${state.activeCompanyId}/sources/${sid}`, { method: "DELETE" });
  renderCurrentView();
};

window.runMonthlyAuditNow = async () => {
  try {
    showBanner("Running Monthly Source-Health Audit (dead URLs, duplicates, inactive & fresh discoveries)...", "info", true);
    await apiFetch(`/companies/${state.activeCompanyId}/audits/monthly`, { method: "POST" });
    showBanner("Monthly Source-Health Audit completed!", "success");
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

// ==================== 6. INTELLIGENCE FEED ====================
async function renderFeedView(el, topActions) {
  const f = state.feedFilters;
  const qs = new URLSearchParams();
  if (f.category) qs.set("category", f.category);
  if (f.competitor_id) qs.set("competitor_id", f.competitor_id);
  if (f.sentiment) qs.set("sentiment", f.sentiment);
  if (f.urgency) qs.set("urgency", f.urgency);
  if (f.verification_status) qs.set("verification_status", f.verification_status);
  if (f.min_relevance) qs.set("min_relevance", f.min_relevance);
  qs.set("sort_by", f.sort_by);

  const allSignals = await apiFetch(`/companies/${state.activeCompanyId}/intelligence?${qs.toString()}`);
  const q = (f.search || "").toLowerCase().trim();
  state.signals = q
    ? allSignals.filter((s) =>
        (s.title + " " + s.verified_facts + " " + s.strategic_interpretation + " " + (s.source_name || "")).toLowerCase().includes(q)
      )
    : allSignals;

  const comps = state.company.competitors || [];
  topActions.innerHTML = `<button onclick="runCrawlNow()" class="btn-glow px-4 py-2 rounded-xl text-xs">⚡ Crawl & Analyze</button>`;

  const catTabs = [
    ["", "All"],
    ["customers", "👥 Customers"],
    ["competitors", "⚔️ Competitors"],
    ["market", "🌍 Market"],
    ["internal", "📂 Internal"],
  ];

  el.innerHTML = `
    <!-- Interactive Filter Bar -->
    <div class="glass rounded-2xl p-4 mb-5 space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap gap-1.5">
          ${catTabs.map(([val, label]) => `
            <button onclick="updateFeedFilter('category', '${val}')" class="px-3 py-1.5 rounded-xl text-xs font-semibold transition ${f.category === val ? "bg-indigo-500 text-white shadow-md shadow-indigo-500/30" : "bg-slate-900/80 text-slate-400 hover:text-white border border-slate-800"}">
              ${label}
            </button>
          `).join("")}
        </div>
        <div class="flex items-center gap-2">
          <input id="feed-search" value="${esc(f.search || "")}" placeholder="Filter signals by keyword..." class="input-dark px-3 py-1.5 text-xs w-52" />
          <span class="badge bg-cyan-500/20 text-cyan-300 font-mono-num">${state.signals.length} signals</span>
        </div>
      </div>

      <div class="flex flex-wrap gap-2 text-xs pt-1 border-t border-slate-800/80">
        <select onchange="updateFeedFilter('competitor_id', this.value)" class="input-dark px-2.5 py-1.5 text-xs">
          <option value="">All Competitors</option>
          ${comps.map((cp) => `<option value="${cp.id}" ${String(f.competitor_id) === String(cp.id) ? "selected" : ""}>${esc(cp.name)}</option>`).join("")}
        </select>
        <select onchange="updateFeedFilter('sentiment', this.value)" class="input-dark px-2.5 py-1.5 text-xs">
          <option value="">Impact: All</option>
          ${["opportunity", "threat", "neutral"].map((v) => `<option value="${v}" ${f.sentiment === v ? "selected" : ""}>${v}</option>`).join("")}
        </select>
        <select onchange="updateFeedFilter('urgency', this.value)" class="input-dark px-2.5 py-1.5 text-xs">
          <option value="">Urgency: All</option>
          ${["critical", "high", "medium", "low"].map((v) => `<option value="${v}" ${f.urgency === v ? "selected" : ""}>${v}</option>`).join("")}
        </select>
        <select onchange="updateFeedFilter('verification_status', this.value)" class="input-dark px-2.5 py-1.5 text-xs">
          <option value="">Verification: All</option>
          ${["verified_primary", "corroborated", "single_source", "internal_record", "unverified"].map((v) => `<option value="${v}" ${f.verification_status === v ? "selected" : ""}>${v}</option>`).join("")}
        </select>
        <select onchange="updateFeedFilter('sort_by', this.value)" class="input-dark px-2.5 py-1.5 text-xs ml-auto">
          <option value="rank" ${f.sort_by === "rank" ? "selected" : ""}>Sort: Importance Rank</option>
          <option value="date" ${f.sort_by === "date" ? "selected" : ""}>Sort: Newest First</option>
        </select>
      </div>
    </div>

    <div class="space-y-4">
      ${state.signals.map((s) => `
        <article class="glass glass-hover rounded-2xl p-5">
          <div class="flex items-start gap-4">
            ${scoreRingSVG(s.composite_rank_score)}
            <div class="flex-1 min-w-0">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="badge bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">${esc(s.category)}</span>
                  ${s.competitor_name ? `<span class="badge bg-rose-500/20 text-rose-300">${esc(s.competitor_name)}</span>` : ""}
                  <span class="badge ${s.sentiment_or_type === "opportunity" ? "bg-emerald-500/20 text-emerald-300" : s.sentiment_or_type === "threat" ? "bg-rose-500/20 text-rose-300" : "bg-slate-800 text-slate-300"}">${esc(s.sentiment_or_type)}</span>
                  <span class="badge bg-amber-500/20 text-amber-300">${esc(s.urgency)}</span>
                  <span class="badge bg-cyan-500/15 text-cyan-300">${esc(s.verification_status)}</span>
                </div>
                <div class="text-[11px] text-slate-400 font-mono-num">
                  ${esc(s.source_name || "Direct")} · ${esc((s.published_at || "N/A").slice(0, 10))}
                </div>
              </div>

              <h3 class="text-base font-bold text-white mt-2">
                ${s.url.startsWith("http") ? `<a href="${esc(s.url)}" target="_blank" class="hover:text-cyan-300 transition">${esc(s.title)} ↗</a>` : esc(s.title)}
              </h3>

              <div class="grid grid-cols-1 md:grid-cols-2 gap-3 mt-3 text-xs">
                <div class="rounded-xl p-3.5 bg-emerald-950/35 border border-emerald-500/25">
                  <div class="font-bold text-emerald-300 uppercase text-[10px] tracking-wider mb-1">✅ Verified Facts (Evidence)</div>
                  <p class="text-slate-200 leading-relaxed">${esc(s.verified_facts || s.raw_snippet)}</p>
                </div>
                <div class="rounded-xl p-3.5 bg-indigo-950/40 border border-indigo-500/30">
                  <div class="font-bold text-cyan-300 uppercase text-[10px] tracking-wider mb-1">🧠 Strategic Interpretation</div>
                  <p class="text-slate-200 leading-relaxed">${esc(s.strategic_interpretation || s.why_it_matters)}</p>
                  ${s.recommended_action ? `<div class="mt-2 pt-2 border-t border-indigo-500/20 text-indigo-200 font-medium">→ Consider: ${esc(s.recommended_action)}</div>` : ""}
                </div>
              </div>

              <!-- Separate Multi-Dimensional Score Bars -->
              <div class="mt-4 pt-3 border-t border-slate-800/80 flex flex-wrap items-center gap-4">
                ${miniBar("Source Reliability", s.source_reliability, "bg-emerald-400")}
                ${miniBar("Evidence Strength", s.evidence_strength, "bg-cyan-400")}
                ${miniBar("Strategic Relevance", s.strategic_relevance, "bg-indigo-400")}
                ${miniBar("Business Impact", s.business_impact, "bg-rose-400")}
              </div>
              ${s.ranking_explanation ? `<div class="mt-2 text-[11px] text-slate-400 italic">Rank rationale: ${esc(s.ranking_explanation)}</div>` : ""}
            </div>
          </div>
        </article>
      `).join("") || `<div class="glass rounded-2xl p-10 text-center text-slate-400">No signals match your current filters.</div>`}
    </div>
  `;

  const searchEl = document.getElementById("feed-search");
  if (searchEl) {
    searchEl.addEventListener("input", (e) => {
      state.feedFilters.search = e.target.value;
      clearTimeout(window._searchDeb);
      window._searchDeb = setTimeout(() => renderCurrentView(), 220);
    });
  }
}

window.updateFeedFilter = (key, val) => {
  state.feedFilters[key] = val;
  renderCurrentView();
};

// ==================== 7. MONDAY BRIEF ====================
async function renderBriefView(el, topActions) {
  state.briefs = await apiFetch(`/companies/${state.activeCompanyId}/briefs`);
  if (!state.selectedBriefId && state.briefs.length) state.selectedBriefId = state.briefs[0].id;
  const active = state.briefs.find((b) => b.id === state.selectedBriefId) || state.briefs[0];

  topActions.innerHTML = `
    <button onclick="generateBriefNow(false)" class="btn-glow px-4 py-2 rounded-xl text-xs">📰 Generate Brief</button>
    <button onclick="generateBriefNow(true)" class="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold border border-slate-700">⚡ Crawl + Generate</button>
  `;

  if (!active) {
    el.innerHTML = `<div class="glass rounded-2xl p-12 text-center text-slate-400">No Monday Morning Brief generated yet for <strong class="text-white">${esc(state.company.name)}</strong>. Click <strong>Generate Brief</strong> above.</div>`;
    return;
  }

  const b = active.brief || {};
  const doneActions = (active.actions || []).filter((a) => a.status === "done").length;
  const totalActions = (active.actions || []).length;

  const renderCatSection = (num, icon, title, sec) => {
    if (!sec || sec.no_meaningful_developments) {
      return `<h2><span>${icon}</span> ${num}. ${title}</h2><p class="text-sm italic text-slate-500">${esc(sec?.status_note || "No meaningful verified developments occurred in this category during this period.")}</p>`;
    }
    return `
      <h2><span>${icon}</span> ${num}. ${title}</h2>
      ${sec.overview ? `<p class="text-sm text-slate-700 mb-3 leading-relaxed">${esc(sec.overview)}</p>` : ""}
      <div class="space-y-3">
        ${(sec.developments || []).map((d) => `
          <div class="border border-slate-200 rounded-xl p-4 bg-white shadow-sm text-sm">
            <div class="font-bold text-slate-900">${esc(d.title)} ${d.source_url && d.source_url.startsWith("http") ? `<a href="${esc(d.source_url)}" target="_blank" class="text-xs font-semibold text-indigo-600 hover:underline ml-1">[Source ↗]</a>` : ""}</div>
            <div class="text-xs text-emerald-900 bg-emerald-50 rounded-lg px-3 py-2 mt-2"><strong>Verified Evidence:</strong> ${esc(d.verified_evidence)}</div>
            <div class="text-xs text-indigo-950 bg-indigo-50 rounded-lg px-3 py-2 mt-1.5"><strong>Strategic Interpretation:</strong> ${esc(d.strategic_implication)}</div>
            ${d.why_it_matters ? `<div class="text-xs text-slate-600 mt-1.5"><strong>Why It Matters:</strong> ${esc(d.why_it_matters)}</div>` : ""}
          </div>
        `).join("")}
      </div>
    `;
  };

  el.innerHTML = `
    <div class="grid grid-cols-1 lg:grid-cols-4 gap-6">
      <!-- Left Rail: History, Exports, Interactive Action Tracker -->
      <div class="space-y-4 no-print">
        <div class="glass rounded-2xl p-4">
          <h3 class="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-2.5">Brief Archive (${state.briefs.length})</h3>
          <div class="space-y-2">
            ${state.briefs.map((br) => `
              <button onclick="selectBrief(${br.id})" class="w-full text-left p-3 rounded-xl border text-xs transition ${br.id === active.id ? "border-indigo-500/70 bg-indigo-500/20 text-white" : "border-slate-800 bg-slate-900/60 text-slate-300 hover:border-slate-600"}">
                <div class="font-bold font-mono-num">${esc(br.period_end)}</div>
                <div class="text-[11px] text-slate-400 mt-0.5">${br.signals_included} signals · ${esc(br.generation_trigger)}</div>
              </button>
            `).join("")}
          </div>
        </div>

        <div class="glass rounded-2xl p-4">
          <h3 class="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-2.5">Export & Share</h3>
          <div class="flex flex-col gap-2 text-xs">
            <a href="${API}/companies/${state.activeCompanyId}/briefs/${active.id}/export?fmt=markdown" target="_blank" class="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-center font-semibold transition">⬇️ Markdown (.md)</a>
            <a href="${API}/companies/${state.activeCompanyId}/briefs/${active.id}/export?fmt=html" target="_blank" class="px-3 py-2 rounded-xl bg-indigo-500/20 hover:bg-indigo-500/35 text-indigo-200 border border-indigo-500/30 text-center font-semibold transition">📧 Email-Ready HTML</a>
            <button onclick="window.print()" class="btn-glow px-3 py-2 rounded-xl font-semibold">🖨️ Print / Save PDF</button>
          </div>
        </div>

        <div class="glass rounded-2xl p-4">
          <div class="flex items-center justify-between mb-2">
            <h3 class="text-[10px] font-bold uppercase tracking-widest text-slate-400">Weekly Action Tracker</h3>
            <span class="font-mono-num text-[11px] text-emerald-400 font-bold">${doneActions}/${totalActions}</span>
          </div>
          <div class="h-1.5 rounded-full bg-slate-800 overflow-hidden mb-3">
            <div class="h-full bg-emerald-400 transition-all" style="width:${totalActions ? Math.round((doneActions / totalActions) * 100) : 0}%"></div>
          </div>
          <div class="space-y-2 text-xs">
            ${(active.actions || []).map((a) => `
              <div class="bg-slate-900/80 border border-slate-800 rounded-xl p-2.5">
                <div class="flex items-center justify-between mb-1">
                  <span class="badge bg-indigo-500/25 text-indigo-300 font-mono-num">${esc(a.priority)}</span>
                  <select onchange="updateAction(${a.id}, this.value)" class="input-dark text-[10px] px-1.5 py-0.5">
                    ${["open", "in_progress", "done", "dismissed"].map((st) => `<option value="${st}" ${a.status === st ? "selected" : ""}>${st}</option>`).join("")}
                  </select>
                </div>
                <div class="font-medium ${a.status === "done" ? "line-through text-slate-500" : "text-slate-200"}">${esc(a.action_text)}</div>
                <div class="text-[10px] text-cyan-400/90 mt-1">Owner: ${esc(a.suggested_owner)}</div>
              </div>
            `).join("")}
          </div>
        </div>
      </div>

      <!-- Editorial Paper Brief -->
      <div class="lg:col-span-3 brief-paper p-8">
        <div class="border-b-2 border-slate-200 pb-5 mb-5 flex flex-wrap items-start justify-between gap-4">
          <div>
            <div class="text-[11px] uppercase tracking-widest text-indigo-600 font-bold">Signal Stack Executive Dispatch</div>
            <h1 class="text-2xl font-bold text-slate-900 mt-1">${esc(active.title)}</h1>
            <div class="text-xs text-slate-500 mt-1 font-mono-num">Window: ${esc(active.period_start)} → ${esc(active.period_end)} · Grounded in ${active.signals_included} verified signals</div>
          </div>
          <span class="badge bg-indigo-100 text-indigo-800 px-3 py-1">10-Section CEO Brief</span>
        </div>

        <h2><span>📌</span> 1. Executive Summary</h2>
        <ol class="list-decimal pl-5 space-y-2.5 text-sm text-slate-800">
          ${(b.executive_summary || []).map((e) => `
            <li>
              <strong>${esc(e.headline)}</strong>
              <span class="badge bg-slate-200 text-slate-700">${esc(e.category)}</span>
              <span class="badge bg-amber-100 text-amber-800">${esc(e.urgency)}</span>
              — ${esc(e.summary)} <span class="text-indigo-700"><em>(Implication: ${esc(e.implication)})</em></span>
            </li>
          `).join("") || `<li class="text-slate-400">No executive developments.</li>`}
        </ol>

        ${renderCatSection(2, "👥", "Customer Signals", b.customer_signals)}
        ${renderCatSection(3, "⚔️", "Competitor Intelligence", b.competitor_intelligence)}
        ${renderCatSection(4, "🌍", "Market Intelligence", b.market_intelligence)}
        ${renderCatSection(5, "📂", "Internal Business Intelligence", b.internal_intelligence)}

        <h2><span>💎</span> 6. Opportunities Identified</h2>
        <div class="space-y-3">
          ${(b.opportunities || []).map((op, i) => `
            <div class="border border-emerald-200 bg-emerald-50/70 rounded-xl p-4 text-xs">
              <div class="font-bold text-sm text-emerald-950">${i + 1}. ${esc(op.title)} <span class="badge bg-emerald-200 text-emerald-900">${esc(op.priority)}</span></div>
              <div class="mt-1.5"><strong>Evidence:</strong> ${esc(op.evidence)}</div>
              <div class="mt-1"><strong>Impact:</strong> ${esc(op.impact)}</div>
              <div class="mt-1 text-emerald-900"><strong>Next Step:</strong> ${esc(op.next_step)}</div>
            </div>
          `).join("") || `<p class="text-sm italic text-slate-500">No verified opportunities identified.</p>`}
        </div>

        <h2><span>🚨</span> 7. Risks & Threats</h2>
        <div class="space-y-2.5">
          ${(b.risks_and_threats || []).map((rk) => `
            <div class="border border-rose-200 bg-rose-50/70 rounded-xl p-4 text-xs">
              <div class="font-bold text-sm text-rose-950">${esc(rk.title)} <span class="badge bg-rose-200 text-rose-900">Urgency: ${esc(rk.urgency)}</span></div>
              <div class="mt-1">${esc(rk.description)}</div>
              <div class="mt-1"><strong>Impact:</strong> ${esc(rk.impact)} · <strong>Evidence:</strong> ${esc(rk.evidence)}</div>
            </div>
          `).join("") || `<p class="text-sm italic text-slate-500">No material risks identified.</p>`}
        </div>

        <h2><span>🎯</span> 8. Recommended Actions for This Week</h2>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse border border-slate-200 mt-2 rounded-lg overflow-hidden">
            <thead class="bg-slate-200/70"><tr><th class="border border-slate-200 p-2.5 text-left">Priority</th><th class="border border-slate-200 p-2.5 text-left">Action</th><th class="border border-slate-200 p-2.5 text-left">Reason</th><th class="border border-slate-200 p-2.5 text-left">Owner</th></tr></thead>
            <tbody>
              ${(b.recommended_actions || []).map((a) => `
                <tr class="bg-white">
                  <td class="border border-slate-200 p-2.5 font-bold font-mono-num">${esc(a.priority)}</td>
                  <td class="border border-slate-200 p-2.5 font-semibold">${esc(a.action)}</td>
                  <td class="border border-slate-200 p-2.5 text-slate-600">${esc(a.reason)}</td>
                  <td class="border border-slate-200 p-2.5 font-medium">${esc(a.suggested_owner)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>

        <h2><span>🔭</span> 9. What We Should Watch</h2>
        <ul class="list-disc pl-5 space-y-2 text-sm text-slate-800">
          ${(b.what_to_watch || []).map((w) => `<li><strong>${esc(w.topic)}:</strong> ${esc(w.why_watch)} <em class="text-slate-500">(Trigger: ${esc(w.trigger)})</em></li>`).join("")}
        </ul>

        <h2><span>🔗</span> 10. Source Appendix (Deterministic Traceability)</h2>
        <div class="overflow-x-auto">
          <table class="w-full text-[11px] border-collapse border border-slate-200 mt-2">
            <thead class="bg-slate-200/70">
              <tr><th class="border border-slate-200 p-2">#</th><th class="border border-slate-200 p-2">Source & Evidence Snippet</th><th class="border border-slate-200 p-2">Category</th><th class="border border-slate-200 p-2">Dates</th><th class="border border-slate-200 p-2">Verification & Scores</th></tr>
            </thead>
            <tbody>
              ${(b.source_appendix || []).map((s, idx) => `
                <tr class="bg-white">
                  <td class="border border-slate-200 p-2 font-mono-num">${idx + 1}</td>
                  <td class="border border-slate-200 p-2">
                    <div class="font-semibold">${esc(s.source_name)} — ${s.url.startsWith("http") ? `<a href="${esc(s.url)}" target="_blank" class="text-indigo-600 underline">Direct Link ↗</a>` : esc(s.url)}</div>
                    <div class="text-slate-500 mt-0.5">${esc(s.evidence_snippet)}</div>
                  </td>
                  <td class="border border-slate-200 p-2">${esc(s.category)}</td>
                  <td class="border border-slate-200 p-2 whitespace-nowrap font-mono-num">Pub: ${esc((s.published_at || "N/A").slice(0, 10))}<br/>Disc: ${esc((s.discovered_at || "").slice(0, 10))}</td>
                  <td class="border border-slate-200 p-2 whitespace-nowrap font-mono-num">${esc(s.verification_status)}<br/>Rel:${s.source_reliability} · Ev:${s.evidence_strength} · Strat:${s.strategic_relevance}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

window.selectBrief = (id) => {
  state.selectedBriefId = id;
  renderCurrentView();
};

window.generateBriefNow = async (crawlFirst) => {
  try {
    showBanner(crawlFirst ? "Running full weekly pipeline (crawl → analyze → Monday Brief)..." : "Synthesizing executive Monday Morning Brief...", "info", true);
    await apiFetch(`/companies/${state.activeCompanyId}/briefs/generate?crawl_first=${crawlFirst}`, { method: "POST" });
    state.selectedBriefId = null;
    await loadCompanies();
    showBanner("Monday Morning Brief ready!", "success");
    renderCurrentView();
  } catch (err) {
    showBanner(err.message, "error");
  }
};

window.updateAction = async (aid, status) => {
  await apiFetch(`/actions/${aid}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  showBanner(`Action marked "${status}".`, "success");
  renderCurrentView();
};

// ==================== 8. SETTINGS & AUTOMATION ====================
async function renderSettingsView(el) {
  [state.jobLogs, state.health] = await Promise.all([
    apiFetch(`/companies/${state.activeCompanyId}/job-logs`),
    apiFetch("/health"),
  ]);
  const s = state.company.settings || {};

  el.innerHTML = `
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div class="glass rounded-2xl p-6">
        <h2 class="font-bold text-white mb-4">⏰ Briefing & Audit Schedule</h2>
        <form id="settings-form" class="space-y-4 text-sm">
          <div class="grid grid-cols-3 gap-3">
            <div>
              <label class="text-[11px] font-semibold text-slate-400">Briefing Day</label>
              <select id="st-day" class="mt-1 w-full input-dark px-2.5 py-2 text-xs">
                ${["mon", "tue", "wed", "thu", "fri", "sat", "sun"].map((d) => `<option value="${d}" ${s.briefing_day === d ? "selected" : ""}>${d.toUpperCase()}</option>`).join("")}
              </select>
            </div>
            <div>
              <label class="text-[11px] font-semibold text-slate-400">Briefing Time</label>
              <input id="st-time" type="time" value="${esc(s.briefing_time || "07:00")}" class="mt-1 w-full input-dark px-2.5 py-2 text-xs" />
            </div>
            <div>
              <label class="text-[11px] font-semibold text-slate-400">Timezone</label>
              <input id="st-tz" value="${esc(s.timezone || "UTC")}" class="mt-1 w-full input-dark px-2.5 py-2 text-xs" />
            </div>
          </div>

          <div class="grid grid-cols-3 gap-3">
            <div>
              <label class="text-[11px] font-semibold text-slate-400">Monitoring Freq</label>
              <select id="st-mon" class="mt-1 w-full input-dark px-2.5 py-2 text-xs">
                ${["hourly", "daily", "weekly"].map((v) => `<option value="${v}" ${s.monitoring_frequency === v ? "selected" : ""}>${v}</option>`).join("")}
              </select>
            </div>
            <div>
              <label class="text-[11px] font-semibold text-slate-400">Source Refresh</label>
              <select id="st-ref" class="mt-1 w-full input-dark px-2.5 py-2 text-xs">
                ${["daily", "weekly", "monthly"].map((v) => `<option value="${v}" ${s.source_refresh_frequency === v ? "selected" : ""}>${v}</option>`).join("")}
              </select>
            </div>
            <div>
              <label class="text-[11px] font-semibold text-slate-400">Monthly Audit Day</label>
              <input id="st-mday" type="number" min="1" max="28" value="${s.monthly_audit_day || 1}" class="mt-1 w-full input-dark px-2.5 py-2 text-xs" />
            </div>
          </div>

          <div class="flex flex-wrap gap-5 pt-1 text-xs text-slate-300">
            <label class="flex items-center gap-2 cursor-pointer"><input type="checkbox" id="st-wen" class="accent-indigo-500" ${s.weekly_job_enabled !== 0 ? "checked" : ""} /> Weekly Brief Enabled</label>
            <label class="flex items-center gap-2 cursor-pointer"><input type="checkbox" id="st-men" class="accent-cyan-500" ${s.monthly_audit_enabled !== 0 ? "checked" : ""} /> Monthly Audit Enabled</label>
          </div>

          <button type="submit" class="btn-glow px-5 py-2 rounded-xl text-xs">Save Schedule Settings</button>
        </form>

        <hr class="my-5 border-slate-800" />
        <h3 class="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3">Manual Pipeline Triggers</h3>
        <div class="flex flex-wrap gap-2.5">
          <button onclick="generateBriefNow(true)" class="px-4 py-2 rounded-xl bg-indigo-500/20 hover:bg-indigo-500/35 text-indigo-200 border border-indigo-500/40 text-xs font-semibold transition">⚡ Trigger Weekly Brief Pipeline</button>
          <button onclick="runMonthlyAuditNow()" class="px-4 py-2 rounded-xl bg-amber-500/20 hover:bg-amber-500/35 text-amber-200 border border-amber-500/40 text-xs font-semibold transition">🩺 Trigger Monthly Audit</button>
        </div>
      </div>

      <div class="space-y-6">
        <div class="glass rounded-2xl p-5">
          <h3 class="font-bold text-sm text-white mb-3">🟢 Active APScheduler Jobs</h3>
          <div class="space-y-2 text-xs">
            ${(state.health?.scheduled_jobs || []).map((j) => `
              <div class="p-3 rounded-xl bg-slate-900/80 border border-slate-800 flex justify-between items-center">
                <div><strong class="text-white font-mono-num">${esc(j.id)}</strong><div class="text-slate-400 text-[11px]">${esc(j.trigger)}</div></div>
                <div class="text-right text-cyan-400 font-mono-num text-[11px]">Next: ${esc((j.next_run_time || "N/A").slice(0, 19).replace("T", " "))}</div>
              </div>
            `).join("") || `<div class="text-slate-500">No active jobs.</div>`}
          </div>
        </div>

        <div class="glass rounded-2xl p-5">
          <h3 class="font-bold text-sm text-white mb-3">📋 Job Execution & Failure Logs</h3>
          <div class="space-y-2 text-xs max-h-80 overflow-y-auto">
            ${state.jobLogs.map((l) => `
              <div class="p-3 rounded-xl border ${l.status === "failed" ? "border-rose-500/50 bg-rose-950/40" : "border-slate-800 bg-slate-900/75"}">
                <div class="flex items-center justify-between">
                  <span class="font-bold text-white font-mono-num">${esc(l.job_name)}</span>
                  <span class="badge ${l.status === "success" ? "bg-emerald-500/20 text-emerald-300" : l.status === "failed" ? "bg-rose-500/30 text-rose-200" : "bg-cyan-500/20 text-cyan-300"}">${esc(l.status)}</span>
                </div>
                <div class="text-slate-300 mt-1">${esc(l.message)}</div>
                <div class="text-[10px] font-mono-num text-slate-500 mt-1">${esc(l.started_at)}</div>
              </div>
            `).join("") || `<div class="text-slate-500">No job executions logged yet.</div>`}
          </div>
        </div>
      </div>
    </div>
  `;

  document.getElementById("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch(`/companies/${state.activeCompanyId}/settings`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          briefing_day: document.getElementById("st-day").value,
          briefing_time: document.getElementById("st-time").value,
          timezone: document.getElementById("st-tz").value.trim(),
          monitoring_frequency: document.getElementById("st-mon").value,
          source_refresh_frequency: document.getElementById("st-ref").value,
          monthly_audit_day: Number(document.getElementById("st-mday").value),
          weekly_job_enabled: document.getElementById("st-wen").checked,
          monthly_audit_enabled: document.getElementById("st-men").checked,
        }),
      });
      await loadActiveCompany();
      showBanner("Schedule settings saved and APScheduler synchronized!", "success");
      renderCurrentView();
    } catch (err) {
      showBanner(err.message, "error");
    }
  });
}

init();
