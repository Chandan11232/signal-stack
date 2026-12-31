"""End-to-end verification & demonstration runner for Signal Stack.

Runs the full live pipeline (no mocks, no fabricated signals) for:
1. MeetUniversity (https://www.meetuniversity.com) — Primary mandatory demo
   + Internal CRM CSV upload
   + Monthly Source-Health Audit
   + Context-Change Reassessment stress test
2. Linear (https://linear.app) — B2B Developer/Product SaaS
3. Zerodha (https://zerodha.com) — Indian Retail Fintech / Brokerage

Exports the 3 generated Monday Morning Briefs and audit/reassessment evidence to reports/.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.analysis import analyze_pending_items, process_internal_upload
from backend.brief import generate_monday_brief
from backend.crawler import run_company_crawl
from backend.db import get_db, init_db, parse_json_field, utc_now
from backend.interview import get_or_create_next_question, submit_interview_answer
from backend.research import (
    discover_and_build_signal_stack,
    reassess_signal_stack_on_context_change,
    run_initial_research,
)
from backend.scheduler import run_monthly_audit_job, sync_company_schedules


MEETUNIVERSITY_ANSWERS = [
    "Our primary revenue comes from international university recruitment partnerships (commission & virtual student fair sponsorships) plus student counseling and test-prep referrals for Indian students applying to UK, USA, Canada, Australia, and Ireland.",
    "Our highest-value segments are postgraduate STEM and MBA applicants from Tier-1 and Tier-2 Indian cities with strong academic profiles and education-loan readiness.",
    "Students struggle with fragmented, biased agent advice, sudden student visa policy changes, hidden tuition/living costs, and slow turnaround on university shortlisting and SOP reviews.",
    "Students choose MeetUniversity because we connect them directly with official international university representatives through virtual fairs and verified data rather than pushing only high-commission colleges.",
    "Our main competitors are IDP Education, Leverage Edu, Leap Scholar, Yocket, Shiksha Study Abroad, and UpGrad Abroad, plus local offline overseas education consultants.",
    "Major market shifts include Canada's study permit caps, UK Graduate Route and dependent visa scrutiny, Australia's Genuine Student test, and surging Indian student interest in Germany and Ireland.",
    "Any sudden visa cap, post-study work rule change, currency depreciation, or university recruitment commission cut can immediately shift student demand across destination corridors.",
    "Over the next 6-12 months we want to grow qualified student applications by 40%, diversify beyond Canada/UK into Europe (Germany/Ireland), and improve counselor response SLAs.",
    "We track student CRM lost-deal reasons, WhatsApp counseling transcripts, university fair attendance drop-offs, and scholarship inquiry logs.",
    "I want the Monday Morning Brief to help me decide which destination corridors to push in marketing, which competitor offers we need to counter, and what visa/policy alerts our counselors must brief students on immediately.",
]

LINEAR_ANSWERS = [
    "We generate SaaS subscription revenue (Standard, Business, Enterprise plans) from software engineering and product teams using Linear for issue tracking, roadmaps, and customer request workflows.",
    "Our highest-value segments are high-velocity technology startups, scale-ups, and modern enterprise engineering orgs migrating off legacy Jira.",
    "Engineering teams are frustrated by bloated, slow project management tools, disconnected customer feedback/support tickets, and manual triage overhead.",
    "Teams choose Linear for extreme speed, keyboard-first craft, opinionated workflows (Cycles, Initiatives), and deep GitHub/GitLab/Slack/Zendesk integrations.",
    "Key competitors are Atlassian Jira, GitHub Projects, Shortcut, Asana, ClickUp, Plane (open source), and emerging AI-native coding/PM workflows.",
    "AI coding agents (Claude Code, Cursor, Devin, Copilot Workspace) are reshaping how issues are scoped, assigned, and resolved, shifting PM tools toward agent-orchestration.",
    "Enterprise security/compliance requirements, Jira AI bundling, or open-source self-hosted alternatives gaining traction could materially impact our upmarket expansion.",
    "Next 6-12 months: win larger enterprise engineering orgs, deepen Customer Requests and Linear Insights, and lead in AI-agent issue workflows.",
    "SKIP",  # Demonstrate confidential skip support
    "Help leadership spot Jira/GitHub competitive moves, emerging developer workflow complaints, and enterprise adoption blockers early.",
]

ZERODHA_ANSWERS = [
    "Our core revenue comes from flat-fee brokerage on F&O and intraday trading, account/AMC fees, and ecosystem products like Coin (direct mutual funds) and Kite Connect APIs.",
    "Highest-value segments are active retail equity/derivatives traders and long-term Indian retail investors using Kite and Coin.",
    "Retail investors struggle with platform reliability during market volatility, complex SEBI/tax rule changes, and avoiding speculative losses in derivatives.",
    "Users choose Zerodha for transparent zero-delivery brokerage, clean distraction-free UX (Kite/Varsity), zero spam/dark patterns, and strong educational trust.",
    "Primary competitors are Groww, Angel One, Upstox, Dhan, ICICI Direct, and HDFC Sky.",
    "SEBI regulatory tightening on F&O weekly expiries, true-to-label exchange charges, STT/capital gains tax changes, and rising mobile-first retail onboarding.",
    "Regulatory changes to F&O lot sizes/margins or brokerage fee structures directly impact trading volumes and revenue mix.",
    "Next 6-12 months: grow long-term investing & wealth adoption (Coin/mutual funds/bonds), maintain rock-solid Kite uptime, and adapt cleanly to SEBI's evolving F&O framework.",
    "Support ticket spikes during market open, Kite API developer forum issues, and TradingQ&A community threads.",
    "Help leadership anticipate regulatory impact, monitor competitor fee/feature moves (especially Groww, Dhan, Angel One), and catch retail trader pain points early.",
]


async def run_company_flow(name: str, website: str, answers: list[str], slug: str, upload_csv: Path | None = None) -> int:
    print(f"\n{'='*70}\nRUNNING FULL E2E WORKFLOW: {name} ({website})\n{'='*70}")
    now = utc_now()
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO companies (name, website, status, created_at, updated_at) VALUES (?, ?, 'setup', ?, ?)",
            (name, website, now, now),
        )
        cid = cur.lastrowid
        conn.execute("INSERT INTO company_settings (company_id, updated_at) VALUES (?, ?)", (cid, now))
    sync_company_schedules(cid)

    # 1. Initial Research
    print(f"[{name}] 1/6 Running Initial Research...")
    res = await run_initial_research(cid)
    print(
        f"  -> Verified facts: {len(res['research'].get('verified_facts', []))}, "
        f"Assumptions: {len(res['research'].get('assumptions', []))}, "
        f"Industry: {res['research'].get('industry')}"
    )

    # 2. Adaptive 10-question Interview
    print(f"[{name}] 2/6 Running Adaptive 10-Question Interview...")
    for idx, ans in enumerate(answers, 1):
        nxt = await get_or_create_next_question(cid)
        q = nxt["question"]
        if not q:
            break
        print(f"  Q{q['question_number']} [{q['topic']}]: {q['question_text'][:110]}")
        is_skip = ans == "SKIP"
        await submit_interview_answer(cid, q["id"], None if is_skip else ans, skip=is_skip)

    # 3. Build Signal Stack
    print(f"[{name}] 3/6 Discovering Competitors & Building Signal Stack...")
    stack_res = await discover_and_build_signal_stack(cid)
    print(f"  -> Competitors: {stack_res['total_competitors']}, Sources: {stack_res['total_sources']}")

    # 4. Optional Internal Intelligence Upload
    if upload_csv and upload_csv.exists():
        print(f"[{name}] 4/6 Uploading Internal Intelligence CSV ({upload_csv.name})...")
        up_res = await process_internal_upload(cid, upload_csv.name, upload_csv.read_bytes())
        print(f"  -> Extracted {up_res['signals_created']} internal signals")

    # 5. Live Crawl + Intelligence Analysis
    print(f"[{name}] 5/6 Crawling Approved Sources & Analyzing Signals...")
    crawl_res = await run_company_crawl(cid, run_type="manual")
    print(
        f"  -> Checked: {crawl_res['sources_checked']}, Failed: {crawl_res['sources_failed']}, "
        f"Discovered: {crawl_res['items_discovered']}, New Signals: {crawl_res['signals_created']}, "
        f"Dupes Skipped: {crawl_res['duplicates_skipped']}"
    )
    analysis_res = await analyze_pending_items(cid, limit=35)
    print(f"  -> Analyzed: {analysis_res['analyzed']} signals")

    # 6. Generate Monday Morning Brief
    print(f"[{name}] 6/6 Generating Monday Morning Brief...")
    brief_res = await generate_monday_brief(cid, trigger="manual")
    print(f"  -> Brief #{brief_res['id']} generated ({brief_res['signals_included']} traceable signals)")

    reports_dir = ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)
    (reports_dir / f"{slug}_monday_brief.md").write_text(brief_res["markdown"], encoding="utf-8")
    return cid


async def main() -> None:
    # Start fresh DB for clean deterministic demonstration
    db_file = ROOT / "data" / "signal_stack.db"
    if db_file.exists():
        db_file.unlink()
    init_db()

    reports_dir = ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)

    # Company 1: MeetUniversity (Mandatory Primary Demo)
    mu_id = await run_company_flow(
        "MeetUniversity",
        "https://www.meetuniversity.com",
        MEETUNIVERSITY_ANSWERS,
        "meetuniversity",
        upload_csv=ROOT / "sample_internal_data" / "meetuniversity_crm_feedback.csv",
    )

    # Run Monthly Source-Health Audit on MeetUniversity
    print("\n[MeetUniversity] Running Monthly Signal Stack Health Audit...")
    audit_res = await run_monthly_audit_job(mu_id, trigger="manual")
    if audit_res.get("ok"):
        (reports_dir / "meetuniversity_monthly_audit.json").write_text(
            json.dumps(audit_res["report"], indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"  -> Audit summary: {audit_res['report'].get('summary', '')[:160]}")

    # Run Context-Change Reassessment Stress Test on MeetUniversity
    print("\n[MeetUniversity] Running Context-Change Reassessment Stress Test...")
    with get_db() as conn:
        row = conn.execute("SELECT profile_json FROM companies WHERE id=?", (mu_id,)).fetchone()
        prof = parse_json_field(row["profile_json"], {})
        prof["growth_priorities"] = [
            "Aggressively expand into Germany and European public STEM universities (TU9, APS visa prep)",
            "Launch AI-assisted visa interview and blocked-account readiness workflows",
            "Reduce reliance on Canada study permit corridor due to federal caps",
        ]
        prof["founder_context_notes"] = "Strategic pivot: shifting 60% of growth budget from Canada/Australia toward Germany, Ireland, and European English-taught STEM programs."
        conn.execute(
            "UPDATE companies SET profile_json=?, context_version=context_version+1, updated_at=? WHERE id=?",
            (json.dumps(prof, ensure_ascii=False), utc_now(), mu_id),
        )
    reassess_res = await reassess_signal_stack_on_context_change(
        mu_id,
        "Shifting growth focus from Canada/Australia toward Germany/Europe STEM programs & AI visa readiness.",
    )
    (reports_dir / "meetuniversity_context_reassessment.json").write_text(
        json.dumps(reassess_res, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"  -> Reassessment complete: flagged={reassess_res['flagged_count']}, "
        f"archived={reassess_res['archived_count']}, new_pending={reassess_res['new_pending_sources_count']}"
    )

    # Company 2: Linear (B2B Developer SaaS)
    await run_company_flow("Linear", "https://linear.app", LINEAR_ANSWERS, "linear")

    # Company 3: Zerodha (Indian Retail Fintech)
    await run_company_flow("Zerodha", "https://zerodha.com", ZERODHA_ANSWERS, "zerodha")

    # Summary Verification Report
    with get_db() as conn:
        summary = []
        total_signals = 0
        for row in conn.execute("SELECT id, name, industry FROM companies ORDER BY id").fetchall():
            cid = row["id"]
            src_approved = conn.execute("SELECT COUNT(*) FROM sources WHERE company_id=? AND status='approved'", (cid,)).fetchone()[0]
            src_total = conn.execute("SELECT COUNT(*) FROM sources WHERE company_id=?", (cid,)).fetchone()[0]
            comps = conn.execute("SELECT COUNT(*) FROM competitors WHERE company_id=?", (cid,)).fetchone()[0]
            qs = conn.execute("SELECT COUNT(*) FROM interview_questions WHERE company_id=?", (cid,)).fetchone()[0]
            sigs = conn.execute("SELECT COUNT(*) FROM intelligence_items WHERE company_id=?", (cid,)).fetchone()[0]
            briefs = conn.execute("SELECT COUNT(*) FROM briefs WHERE company_id=?", (cid,)).fetchone()[0]
            total_signals += sigs
            summary.append(
                {
                    "company": row["name"],
                    "industry": row["industry"],
                    "interview_questions": qs,
                    "competitors": comps,
                    "approved_sources": src_approved,
                    "total_sources": src_total,
                    "intelligence_records": sigs,
                    "briefs": briefs,
                }
            )
    print("\n" + "=" * 70)
    print("FINAL E2E VERIFICATION SUMMARY")
    print("=" * 70)
    print(json.dumps({"companies": summary, "total_intelligence_records": total_signals}, indent=2))
    (reports_dir / "e2e_verification_summary.json").write_text(
        json.dumps({"companies": summary, "total_intelligence_records": total_signals}, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    asyncio.run(main())
