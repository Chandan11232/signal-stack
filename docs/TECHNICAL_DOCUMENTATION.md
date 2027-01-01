# Signal Stack — Technical Documentation

## 1. System Architecture

Signal Stack is designed as a modular, self-contained intelligence engine built exclusively on free and open-source technologies:

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                    Executive Web Dashboard (SPA)                        │
│  Setup │ Profile │ Interview │ Signal Stack │ Sources │ Feed │ Brief │  │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ REST API (JSON / Multipart / Exports)
┌───────────────────────────────▼─────────────────────────────────────────┐
│                      FastAPI Application Layer                          │
│  ┌──────────────┐ ┌──────────────┐ ┌───────────────┐ ┌───────────────┐  │
│  │ Research &   │ │ Adaptive 10Q │ │ Analysis,     │ │ Monday Brief  │  │
│  │ Stack Engine │ │ Interview    │ │ Ranking &     │ │ Generator     │  │
│  │ (research.py)│ │(interview.py)│ │ Internal Parse│ │ (brief.py)    │  │
│  └──────┬───────┘ └──────┬───────┘ └───────┬───────┘ └───────┬───────┘  │
│         └────────────────┴─────────────────┴─────────────────┘          │
│                                  │                                      │
│  ┌──────────────────────┐  ┌─────▼────────────────┐  ┌───────────────┐  │
│  │ Respectful Crawler   │  │ Free LLM Router      │  │ APScheduler   │  │
│  │ (HTML/RSS/APIs/DDG)  │  │ Gemini 2.5 Flash ->  │  │ Weekly Brief  │  │
│  │ robots.txt + Dedup   │  │ Local Ollama Fallback│  │ Monthly Audit │  │
│  └──────────┬───────────┘  └──────────────────────┘  └───────┬───────┘  │
└─────────────┼────────────────────────────────────────────────┼──────────┘
              └────────────────────┬───────────────────────────┘
                                   ▼
                 SQLite Database (WAL Mode, 12 Tables)
```

### Persistence Layer (`backend/schema.sql`)
SQLite in WAL (Write-Ahead Logging) mode stores 12 relational tables with foreign-key enforcement:
- `companies` (initial verified research JSON, editable structured profile JSON, `context_version`)
- `interview_questions` (ordered Q1–Q10, topic, rationale, follow-up flag, skip flag, editable answers)
- `competitors` (discovered direct/indirect/substitute competitors with URLs and strategic rationale)
- `sources` (4 categories, `source_type`, `reason_for_inclusion`, credibility, approval status, health status, content hash, relevance score)
- `crawl_runs` (historical crawl logs: checked, failed, discovered, duplicates skipped, signals created, errors)
- `intelligence_items` (deduplicated signals with separated `verified_facts` vs `strategic_interpretation` and 7 distinct scoring columns)
- `internal_uploads` (parsed CSV/XLSX/PDF/TXT files and extracted internal business patterns)
- `briefs` & `brief_actions` (versioned Monday Morning Briefs + interactive action tracking)
- `audit_reports` (Monthly Source-Health Audits and Context-Change Reassessment logs)
- `company_settings` & `job_logs` (per-company schedules and visible job success/failure logs)

---

## 2. Dynamic Source Discovery & Adaptive Interview

### Verified Initial Research (`backend/research.py`)
When a user enters any company name and URL, Signal Stack:
1. Fetches the company homepage and up to 3 high-value internal pages (`/about`, `/pricing`, `/products`, `/services`, `/blog`) while checking `robots.txt`.
2. Runs targeted DuckDuckGo web queries (`ddgs`) for company positioning, reviews, and public news.
3. Synthesizes an initial research object that explicitly separates `verified_facts` (each bound to a crawled URL and evidence snippet) from `assumptions` (flagged for verification in the founder interview).

### Adaptive 10-Question Interview (`backend/interview.py`)
Rather than serving a fixed questionnaire, Signal Stack generates one question at a time (`POST /api/companies/{id}/interview/next`). Each prompt receives the company's initial research, current profile, and all previously answered/skipped questions. It covers 10 core strategic dimensions while referencing concrete facts from the company's domain and prior answers. Confidential questions can be skipped (`is_skipped=1`), and any past answer can be edited later, re-synthesizing the structured Company Intelligence Profile.

### Zero-Hardcoding Signal Stack Discovery
After the interview, `discover_and_build_signal_stack()` runs four live web/news discovery queries tailored to the company's industry, sub-industry, geography, and interview context. It identifies 6–8 real competitors/substitutes and 20+ justified sources across Customers, Competitors, Market, and Internal Intelligence—each with an explicit `reason_for_inclusion`, `specificity_note`, and baseline `credibility_score`.

### Context-Change Reassessment
When a founder updates the Company Intelligence Profile with a strategic shift (`PUT /api/companies/{id}/profile` with `reassess_stack=true`), `reassess_signal_stack_on_context_change()` re-scores all active sources against the new priorities, flags or archives declining sources, inserts new recommended sources as `pending` for approval, and records a full explanation in `audit_reports`.

---

## 3. Crawling, Ethics, and Deduplication (`backend/crawler.py`)

Signal Stack supports six public source adapters plus first-party internal uploads:
- `webpage`: Polite HTML fetch using `httpx` + `BeautifulSoup4` with SHA-256 content hashing for page-change detection.
- `rss` & `google_news_rss`: Standard RSS/Atom feeds parsed via `feedparser`.
- `web_search`: Targeted public web/news queries via `ddgs` (`search://web?q=...`, `search://news?q=...`) for customer discussions across forums and review sites without violating direct scraping blocks.
- `hn_api`: Hacker News Algolia public JSON API.
- `stackexchange_api`: StackExchange v2.3 public JSON API.
- `internal_upload`: First-party CSV, Excel (`.xlsx` via `openpyxl`), PDF (`pypdf`), and plain text ingestion.

**Ethical & Reliability Safeguards:**
- **Robots.txt Compliance**: `check_robots_allowed()` fetches and caches `/robots.txt` per origin via `urllib.robotparser.RobotFileParser`. Disallowed URLs are immediately marked `health_status='blocked_robots'` and skipped.
- **Rate Limiting & Concurrency Control**: Enforces a minimum 1.0-second per-host delay and caps concurrent fetches via `asyncio.Semaphore(4)`.
- **No Auth Bypass**: Only public endpoints and user-uploaded internal files are accessed.
- **Deduplication**: Every candidate item is hashed by `SHA-256(normalized_url | normalized_title)` with a `UNIQUE(company_id, content_hash)` database constraint; duplicate hits are counted in `crawl_runs.duplicates_skipped`.

---

## 4. Intelligence Analysis & Multi-Dimensional Ranking (`backend/analysis.py`)

Raw crawled items are analyzed in batches of 6 against the company's full Intelligence Profile.

### Strict Evidence vs. Interpretation Separation
Every analyzed record stores:
- `verified_facts`: Strictly what is directly stated in the crawled snippet/title.
- `strategic_interpretation`: Clearly labeled AI analysis of business implications.
- `why_it_matters`, `business_area`, `sentiment_or_type` (`opportunity | threat | neutral`), `urgency`, `recommended_action`, and `verification_status` (`verified_primary | corroborated | single_source | internal_record | unverified`).

### Transparent Ranking Formula
To avoid conflating AI confidence with truth, Signal Stack maintains **three independent core measures** (0–100 each) alongside impact, urgency, recency, and novelty:
1. **Source Reliability** (`source_reliability`): Baseline credibility of the origin domain/channel.
2. **Evidence Strength** (`evidence_strength`): Primary announcement/internal record vs. secondary report/brief mention.
3. **Strategic Relevance** (`strategic_relevance`): Direct alignment with the company's products, segments, and priorities.

The composite ranking score is computed deterministically:
```text
composite_rank_score =
    0.28 * strategic_relevance
  + 0.24 * business_impact
  + 0.16 * urgency_score
  + 0.14 * source_reliability
  + 0.10 * recency_score          # deterministic decay from published_at
  + 0.08 * novelty_score
```
Each signal also stores a plain-English `ranking_explanation`.

---

## 5. Monday Morning Brief Generation (`backend/brief.py`)

The Brief Engine feeds up to 32 top-ranked analyzed signals into a structured 10-section executive report prompt with explicit anti-hallucination constraints:
- Categories with zero verified signals must set `no_meaningful_developments: true` and state the gap transparently rather than manufacturing news.
- **Deterministic Source Appendix**: Section 10 (Source Appendix) is built programmatically directly from the SQLite `intelligence_items` rows—guaranteeing 100% real URLs, publication dates, discovery dates, evidence snippets, and verification/score tuples.
- Recommended Actions are persisted to `brief_actions` so leadership can track status (`open`, `in_progress`, `done`, `dismissed`) directly in the dashboard.

---

## 6. Automation, Scheduling & Reliability (`backend/scheduler.py`)

APScheduler (`AsyncIOScheduler`) manages two independent recurring jobs per company, synchronized dynamically whenever Settings are updated:
1. **Weekly Intelligence Brief (`weekly_brief_<company_id>`)**: Runs on the configured day/time/timezone (`CronTrigger`). Executes crawl → analysis → brief generation and records full outcome/errors in `job_logs`.
2. **Monthly Signal Stack Audit (`monthly_audit_<company_id>`)**: Runs on the configured day of the month. Probes dead/degraded URLs, flags duplicate and 0-item inactive sources, highlights declining-relevance sources, discovers fresh candidate sources via live web search, saves a Monthly Source-Health Report to `audit_reports`, and logs results in `job_logs`.

### Reliability & Resilience
- **LLM Fallback**: Automatic fallback from Gemini 2.5 Flash free tier to local Ollama (`qwen2.5-coder:14b`) on API errors or rate limits, plus JSON repair & retry logic.
- **Visible Failure Logging**: Every scheduled or manual job writes `running` → `success` / `failed` rows in `job_logs`, surfaced prominently in the Settings dashboard.
- **Partial Crawl Tolerance**: Individual source timeouts or HTTP 404/403 errors update that source's `health_status` and `consecutive_failures` without aborting the rest of the crawl run.
