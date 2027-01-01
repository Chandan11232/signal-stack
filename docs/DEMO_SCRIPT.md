# Signal Stack — 5–10 Minute Screen-Recorded Demo Script

Use this walkthrough to record a crisp, high-impact 6–8 minute demo covering every evaluation criterion.

---

## Prep (Before Recording)
1. Start the server:
   ```bash
   cd signal-stack && source .venv/bin/activate
   uvicorn backend.main:app --host 0.0.0.0 --port 8000
   ```
2. Open `http://localhost:8000` in your browser (1440×900 or 1920×1080).
3. Have `sample_internal_data/meetuniversity_crm_feedback.csv` ready on your machine.

---

## Recording Flow (~7 Minutes)

### 0:00–1:00 — 1. Company Setup & Verified Initial Research (MeetUniversity)
- Select **MeetUniversity** in the Company Switcher (or demonstrate adding a new company live).
- Show the **Verified Facts** panel (with real `meetuniversity.com` URLs & snippets) side-by-side with **Assumptions to Verify**.
- Highlight the separation between confirmed facts and inferences.

### 1:00–2:15 — 2. Adaptive 10-Question Founder Interview
- Open **3. AI Interview**.
- Scroll through the 10 MeetUniversity-specific questions (mentioning university recruitment partnerships, visa corridors, IDP/Leverage Edu, etc.).
- Click **Edit Answer** on one question to show live profile re-synthesis.
- Switch briefly to **Linear** in the Company Switcher to prove the 10 interview questions are completely different (SaaS/Jira/AI coding agents, plus Q9 skipped as confidential!). Switch back to **MeetUniversity**.

### 2:15–3:30 — 3. Signal Stack & Internal Intelligence Upload
- Open **4. Signal Stack**.
- Show the 4 category counters and the 6–8 dynamically discovered **Competitors & Substitutes** (IDP Education, Leverage Edu, Leap Scholar, Yocket, etc.) with *"Why it matters"* explanations.
- Scroll through **Customers**, **Competitors**, **Market**, and **Internal Intelligence** (showing every source has a clear *Reason for Inclusion*, credibility score, and item count).
- Show the uploaded `meetuniversity_crm_feedback.csv` insights (recurring objections, lost-deal reasons, product requests).

### 3:30–4:30 — 4. Source Manager, Crawl History & Monthly Audit
- Open **5. Source Manager**.
- Show `approved`, `pending`, and `flagged` sources, HTTP status & health badges, and **Historical Crawl Runs** (showing real sources checked, new signals created, and duplicates skipped).
- Point out the **Monthly Source-Health Audit** report in the right panel.

### 4:30–5:30 — 5. Intelligence Feed (Evidence vs. Interpretation & Ranking)
- Open **6. Intelligence Feed**.
- Filter by Category (`competitors` / `market` / `internal`) and Verification Status.
- Highlight one top-ranked signal card:
  - **Verified Facts (Evidence)** vs. **Strategic Interpretation (AI Analysis)**
  - Separate scores: **Source Reliability**, **Evidence Strength**, **Strategic Relevance**, and **Composite Rank** + ranking explanation.
  - Click a live source link to show 100% traceability.

### 5:30–6:45 — 6. Executive Monday Morning Brief & Action Tracking
- Open **7. Monday Brief**.
- Walk through the 10 sections: Executive Summary (top 5), Customer/Competitor/Market/Internal sections, 3+ Opportunities, Risks & Threats, Recommended Actions table, What to Watch, and the deterministic **Source Appendix**.
- Toggle an action status in the **Action Tracker** sidebar (`open` → `in_progress`).
- Click **Open Email-Ready HTML** / **Download Markdown**.

### 6:45–7:45 — 7. Reusability (3 Companies) + Context-Change Reassessment + Scheduler
- Open **2. Intelligence Profile** for MeetUniversity and show the **Context-Change Reassessment Log** (pivoting focus toward Germany/Europe STEM & AI visa prep → flagging declining sources & adding new Europe-focused pending sources).
- Briefly switch to **Linear** and **Zerodha** in **7. Monday Brief** to show completely distinct briefs, competitors, and industries (and notice how categories without internal uploads explicitly state *"No meaningful developments"* rather than fabricating news!).
- Open **8. Settings & Automation** to show active APScheduler cron jobs (Weekly Brief + Monthly Audit) and Job Execution Logs.
