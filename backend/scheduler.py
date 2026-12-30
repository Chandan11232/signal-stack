"""APScheduler automation for Weekly Intelligence Briefs and Monthly Signal Stack Health Audits."""
from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import quote_plus

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from .analysis import analyze_pending_items
from .brief import generate_monday_brief
from .crawler import ddg_search, fetch_source_items, normalize_url, run_company_crawl
from .db import get_db, parse_json_field, utc_now
from .llm import generate_json

logger = logging.getLogger("signal_stack.scheduler")

scheduler = AsyncIOScheduler()


async def run_weekly_brief_job(company_id: int, trigger: str = "scheduled_weekly") -> dict[str, Any]:
    """Full automated pipeline: crawl approved sources -> analyze new signals -> generate Monday Morning Brief."""
    started = utc_now()
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO job_logs (company_id, job_name, status, message, started_at) VALUES (?, 'weekly_brief', 'running', 'Starting weekly brief pipeline', ?)",
            (company_id, started),
        )
        log_id = cur.lastrowid

    try:
        crawl_res = await run_company_crawl(company_id, run_type="weekly_brief")
        analysis_res = await analyze_pending_items(company_id, limit=35)
        brief_res = await generate_monday_brief(company_id, trigger=trigger)
        msg = (
            f"Checked {crawl_res['sources_checked']} sources ({crawl_res['sources_failed']} failed), "
            f"created {crawl_res['signals_created']} new signals, analyzed {analysis_res['analyzed']}, "
            f"generated brief #{brief_res['id']}."
        )
        with get_db() as conn:
            conn.execute(
                "UPDATE job_logs SET status='success', message=?, finished_at=? WHERE id=?",
                (msg, utc_now(), log_id),
            )
        return {"ok": True, "crawl": crawl_res, "analysis": analysis_res, "brief": brief_res}
    except Exception as exc:
        logger.exception("Weekly brief job failed for company %s", company_id)
        with get_db() as conn:
            conn.execute(
                "UPDATE job_logs SET status='failed', message=?, finished_at=? WHERE id=?",
                (f"Error: {str(exc)[:400]}", utc_now(), log_id),
            )
        return {"ok": False, "error": str(exc)}


async def run_monthly_audit_job(company_id: int, trigger: str = "scheduled_monthly") -> dict[str, Any]:
    """Monthly Signal Stack Health Audit: dead URLs, duplicates, inactive sources, declining relevance, new source recommendations."""
    started = utc_now()
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO job_logs (company_id, job_name, status, message, started_at) VALUES (?, 'monthly_audit', 'running', 'Starting monthly source health audit', ?)",
            (company_id, started),
        )
        log_id = cur.lastrowid

    try:
        with get_db() as conn:
            company = dict(conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone())
            sources = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM sources WHERE company_id=? AND source_type != 'internal_upload' ORDER BY id",
                    (company_id,),
                ).fetchall()
            ]

        profile = parse_json_field(company["profile_json"], {})
        dead_sources: list[dict[str, Any]] = []
        inactive_sources: list[dict[str, Any]] = []
        duplicate_sources: list[dict[str, Any]] = []
        declining_sources: list[dict[str, Any]] = []

        # 1. Live health check on a sample or failing/unchecked sources
        now = utc_now()
        seen_names: dict[str, int] = {}
        for s in sources:
            norm_name = s["name"].strip().lower()
            if norm_name in seen_names:
                duplicate_sources.append({"id": s["id"], "name": s["name"], "url": s["url"], "duplicate_of_id": seen_names[norm_name]})
            else:
                seen_names[norm_name] = s["id"]

            if s["health_status"] in ("unknown", "degraded", "dead") or s["last_checked_at"] is None:
                res = await fetch_source_items(s)
                new_health = res.get("health", "degraded") if res.get("ok") else res.get("health", "dead")
                with get_db() as conn:
                    conn.execute(
                        "UPDATE sources SET health_status=?, last_http_status=?, last_checked_at=?, updated_at=? WHERE id=?",
                        (new_health, res.get("status_code", 0), now, now, s["id"]),
                    )
                s["health_status"] = new_health

            if s["health_status"] in ("dead", "blocked_robots") or s["consecutive_failures"] >= 2:
                dead_sources.append({"id": s["id"], "name": s["name"], "url": s["url"], "health_status": s["health_status"]})
            if s["items_collected"] == 0 and s["status"] == "approved":
                inactive_sources.append({"id": s["id"], "name": s["name"], "url": s["url"]})
            if (s.get("relevance_score") or 80) < 55:
                declining_sources.append({"id": s["id"], "name": s["name"], "relevance_score": s["relevance_score"]})

        # 2. Discover fresh candidate sources via live web search + LLM
        industry = profile.get("sub_industry") or profile.get("industry") or company["name"]
        fresh_hits = await ddg_search(f"{industry} industry newsletter OR blog OR news OR community 2026", max_results=6)

        prompt = f"""You are auditing the Signal Stack for {company['name']} ({industry}).

DEAD / FAILING SOURCES: {json.dumps(dead_sources)}
INACTIVE (0 items) SOURCES: {json.dumps(inactive_sources)}
DUPLICATE SOURCES: {json.dumps(duplicate_sources)}
DECLINING RELEVANCE SOURCES: {json.dumps(declining_sources)}
RECENT WEB DISCOVERY CANDIDATES: {json.dumps(fresh_hits)}

Produce a concise Monthly Source-Health Audit Report with:
- executive summary of stack health
- recommended removals (citing specific source IDs from dead/duplicate/inactive/declining lists)
- 2-3 recommended new sources to add (with real URLs or valid `search://news?q=...` / `google_news_rss` URLs)

Return JSON:
{{
  "summary": "2-3 sentence health assessment",
  "recommended_removals": [{{"source_id": 1, "name": "...", "reason": "..."}}],
  "recommended_additions": [
    {{
      "category": "customers|competitors|market",
      "name": "...",
      "url": "...",
      "source_type": "webpage|rss|google_news_rss|web_search",
      "reason_for_inclusion": "...",
      "credibility_score": 75
    }}
  ]
}}
"""
        audit_ai = await generate_json(prompt, system="Be concrete and actionable. Only recommend removals for actual failing/inactive/declining sources.")

        added_pending = 0
        with get_db() as conn:
            for rec in audit_ai.get("recommended_additions", [])[:3]:
                surl = (rec.get("url") or "").strip()
                stype = rec.get("source_type", "web_search")
                if not surl:
                    continue
                if stype == "web_search" and not surl.startswith("search://"):
                    surl = f"search://web?q={quote_plus(surl)}"
                elif stype != "web_search":
                    surl = normalize_url(surl)
                cur = conn.execute(
                    """INSERT OR IGNORE INTO sources
                       (company_id, category, name, url, source_type, reason_for_inclusion,
                        specificity_note, credibility_score, status, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, 'Discovered during Monthly Signal Stack Audit', ?, 'pending', ?, ?)""",
                    (
                        company_id,
                        rec.get("category", "market") if rec.get("category") in ("customers", "competitors", "market") else "market",
                        (rec.get("name") or surl)[:140],
                        surl,
                        stype if stype in ("webpage", "rss", "google_news_rss", "web_search", "hn_api", "stackexchange_api") else "web_search",
                        rec.get("reason_for_inclusion", "Recommended by monthly health audit"),
                        max(30, min(95, int(rec.get("credibility_score", 72)))),
                        now,
                        now,
                    ),
                )
                if cur.rowcount > 0:
                    added_pending += 1

            report_obj = {
                "total_sources_audited": len(sources),
                "dead_or_blocked_sources": dead_sources,
                "inactive_sources": inactive_sources,
                "duplicate_sources": duplicate_sources,
                "declining_relevance_sources": declining_sources,
                "recommended_removals": audit_ai.get("recommended_removals", []),
                "recommended_additions": audit_ai.get("recommended_additions", []),
                "new_pending_added": added_pending,
                "summary": audit_ai.get("summary", "Monthly Signal Stack audit completed."),
            }
            cur = conn.execute(
                """INSERT INTO audit_reports (company_id, audit_type, summary, report_json, trigger_source, created_at)
                   VALUES (?, 'monthly_health', ?, ?, ?, ?)""",
                (company_id, report_obj["summary"], json.dumps(report_obj, ensure_ascii=False), trigger, now),
            )
            audit_id = cur.lastrowid
            conn.execute(
                "UPDATE job_logs SET status='success', message=?, finished_at=? WHERE id=?",
                (
                    f"Audited {len(sources)} sources: {len(dead_sources)} dead/blocked, {len(inactive_sources)} inactive, {len(duplicate_sources)} duplicates, {added_pending} new candidates added.",
                    utc_now(),
                    log_id,
                ),
            )

        return {"ok": True, "audit_id": audit_id, "report": report_obj}
    except Exception as exc:
        logger.exception("Monthly audit job failed for company %s", company_id)
        with get_db() as conn:
            conn.execute(
                "UPDATE job_logs SET status='failed', message=?, finished_at=? WHERE id=?",
                (f"Error: {str(exc)[:400]}", utc_now(), log_id),
            )
        return {"ok": False, "error": str(exc)}


def sync_company_schedules(company_id: int) -> None:
    """Register or update APScheduler jobs for a company from its company_settings row."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM company_settings WHERE company_id=?", (company_id,)).fetchone()
        if not row:
            return
        cfg = dict(row)

    weekly_id = f"weekly_brief_{company_id}"
    monthly_id = f"monthly_audit_{company_id}"

    for jid in (weekly_id, monthly_id):
        if scheduler.get_job(jid):
            scheduler.remove_job(jid)

    tz = cfg.get("timezone") or "UTC"
    if cfg.get("weekly_job_enabled", 1):
        try:
            hh, mm = (cfg.get("briefing_time") or "07:00").split(":")[:2]
            day = cfg.get("briefing_day") or "mon"
            scheduler.add_job(
                run_weekly_brief_job,
                CronTrigger(day_of_week=day, hour=int(hh), minute=int(mm), timezone=tz),
                args=[company_id, "scheduled_weekly"],
                id=weekly_id,
                replace_existing=True,
            )
        except Exception as exc:
            logger.warning("Failed to schedule weekly job for company %s: %s", company_id, exc)

    if cfg.get("monthly_audit_enabled", 1):
        try:
            day_num = max(1, min(28, int(cfg.get("monthly_audit_day") or 1)))
            scheduler.add_job(
                run_monthly_audit_job,
                CronTrigger(day=day_num, hour=6, minute=0, timezone=tz),
                args=[company_id, "scheduled_monthly"],
                id=monthly_id,
                replace_existing=True,
            )
        except Exception as exc:
            logger.warning("Failed to schedule monthly audit for company %s: %s", company_id, exc)


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.start()
    with get_db() as conn:
        rows = conn.execute("SELECT company_id FROM company_settings").fetchall()
    for r in rows:
        sync_company_schedules(r["company_id"])


def get_scheduled_jobs_info() -> list[dict[str, Any]]:
    jobs = []
    if scheduler.running:
        for job in scheduler.get_jobs():
            jobs.append(
                {
                    "id": job.id,
                    "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                    "trigger": str(job.trigger),
                }
            )
    return jobs
