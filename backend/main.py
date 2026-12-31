"""Signal Stack FastAPI application."""
from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .analysis import analyze_pending_items, process_internal_upload
from .brief import generate_monday_brief
from .crawler import normalize_url, run_company_crawl
from .db import get_db, init_db, parse_json_field, utc_now
from .interview import get_or_create_next_question, submit_interview_answer
from .llm import get_active_provider
from .research import (
    discover_and_build_signal_stack,
    reassess_signal_stack_on_context_change,
    run_initial_research,
)
from .scheduler import (
    get_scheduled_jobs_info,
    run_monthly_audit_job,
    run_weekly_brief_job,
    scheduler,
    start_scheduler,
    sync_company_schedules,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("signal_stack.api")

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Signal Stack — Company Intelligence & Executive Briefing Engine", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------- Request Models ----------------

class CompanyCreate(BaseModel):
    name: str
    website: str


class ProfileUpdate(BaseModel):
    profile: dict[str, Any]
    reassess_stack: bool = False
    change_summary: str = ""


class InterviewAnswerIn(BaseModel):
    question_id: int
    answer_text: str | None = None
    skip: bool = False


class SourceCreate(BaseModel):
    category: str
    name: str
    url: str
    source_type: str = "webpage"
    reason_for_inclusion: str
    specificity_note: str = ""
    credibility_score: int = 70
    competitor_id: int | None = None
    status: str = "approved"


class SourceStatusUpdate(BaseModel):
    status: str  # approved | pending | archived | flagged


class ActionStatusUpdate(BaseModel):
    status: str  # open | in_progress | done | dismissed


class SettingsUpdate(BaseModel):
    briefing_day: str = "mon"
    briefing_time: str = "07:00"
    timezone: str = "UTC"
    monitoring_frequency: str = "daily"
    source_refresh_frequency: str = "weekly"
    monthly_audit_day: int = 1
    weekly_job_enabled: bool = True
    monthly_audit_enabled: bool = True


# ---------------- System & Health ----------------

@app.get("/health")
@app.get("/api/health")
async def api_health():
    return {
        "status": "ok",
        "llm": get_active_provider(),
        "scheduler_running": scheduler.running,
        "scheduled_jobs": get_scheduled_jobs_info(),
    }


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return PlainTextResponse("", status_code=204)


# ---------------- Companies ----------------

@app.get("/api/companies")
async def list_companies():
    with get_db() as conn:
        rows = conn.execute(
            """SELECT c.*,
               (SELECT COUNT(*) FROM sources s WHERE s.company_id=c.id AND s.status='approved') AS approved_sources,
               (SELECT COUNT(*) FROM competitors cp WHERE cp.company_id=c.id) AS competitors_count,
               (SELECT COUNT(*) FROM intelligence_items i WHERE i.company_id=c.id) AS signals_count,
               (SELECT COUNT(*) FROM briefs b WHERE b.company_id=c.id) AS briefs_count
               FROM companies c ORDER BY c.id ASC"""
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["initial_research"] = parse_json_field(d.pop("initial_research_json", "{}"), {})
        d["profile"] = parse_json_field(d.pop("profile_json", "{}"), {})
        out.append(d)
    return out


@app.post("/api/companies")
async def create_company(body: CompanyCreate):
    now = utc_now()
    website = normalize_url(body.website)
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO companies (name, website, status, created_at, updated_at) VALUES (?, ?, 'setup', ?, ?)",
            (body.name.strip(), website, now, now),
        )
        cid = cur.lastrowid
        conn.execute(
            "INSERT INTO company_settings (company_id, updated_at) VALUES (?, ?)",
            (cid, now),
        )
    sync_company_schedules(cid)
    return {"id": cid, "name": body.name.strip(), "website": website, "status": "setup"}


@app.get("/api/companies/{company_id}")
async def get_company(company_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Company not found")
        d = dict(row)
        d["initial_research"] = parse_json_field(d.pop("initial_research_json", "{}"), {})
        d["profile"] = parse_json_field(d.pop("profile_json", "{}"), {})
        d["settings"] = dict(conn.execute("SELECT * FROM company_settings WHERE company_id=?", (company_id,)).fetchone() or {})
        d["competitors"] = [
            dict(r) for r in conn.execute("SELECT * FROM competitors WHERE company_id=? ORDER BY id", (company_id,)).fetchall()
        ]
        d["counts"] = {
            "sources_approved": conn.execute("SELECT COUNT(*) FROM sources WHERE company_id=? AND status='approved'", (company_id,)).fetchone()[0],
            "sources_pending": conn.execute("SELECT COUNT(*) FROM sources WHERE company_id=? AND status='pending'", (company_id,)).fetchone()[0],
            "signals_total": conn.execute("SELECT COUNT(*) FROM intelligence_items WHERE company_id=?", (company_id,)).fetchone()[0],
            "briefs_total": conn.execute("SELECT COUNT(*) FROM briefs WHERE company_id=?", (company_id,)).fetchone()[0],
        }
    return d


@app.delete("/api/companies/{company_id}")
async def delete_company(company_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM companies WHERE id=?", (company_id,))
    return {"deleted": True}


@app.post("/api/companies/{company_id}/research")
async def trigger_initial_research(company_id: int):
    try:
        return await run_initial_research(company_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


@app.put("/api/companies/{company_id}/profile")
async def update_company_profile(company_id: int, body: ProfileUpdate):
    now = utc_now()
    with get_db() as conn:
        row = conn.execute("SELECT id, context_version FROM companies WHERE id=?", (company_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Company not found")
        new_ver = (row["context_version"] or 1) + 1
        conn.execute(
            "UPDATE companies SET profile_json=?, industry=?, context_version=?, updated_at=? WHERE id=?",
            (
                json.dumps(body.profile, ensure_ascii=False),
                body.profile.get("industry", ""),
                new_ver,
                now,
                company_id,
            ),
        )
    reassessment = None
    if body.reassess_stack:
        reassessment = await reassess_signal_stack_on_context_change(company_id, body.change_summary)
    return {"updated": True, "context_version": new_ver, "reassessment": reassessment}


# ---------------- Adaptive Interview ----------------

@app.get("/api/companies/{company_id}/interview")
async def get_interview_state(company_id: int):
    with get_db() as conn:
        qs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM interview_questions WHERE company_id=? ORDER BY question_number ASC",
                (company_id,),
            ).fetchall()
        ]
    return {"questions": qs, "total": 10}


@app.post("/api/companies/{company_id}/interview/next")
async def next_interview_question(company_id: int):
    return await get_or_create_next_question(company_id)


@app.post("/api/companies/{company_id}/interview/answer")
async def answer_interview_question(company_id: int, body: InterviewAnswerIn):
    try:
        return await submit_interview_answer(company_id, body.question_id, body.answer_text, body.skip)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


# ---------------- Signal Stack & Sources ----------------

@app.post("/api/companies/{company_id}/signal-stack/build")
async def build_signal_stack(company_id: int):
    return await discover_and_build_signal_stack(company_id)


@app.post("/api/companies/{company_id}/signal-stack/reassess")
async def reassess_signal_stack(company_id: int, change_summary: str = Query(default="")):
    return await reassess_signal_stack_on_context_change(company_id, change_summary)


@app.get("/api/companies/{company_id}/sources")
async def list_sources(company_id: int, category: str | None = None, status: str | None = None):
    sql = """SELECT s.*, c.name AS competitor_name
             FROM sources s LEFT JOIN competitors c ON c.id = s.competitor_id
             WHERE s.company_id=?"""
    params: list[Any] = [company_id]
    if category:
        sql += " AND s.category=?"
        params.append(category)
    if status:
        sql += " AND s.status=?"
        params.append(status)
    sql += " ORDER BY s.category, s.relevance_score DESC, s.id ASC"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/companies/{company_id}/sources")
async def add_source(company_id: int, body: SourceCreate):
    now = utc_now()
    url = body.url.strip()
    if body.source_type != "web_search" and not url.startswith(("internal://", "search://")):
        url = normalize_url(url)
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO sources
               (company_id, category, competitor_id, name, url, source_type, reason_for_inclusion,
                specificity_note, credibility_score, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                company_id,
                body.category,
                body.competitor_id,
                body.name.strip(),
                url,
                body.source_type,
                body.reason_for_inclusion.strip(),
                body.specificity_note.strip(),
                body.credibility_score,
                body.status,
                now,
                now,
            ),
        )
        src = dict(conn.execute("SELECT * FROM sources WHERE id=?", (cur.lastrowid,)).fetchone())
    return src


@app.patch("/api/companies/{company_id}/sources/{source_id}")
async def update_source_status(company_id: int, source_id: int, body: SourceStatusUpdate):
    if body.status not in ("approved", "pending", "archived", "flagged"):
        raise HTTPException(400, "Invalid status")
    with get_db() as conn:
        conn.execute(
            "UPDATE sources SET status=?, updated_at=? WHERE id=? AND company_id=?",
            (body.status, utc_now(), source_id, company_id),
        )
    return {"updated": True, "status": body.status}


@app.delete("/api/companies/{company_id}/sources/{source_id}")
async def delete_source(company_id: int, source_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM sources WHERE id=? AND company_id=?", (source_id, company_id))
    return {"deleted": True}


# ---------------- Crawling & Internal Uploads ----------------

@app.post("/api/companies/{company_id}/crawl")
async def trigger_crawl(company_id: int, analyze: bool = True):
    crawl_res = await run_company_crawl(company_id, run_type="manual")
    analysis_res = await analyze_pending_items(company_id, limit=35) if analyze else {"analyzed": 0}
    return {"crawl": crawl_res, "analysis": analysis_res}


@app.get("/api/companies/{company_id}/crawl-runs")
async def list_crawl_runs(company_id: int):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM crawl_runs WHERE company_id=? ORDER BY id DESC LIMIT 20",
            (company_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/companies/{company_id}/internal-upload")
async def upload_internal_file(company_id: int, file: UploadFile = File(...)):
    content = await file.read()
    if not content:
        raise HTTPException(400, "Empty file")
    return await process_internal_upload(company_id, file.filename or "upload.txt", content)


@app.get("/api/companies/{company_id}/internal-uploads")
async def list_internal_uploads(company_id: int):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM internal_uploads WHERE company_id=? ORDER BY id DESC",
            (company_id,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["insights"] = parse_json_field(d.pop("insights_json", "{}"), {})
        out.append(d)
    return out


# ---------------- Intelligence Feed ----------------

@app.get("/api/companies/{company_id}/intelligence")
async def list_intelligence(
    company_id: int,
    category: str | None = None,
    competitor_id: int | None = None,
    sentiment: str | None = None,
    urgency: str | None = None,
    verification_status: str | None = None,
    min_relevance: int = 0,
    date_from: str | None = None,
    sort_by: str = "rank",  # rank | date
):
    sql = """SELECT i.*, s.name AS source_name, c.name AS competitor_name
             FROM intelligence_items i
             LEFT JOIN sources s ON s.id = i.source_id
             LEFT JOIN competitors c ON c.id = i.competitor_id
             WHERE i.company_id=?"""
    params: list[Any] = [company_id]
    if category:
        sql += " AND i.category=?"
        params.append(category)
    if competitor_id:
        sql += " AND i.competitor_id=?"
        params.append(competitor_id)
    if sentiment:
        sql += " AND i.sentiment_or_type=?"
        params.append(sentiment)
    if urgency:
        sql += " AND i.urgency=?"
        params.append(urgency)
    if verification_status:
        sql += " AND i.verification_status=?"
        params.append(verification_status)
    if min_relevance > 0:
        sql += " AND i.strategic_relevance >= ?"
        params.append(min_relevance)
    if date_from:
        sql += " AND COALESCE(i.published_at, i.discovered_at) >= ?"
        params.append(date_from)

    sql += " ORDER BY i.discovered_at DESC" if sort_by == "date" else " ORDER BY i.composite_rank_score DESC, i.discovered_at DESC"
    sql += " LIMIT 120"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


# ---------------- Monday Briefs & Action Tracking ----------------

@app.post("/api/companies/{company_id}/briefs/generate")
async def trigger_brief_generation(company_id: int, crawl_first: bool = False):
    if crawl_first:
        return await run_weekly_brief_job(company_id, trigger="manual")
    return await generate_monday_brief(company_id, trigger="manual")


@app.get("/api/companies/{company_id}/briefs")
async def list_briefs(company_id: int):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM briefs WHERE company_id=? ORDER BY id DESC",
            (company_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["brief"] = parse_json_field(d.pop("brief_json", "{}"), {})
            d["actions"] = [
                dict(a)
                for a in conn.execute(
                    "SELECT * FROM brief_actions WHERE brief_id=? ORDER BY id ASC",
                    (d["id"],),
                ).fetchall()
            ]
            out.append(d)
    return out


@app.get("/api/companies/{company_id}/briefs/{brief_id}/export")
async def export_brief(company_id: int, brief_id: int, fmt: str = "markdown"):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM briefs WHERE id=? AND company_id=?",
            (brief_id, company_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Brief not found")
        b = dict(row)

    if fmt == "html":
        brief_obj = parse_json_field(b["brief_json"], {})
        esc_md = b["markdown_content"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        html = f"""<!doctype html><html><head><meta charset="utf-8"><title>{b['title']}</title>
        <style>body{{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;max-width:860px;margin:32px auto;padding:0 20px;color:#0f172a;line-height:1.6}}
        h1,h2,h3{{color:#1e293b}} pre{{white-space:pre-wrap;font-family:inherit;background:#f8fafc;padding:24px;border-radius:10px;border:1px solid #e2e8f0}}</style>
        </head><body><h1>{b['title']}</h1><p><em>Email-ready executive export ({b['period_start']} to {b['period_end']})</em></p><pre>{esc_md}</pre></body></html>"""
        return HTMLResponse(html)
    return PlainTextResponse(b["markdown_content"], media_type="text/markdown")


@app.patch("/api/actions/{action_id}")
async def update_action_status(action_id: int, body: ActionStatusUpdate):
    if body.status not in ("open", "in_progress", "done", "dismissed"):
        raise HTTPException(400, "Invalid status")
    with get_db() as conn:
        conn.execute("UPDATE brief_actions SET status=?, updated_at=? WHERE id=?", (body.status, utc_now(), action_id))
    return {"updated": True}


# ---------------- Settings, Audits & Job Logs ----------------

@app.put("/api/companies/{company_id}/settings")
async def update_settings(company_id: int, body: SettingsUpdate):
    now = utc_now()
    with get_db() as conn:
        conn.execute(
            """INSERT INTO company_settings
               (company_id, briefing_day, briefing_time, timezone, monitoring_frequency,
                source_refresh_frequency, monthly_audit_day, weekly_job_enabled, monthly_audit_enabled, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(company_id) DO UPDATE SET
                 briefing_day=excluded.briefing_day,
                 briefing_time=excluded.briefing_time,
                 timezone=excluded.timezone,
                 monitoring_frequency=excluded.monitoring_frequency,
                 source_refresh_frequency=excluded.source_refresh_frequency,
                 monthly_audit_day=excluded.monthly_audit_day,
                 weekly_job_enabled=excluded.weekly_job_enabled,
                 monthly_audit_enabled=excluded.monthly_audit_enabled,
                 updated_at=excluded.updated_at""",
            (
                company_id,
                body.briefing_day,
                body.briefing_time,
                body.timezone,
                body.monitoring_frequency,
                body.source_refresh_frequency,
                body.monthly_audit_day,
                1 if body.weekly_job_enabled else 0,
                1 if body.monthly_audit_enabled else 0,
                now,
            ),
        )
    sync_company_schedules(company_id)
    return {"updated": True, "scheduled_jobs": get_scheduled_jobs_info()}


@app.post("/api/companies/{company_id}/audits/monthly")
async def trigger_monthly_audit(company_id: int):
    return await run_monthly_audit_job(company_id, trigger="manual")


@app.get("/api/companies/{company_id}/audits")
async def list_audits(company_id: int):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_reports WHERE company_id=? ORDER BY id DESC LIMIT 20",
            (company_id,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["report"] = parse_json_field(d.pop("report_json", "{}"), {})
        out.append(d)
    return out


@app.get("/api/companies/{company_id}/job-logs")
async def list_job_logs(company_id: int):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM job_logs WHERE company_id=? ORDER BY id DESC LIMIT 30",
            (company_id,),
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------- Frontend Serving ----------------

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
async def serve_index():
    index = FRONTEND_DIR / "index.html"
    if not index.exists():
        return HTMLResponse("<h1>Signal Stack API running. Frontend not found.</h1>")
    return FileResponse(index)
