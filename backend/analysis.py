"""Intelligence analysis, transparent multi-dimensional ranking, and internal document ingestion."""
from __future__ import annotations

import csv
import io
import json
import logging
from datetime import datetime, timezone
from typing import Any

import openpyxl
from pypdf import PdfReader

from .crawler import compute_hash
from .db import get_db, parse_json_field, utc_now
from .llm import generate_json

logger = logging.getLogger("signal_stack.analysis")


def compute_recency_score(published_at: str | None, discovered_at: str) -> int:
    ref = published_at or discovered_at
    try:
        dt = datetime.fromisoformat(ref.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400.0)
        if age_days <= 2:
            return 95
        if age_days <= 7:
            return 85
        if age_days <= 14:
            return 72
        if age_days <= 30:
            return 58
        if age_days <= 90:
            return 40
        return 25
    except Exception:
        return 55


def compute_composite_rank(
    strategic_relevance: int,
    business_impact: int,
    urgency_score: int,
    source_reliability: int,
    recency_score: int,
    novelty_score: int,
) -> float:
    """Transparent weighted ranking formula keeping reliability, evidence, and relevance distinct."""
    score = (
        0.28 * strategic_relevance
        + 0.24 * business_impact
        + 0.16 * urgency_score
        + 0.14 * source_reliability
        + 0.10 * recency_score
        + 0.08 * novelty_score
    )
    return round(max(0.0, min(100.0, score)), 1)


async def analyze_pending_items(company_id: int, limit: int = 30) -> dict[str, Any]:
    """Analyze unanalyzed intelligence items for a company in batches."""
    with get_db() as conn:
        comp_row = conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone()
        if not comp_row:
            raise ValueError("Company not found")
        company = dict(comp_row)
        rows = conn.execute(
            """SELECT i.*, s.name AS source_name, s.credibility_score AS base_credibility, c.name AS competitor_name
               FROM intelligence_items i
               LEFT JOIN sources s ON s.id = i.source_id
               LEFT JOIN competitors c ON c.id = i.competitor_id
               WHERE i.company_id=? AND i.is_analyzed=0
               ORDER BY i.discovered_at DESC LIMIT ?""",
            (company_id, limit),
        ).fetchall()
        items = [dict(r) for r in rows]

    if not items:
        return {"analyzed": 0}

    profile = parse_json_field(company["profile_json"], {})
    analyzed_count = 0
    batch_size = 6

    for start in range(0, len(items), batch_size):
        batch = items[start : start + batch_size]
        payload = [
            {
                "id": it["id"],
                "category": it["category"],
                "source_name": it.get("source_name") or "Direct Source",
                "competitor_name": it.get("competitor_name"),
                "title": it["title"],
                "url": it["url"],
                "published_at": it["published_at"],
                "snippet": it["raw_snippet"][:750],
            }
            for it in batch
        ]

        prompt = f"""You are a Chief of Staff / Competitive Intelligence Analyst evaluating newly crawled developments for a founder.

COMPANY INTELLIGENCE PROFILE:
{json.dumps(profile, ensure_ascii=False)[:3500]}

RAW CRAWLED ITEMS TO ANALYZE:
{json.dumps(payload, ensure_ascii=False)}

CRITICAL RULES:
- STRICTLY separate `verified_facts` (only what the snippet/title actually states) from `strategic_interpretation` (your analytical inference of implications).
- NEVER invent facts, numbers, dates, or quotes not present in the snippet.
- Maintain SEPARATE scores (0-100):
  - `evidence_strength`: How concrete/primary is the evidence? (90=official announcement/primary doc, 70=credible news/direct user quote, 45=brief snippet/unverified mention)
  - `strategic_relevance`: How directly relevant is this to THIS company's specific products, segments, and priorities?
  - `business_impact`: Potential revenue, churn, positioning, or compliance impact.
  - `urgency_score`: How soon leadership should react (90=this week, 60=this month, 30=watch).
  - `novelty_score`: How new/non-obvious is this signal?
- `verification_status`: one of "verified_primary", "corroborated", "single_source", "unverified".

Return JSON:
{{
  "analyses": [
    {{
      "id": 123,
      "what_happened": "Concise 1-2 sentence factual summary",
      "verified_facts": "Strictly what is confirmed in the source snippet",
      "strategic_interpretation": "What this means strategically for the company (clearly framed as analysis)",
      "why_it_matters": "Specific link to the company's business lines, customers, or priorities",
      "business_area": "Acquisition|Product|Pricing|Compliance|Partnerships|Retention|Operations|Strategy",
      "sentiment_or_type": "opportunity|threat|neutral",
      "urgency": "critical|high|medium|low",
      "recommended_action": "Concrete, non-generic action the company should consider",
      "verification_status": "verified_primary|corroborated|single_source|unverified",
      "evidence_strength": 70,
      "strategic_relevance": 75,
      "business_impact": 68,
      "urgency_score": 60,
      "novelty_score": 65,
      "ranking_explanation": "1 sentence explaining why this signal received its priority rank"
    }}
  ]
}}
"""
        try:
            res = await generate_json(prompt, system="Never fabricate facts. Distinguish evidence from strategic interpretation.")
            by_id = {int(a["id"]): a for a in res.get("analyses", []) if a.get("id") is not None}
        except Exception as exc:
            logger.error("Batch analysis failed: %s", exc)
            continue

        with get_db() as conn:
            for it in batch:
                a = by_id.get(it["id"])
                if not a:
                    continue
                src_rel = int(it.get("base_credibility") or it.get("source_reliability") or 65)
                ev_str = max(10, min(100, int(a.get("evidence_strength", 60))))
                strat_rel = max(0, min(100, int(a.get("strategic_relevance", 55))))
                impact = max(0, min(100, int(a.get("business_impact", 50))))
                urg_score = max(0, min(100, int(a.get("urgency_score", 50))))
                nov_score = max(0, min(100, int(a.get("novelty_score", 55))))
                rec_score = compute_recency_score(it.get("published_at"), it["discovered_at"])
                comp_rank = compute_composite_rank(strat_rel, impact, urg_score, src_rel, rec_score, nov_score)

                vstatus = a.get("verification_status", "single_source")
                if vstatus not in ("verified_primary", "corroborated", "single_source", "internal_record", "unverified"):
                    vstatus = "single_source"
                stype = a.get("sentiment_or_type", "neutral")
                if stype not in ("opportunity", "threat", "neutral"):
                    stype = "neutral"
                urg = a.get("urgency", "medium")
                if urg not in ("critical", "high", "medium", "low"):
                    urg = "medium"

                conn.execute(
                    """UPDATE intelligence_items SET
                       what_happened=?, verified_facts=?, strategic_interpretation=?, why_it_matters=?,
                       business_area=?, sentiment_or_type=?, urgency=?, recommended_action=?,
                       verification_status=?, source_reliability=?, evidence_strength=?,
                       strategic_relevance=?, business_impact=?, urgency_score=?, recency_score=?,
                       novelty_score=?, composite_rank_score=?, ranking_explanation=?, is_analyzed=1
                       WHERE id=?""",
                    (
                        a.get("what_happened", it["title"]),
                        a.get("verified_facts", it["raw_snippet"][:300]),
                        a.get("strategic_interpretation", ""),
                        a.get("why_it_matters", ""),
                        a.get("business_area", "Strategy"),
                        stype,
                        urg,
                        a.get("recommended_action", ""),
                        vstatus,
                        src_rel,
                        ev_str,
                        strat_rel,
                        impact,
                        urg_score,
                        rec_score,
                        nov_score,
                        comp_rank,
                        a.get("ranking_explanation", ""),
                        it["id"],
                    ),
                )
                analyzed_count += 1

    return {"analyzed": analyzed_count}


def extract_uploaded_file_text(filename: str, content: bytes) -> tuple[str, str, int]:
    """Extract text from CSV, Excel (.xlsx), PDF, or plain text upload."""
    lower = filename.lower()
    if lower.endswith(".csv"):
        text = content.decode("utf-8", errors="replace")
        reader = list(csv.reader(io.StringIO(text)))
        lines = [" | ".join(row) for row in reader[:200]]
        return "csv", "\n".join(lines)[:16000], len(reader)

    if lower.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        lines: list[str] = []
        row_count = 0
        for sheet in wb.sheetnames[:3]:
            ws = wb[sheet]
            lines.append(f"=== Sheet: {sheet} ===")
            for row in ws.iter_rows(values_only=True):
                row_count += 1
                if row_count <= 200:
                    vals = [str(v) if v is not None else "" for v in row]
                    if any(vals):
                        lines.append(" | ".join(vals))
        return "xlsx", "\n".join(lines)[:16000], row_count

    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content))
        pages = []
        for idx, page in enumerate(reader.pages[:25]):
            pages.append(f"--- Page {idx + 1} ---\n{page.extract_text() or ''}")
        return "pdf", "\n".join(pages)[:16000], len(reader.pages)

    # Plain text / markdown
    text = content.decode("utf-8", errors="replace")
    return "txt", text[:16000], len(text.splitlines())


async def process_internal_upload(company_id: int, filename: str, content: bytes) -> dict[str, Any]:
    """Parse an internal file (CSV/XLSX/PDF/TXT), extract structured business intelligence, and store signals."""
    ftype, extracted_text, count = extract_uploaded_file_text(filename, content)

    with get_db() as conn:
        company = dict(conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone())
        int_src = conn.execute(
            "SELECT id FROM sources WHERE company_id=? AND category='internal' LIMIT 1",
            (company_id,),
        ).fetchone()
        source_id = int_src["id"] if int_src else None

    profile = parse_json_field(company["profile_json"], {})

    prompt = f"""Analyze this internal company document (CRM export, customer feedback, sales transcript, or support log) for executive intelligence.

COMPANY PROFILE:
{json.dumps(profile, ensure_ascii=False)[:2500]}

FILENAME: {filename} ({ftype}, {count} rows/pages)
CONTENT:
{extracted_text[:10000]}

Extract concrete, evidence-backed internal intelligence signals (objections, lost-deal reasons, product requests, sales patterns, emerging operational/churn risks).
Never fabricate quotes or statistics not present in the document.

Return JSON:
{{
  "summary": "2-3 sentence executive summary of the uploaded internal data",
  "recurring_objections": ["..."],
  "lost_deal_reasons": ["..."],
  "product_requests": ["..."],
  "sales_patterns": ["..."],
  "emerging_risks": ["..."],
  "signals": [
    {{
      "title": "Short signal title",
      "what_happened": "Factual summary from the document",
      "verified_facts": "Direct quote or count from the uploaded file",
      "strategic_interpretation": "Business implication",
      "why_it_matters": "Impact on revenue/retention/product",
      "business_area": "Sales|Product|Retention|Operations|Pricing",
      "sentiment_or_type": "opportunity|threat|neutral",
      "urgency": "critical|high|medium|low",
      "recommended_action": "Concrete action",
      "strategic_relevance": 85,
      "business_impact": 80,
      "urgency_score": 75
    }}
  ]
}}
"""
    insights = await generate_json(prompt, system="Only report findings grounded in the uploaded internal text.")
    now = utc_now()

    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO internal_uploads
               (company_id, filename, file_type, row_or_page_count, extracted_summary, insights_json, uploaded_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                company_id,
                filename,
                ftype,
                count,
                insights.get("summary", ""),
                json.dumps(insights, ensure_ascii=False),
                now,
            ),
        )
        upload_id = cur.lastrowid

        created = 0
        for idx, sig in enumerate(insights.get("signals", [])[:6]):
            chash = compute_hash(f"internal|{upload_id}|{idx}|{sig.get('title', '')}")
            strat_rel = max(0, min(100, int(sig.get("strategic_relevance", 82))))
            impact = max(0, min(100, int(sig.get("business_impact", 78))))
            urg_s = max(0, min(100, int(sig.get("urgency_score", 72))))
            comp_rank = compute_composite_rank(strat_rel, impact, urg_s, 92, 95, 80)
            conn.execute(
                """INSERT OR IGNORE INTO intelligence_items
                   (company_id, source_id, category, title, url, content_hash, published_at, discovered_at,
                    raw_snippet, what_happened, verified_facts, strategic_interpretation, why_it_matters,
                    business_area, sentiment_or_type, urgency, recommended_action, verification_status,
                    source_reliability, evidence_strength, strategic_relevance, business_impact,
                    urgency_score, recency_score, novelty_score, composite_rank_score, ranking_explanation, is_analyzed)
                   VALUES (?, ?, 'internal', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'internal_record',
                           92, 90, ?, ?, ?, 95, 80, ?, 'High-priority first-party internal company record.', 1)""",
                (
                    company_id,
                    source_id,
                    sig.get("title", f"Internal Insight from {filename}")[:260],
                    f"internal://upload/{upload_id}/{filename}",
                    chash,
                    now,
                    now,
                    sig.get("verified_facts", "")[:1000],
                    sig.get("what_happened", ""),
                    sig.get("verified_facts", ""),
                    sig.get("strategic_interpretation", ""),
                    sig.get("why_it_matters", ""),
                    sig.get("business_area", "Sales"),
                    sig.get("sentiment_or_type", "neutral") if sig.get("sentiment_or_type") in ("opportunity", "threat", "neutral") else "neutral",
                    sig.get("urgency", "high") if sig.get("urgency") in ("critical", "high", "medium", "low") else "high",
                    sig.get("recommended_action", ""),
                    strat_rel,
                    impact,
                    urg_s,
                    comp_rank,
                ),
            )
            created += 1

        if source_id:
            conn.execute(
                "UPDATE sources SET items_collected=items_collected+?, last_checked_at=?, health_status='healthy', updated_at=? WHERE id=?",
                (created, now, now, source_id),
            )

    return {"upload_id": upload_id, "filename": filename, "file_type": ftype, "signals_created": created, "insights": insights}
