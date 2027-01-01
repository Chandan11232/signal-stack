# Signal Stack — Cost Statement & Free-Tier Disclosures

Signal Stack is built **100% with free, open-source software and genuinely free API tiers**. Zero paid APIs, paid scraping platforms, or paid AI services are used.

---

## 1. Component Cost Breakdown

| Layer | Technology / Service | Cost | License / Tier |
|---|---|---|---|
| **Backend Web Framework** | Python 3 + FastAPI + Uvicorn | \$0 | Open Source (MIT / BSD) |
| **Database** | SQLite (WAL mode) | \$0 | Public Domain |
| **Job Scheduler** | APScheduler (`AsyncIOScheduler`) | \$0 | Open Source (MIT) |
| **HTTP & HTML Parsing** | `httpx`, `BeautifulSoup4`, `feedparser` | \$0 | Open Source (BSD / MIT) |
| **Internal Document Parsing** | `csv` (stdlib), `openpyxl`, `pypdf` | \$0 | Open Source (MIT / BSD) |
| **Web & News Discovery** | `ddgs` (DuckDuckGo Search), Google News RSS, HN Algolia API, StackExchange API | \$0 | Public / Free APIs |
| **Primary LLM** | Google Gemini 2.5 Flash (`GEMINI_API_KEY`) | \$0 | Google AI Studio Free Tier |
| **Fallback LLM** | Ollama (`qwen2.5-coder:14b` / `llama3.2`) | \$0 | 100% Local Open-Weight Models |
| **Frontend UI** | Vanilla ES Modules + Tailwind CSS CDN | \$0 | Open Source (MIT) |
| **Total Monthly Cost** | | **\$0 / month** | |

---

## 2. Free-Tier & Public Source Limitations (Disclosed)

1. **Google Gemini Free Tier Rate Limits**:
   - Gemini 2.5 Flash free tier enforces requests-per-minute (RPM) and requests-per-day (RPD) quotas.
   - *Mitigation*: Signal Stack batches intelligence analysis (6 items per LLM call) to minimize call volume and automatically falls back to local **Ollama** if Gemini returns HTTP 429 or is unconfigured.
2. **DuckDuckGo (`ddgs`) & Public Search Rate Limits**:
   - Public web/news search endpoints may throttle rapid bursts.
   - *Mitigation*: Queries are bounded (`max_results=6..8`), cached in SQLite, and executed under controlled concurrency (`Semaphore(4)`).
3. **Website `robots.txt` & Anti-Bot Protections**:
   - Some websites (e.g., Reddit direct scraping, LinkedIn, paywalled news) block automated crawlers via `robots.txt` or HTTP 403.
   - *Mitigation*: Signal Stack strictly respects `robots.txt`, never bypasses authentication or bot walls, logs blocked URLs as `blocked_robots`, and uses public RSS feeds, official APIs (HN Algolia, StackExchange), or public search indices instead.
4. **Google News RSS Metadata**:
   - Google News RSS links redirect through `news.google.com/rss/articles/...` and provide concise article summaries rather than full paywalled body text.
   - *Mitigation*: The analysis engine explicitly scores `evidence_strength` lower for snippet-only secondary sources than for primary announcements or internal records.
5. **Local Scheduler Uptime**:
   - APScheduler runs inside the FastAPI process; if deployed on a sleeping free-tier host (e.g., Render free tier), scheduled triggers pause while the container is asleep.
   - *Mitigation*: All weekly and monthly jobs can be triggered manually via the dashboard or via an external free cron ping (e.g., GitHub Actions) to the REST endpoints.
