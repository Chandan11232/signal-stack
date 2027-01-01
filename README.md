# Signal Stack — Company Intelligence & Executive Briefing Engine

**Signal Stack** is an AI-powered company intelligence and executive briefing engine that turns any company into a continuously monitored business. Enter any company name and website, complete an adaptive 10-question founder interview, automatically discover a tailored 4-category **Signal Stack** (Customers, Competitors, Market, Internal), crawl and analyze live public sources with strict evidence traceability, and generate an executive **Monday Morning Intelligence Brief**.

---

## Key Capabilities

1. **Company Setup & Verified Initial Research**: Crawls the company's public website (respecting `robots.txt`) and runs public web discovery to generate a research brief that **strictly separates verified facts (with source URLs & snippets) from assumptions**.
2. **Adaptive 10-Question Founder Interview**: Dynamically generates one company-specific question at a time based on initial research and prior answers—never a static questionnaire. Supports follow-ups, skipping confidential questions, editing past answers, and maintaining a structured **Company Intelligence Profile**.
3. **4-Category Signal Stack (Dynamic Discovery)**:
   - **A. Customers**: Monitors where customers discuss the *problems* the company solves (communities, Q&A, reviews, forums).
   - **B. Competitors**: Dynamically discovers 5–10 real competitors/substitutes (never hard-coded) and monitors their websites, launches, pricing, and news.
   - **C. Market**: Tracks regulatory, policy, economic, and industry developments.
   - **D. Internal Intelligence**: Ingests **CSV, Excel (`.xlsx`), PDF, and plain text** uploads (CRM exports, sales call transcripts, support tickets) to extract recurring objections, lost-deal reasons, product requests, and risks.
4. **Respectful Monitoring & Deduplication**: Checks `robots.txt`, enforces per-domain rate limits, uses SHA-256 content hashing for change detection and deduplication, and tracks source health (`healthy`, `degraded`, `dead`, `blocked_robots`).
5. **Intelligence Analysis & Transparent Ranking**: Explicitly separates **Verified Facts (Evidence)** from **Strategic Interpretation (AI Analysis)**. Maintains separate 0–100 scores for **Source Reliability**, **Evidence Strength**, and **Strategic Relevance** alongside Impact, Urgency, Recency, and Novelty.
6. **Monday Morning Intelligence Brief**: Generates the full 10-section executive report with deterministic, zero-hallucination **Source Appendix** links, interactive **Action Tracking**, brief history, and **Markdown / Email-ready HTML / Print PDF** exports. Explicitly states when a category has no meaningful developments.
7. **Context-Change Reassessment**: When the founder updates business priorities in the Company Intelligence Profile, Signal Stack re-scores existing sources, flags declining sources, recommends new sources as `pending`, and logs a transparent explanation of what changed.
8. **Dual Automation (APScheduler)**:
   - **Weekly Intelligence Brief** (crawl → analyze → generate brief)
   - **Monthly Signal Stack Health Audit** (dead URLs, duplicates, inactive sources, declining relevance, new candidate discovery)
   - Full execution and failure logs visible in the dashboard, plus manual triggers.

---

## Quick Start (Local Setup)

### Prerequisites
- Python 3.11+
- A free **Google Gemini API key** (`GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/apikey)) **OR** local [Ollama](https://ollama.com) running `qwen2.5-coder:14b` / `llama3.2` (100% free fallback).

### 1. Install Dependencies
```bash
git clone <your-repo-url>
cd signal-stack
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
# Export GEMINI_API_KEY (or leave unset to use local Ollama automatically)
export GEMINI_API_KEY="your_free_key_here"
```

### 3. Run the Application
```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```
Open **[http://localhost:8000](http://localhost:8000)** in your browser.

### 4. Reproduce the 3-Company End-to-End Demonstration
To rebuild the SQLite database from scratch and run the full live workflow on **MeetUniversity**, **Linear**, and **Zerodha** (including Internal CSV upload, Monthly Health Audit, and Context-Change Reassessment):
```bash
python scripts/run_demo_e2e.py
```
Generated reports and verification artifacts are written to `reports/`.

---

## Project Structure
```text
signal-stack/
├── backend/
│   ├── schema.sql          # Full SQLite schema (12 normalized tables + indexes)
│   ├── db.py               # SQLite WAL connection & JSON helpers
│   ├── llm.py              # Free-tier Gemini 2.5 Flash client + local Ollama fallback
│   ├── crawler.py          # Respectful crawler (robots.txt, rate limits, RSS/HTML/APIs, dedup)
│   ├── research.py         # Initial research, dynamic Signal Stack discovery & context reassessment
│   ├── interview.py        # Adaptive 10-question interview & profile synthesis
│   ├── analysis.py         # Evidence/interpretation analysis, ranking, CSV/XLSX/PDF/TXT ingestion
│   ├── brief.py            # 10-section Monday Morning Brief engine & deterministic appendix
│   ├── scheduler.py        # APScheduler weekly brief & monthly source-health audit jobs
│   └── main.py             # FastAPI REST API + static frontend host
├── frontend/
│   ├── index.html          # 8-view executive dashboard shell
│   └── app.js              # Interactive SPA (Setup, Profile, Interview, Stack, Sources, Feed, Brief, Settings)
├── scripts/
│   └── run_demo_e2e.py     # Live 3-company E2E test & report exporter
├── sample_internal_data/
│   └── meetuniversity_crm_feedback.csv
├── reports/                # Exported sample Monday Briefs, audit & reassessment evidence
└── docs/
    ├── TECHNICAL_DOCUMENTATION.md
    ├── COST_STATEMENT.md
    └── DEMO_SCRIPT.md
```
