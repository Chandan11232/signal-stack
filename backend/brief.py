"""Monday Morning Intelligence Brief generator with strict evidence traceability and 10 required sections."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from .db import get_db, parse_json_field, utc_now
from .llm import generate_json

logger = logging.getLogger("signal_stack.brief")


def _render_markdown(company_name: str, period_str: str, brief: dict[str, Any], appendix: list[dict[str, Any]]) -> str:
    lines: list[str] = [
        f"# Monday Morning Intelligence Brief — {company_name}",
        f"**Reporting Period:** {period_str}  |  **Generated:** {utc_now()}",
        "",
        "---",
        "## 1. Executive Summary",
    ]
    exec_items = brief.get("executive_summary", [])
    if not exec_items:
        lines.append("_No high-priority verified developments occurred during this period._")
    else:
        for idx, item in enumerate(exec_items[:5], 1):
            lines.append(
                f"{idx}. **{item.get('headline', '')}** [{item.get('category', '').upper()} | {item.get('urgency', 'medium').upper()}] — "
                f"{item.get('summary', '')} *(Implication: {item.get('implication', '')})*"
            )

    def _section_block(num: int, title: str, data: dict[str, Any] | list[Any]) -> None:
        lines.append("")
        lines.append(f"## {num}. {title}")
        if isinstance(data, dict):
            if data.get("no_meaningful_developments"):
                lines.append(f"_{data.get('status_note', 'No meaningful verified developments occurred in this category during this period.')}_")
                return
            if data.get("overview"):
                lines.append(data["overview"])
                lines.append("")
            for it in data.get("developments", []):
                src_link = f" ([Source]({it['source_url']}))" if it.get("source_url") else ""
                lines.append(f"- **{it.get('title', '')}**{src_link}")
                if it.get("verified_evidence"):
                    lines.append(f"  - *Verified Evidence:* {it['verified_evidence']}")
                if it.get("strategic_implication"):
                    lines.append(f"  - *Strategic Interpretation:* {it['strategic_implication']}")
                if it.get("why_it_matters"):
                    lines.append(f"  - *Why It Matters:* {it['why_it_matters']}")

    _section_block(2, "Customer Signals", brief.get("customer_signals", {}))
    _section_block(3, "Competitor Intelligence", brief.get("competitor_intelligence", {}))
    _section_block(4, "Market Intelligence", brief.get("market_intelligence", {}))
    _section_block(5, "Internal Business Intelligence", brief.get("internal_intelligence", {}))

    lines.append("")
    lines.append("## 6. Opportunities Identified")
    opps = brief.get("opportunities", [])
    if not opps:
        lines.append("_No verified actionable opportunities identified in the current window._")
    else:
        for idx, op in enumerate(opps, 1):
            lines.append(f"### {idx}. {op.get('title', '')} (`Priority: {op.get('priority', 'P1')}`)")
            lines.append(f"- **Evidence:** {op.get('evidence', '')}")
            lines.append(f"- **Business Impact:** {op.get('impact', '')}")
            lines.append(f"- **Recommended Next Step:** {op.get('next_step', '')}")

    lines.append("")
    lines.append("## 7. Risks & Threats")
    risks = brief.get("risks_and_threats", [])
    if not risks:
        lines.append("_No material verified risks or threats detected in the current window._")
    else:
        for rk in risks:
            lines.append(
                f"- **{rk.get('title', '')}** (`Urgency: {rk.get('urgency', 'medium').upper()}` | `Impact: {rk.get('impact', '')}`): "
                f"{rk.get('description', '')} *(Evidence: {rk.get('evidence', '')})*"
            )

    lines.append("")
    lines.append("## 8. Recommended Actions for This Week")
    actions = brief.get("recommended_actions", [])
    if not actions:
        lines.append("_No urgent actions required this week._")
    else:
        lines.append("| Priority | Action | Reason | Suggested Owner |")
        lines.append("|---|---|---|---|")
        for act in actions:
            lines.append(
                f"| {act.get('priority', 'P1')} | {act.get('action', '')} | {act.get('reason', '')} | {act.get('suggested_owner', 'Founder')} |"
            )

    lines.append("")
    lines.append("## 9. What We Should Watch")
    watches = brief.get("what_to_watch", [])
    if not watches:
        lines.append("_No early-stage watch items flagged._")
    else:
        for w in watches:
            lines.append(f"- **{w.get('topic', '')}**: {w.get('why_watch', '')} *(Trigger to act: {w.get('trigger', '')})*")

    lines.append("")
    lines.append("## 10. Source Appendix")
    lines.append("| # | Source | Category | Published | Discovered | Verification | Reliability / Evidence / Relevance | Direct Link |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for idx, src in enumerate(appendix, 1):
        pub = (src.get("published_at") or "N/A")[:10]
        disc = (src.get("discovered_at") or "")[:10]
        scores = f"{src['source_reliability']} / {src['evidence_strength']} / {src['strategic_relevance']}"
        link_md = f"[Link]({src['url']})" if src["url"].startswith("http") else f"`{src['url']}`"
        lines.append(
            f"| {idx} | {src['source_name']} | {src['category']} | {pub} | {disc} | {src['verification_status']} | {scores} | {link_md} |"
        )
        lines.append(f"  > **Snippet:** {src['evidence_snippet'][:220]}")

    return "\n".join(lines)


async def generate_monday_brief(company_id: int, trigger: str = "manual") -> dict[str, Any]:
    """Generate a full 10-section executive Monday Morning Brief strictly grounded in crawled signals."""
    with get_db() as conn:
        company = dict(conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone())
        rows = conn.execute(
            """SELECT i.*, s.name AS source_name, c.name AS competitor_name
               FROM intelligence_items i
               LEFT JOIN sources s ON s.id = i.source_id
               LEFT JOIN competitors c ON c.id = i.competitor_id
               WHERE i.company_id=? AND i.is_analyzed=1
               ORDER BY i.composite_rank_score DESC, i.discovered_at DESC
               LIMIT 45""",
            (company_id,),
        ).fetchall()
        signals = [dict(r) for r in rows]

    profile = parse_json_field(company["profile_json"], {})
    now_dt = datetime.now(timezone.utc)
    period_end = now_dt.strftime("%Y-%m-%d")
    period_start = (now_dt - timedelta(days=7)).strftime("%Y-%m-%d")

    by_cat: dict[str, list[dict[str, Any]]] = {"customers": [], "competitors": [], "market": [], "internal": []}
    for s in signals:
        by_cat.setdefault(s["category"], []).append(s)

    compact_signals = [
        {
            "id": s["id"],
            "category": s["category"],
            "source_name": s.get("source_name") or "Direct Source",
            "competitor_name": s.get("competitor_name"),
            "title": s["title"],
            "url": s["url"],
            "published_at": s["published_at"],
            "what_happened": s["what_happened"],
            "verified_facts": s["verified_facts"],
            "strategic_interpretation": s["strategic_interpretation"],
            "why_it_matters": s["why_it_matters"],
            "sentiment_or_type": s["sentiment_or_type"],
            "urgency": s["urgency"],
            "recommended_action": s["recommended_action"],
            "verification_status": s["verification_status"],
            "scores": {
                "rank": s["composite_rank_score"],
                "source_reliability": s["source_reliability"],
                "evidence_strength": s["evidence_strength"],
                "strategic_relevance": s["strategic_relevance"],
            },
        }
        for s in signals[:32]
    ]

    prompt = f"""You are the Chief Intelligence Officer writing a CEO-grade **Monday Morning Intelligence Brief** for {company['name']}.

COMPANY INTELLIGENCE PROFILE:
{json.dumps(profile, ensure_ascii=False)[:3000]}

AVAILABLE VERIFIED SIGNALS BY CATEGORY COUNTS:
customers={len(by_cat['customers'])}, competitors={len(by_cat['competitors'])}, market={len(by_cat['market'])}, internal={len(by_cat['internal'])}

TOP RANKED SIGNALS (ALL FACTS & URLS MUST COME STRICTLY FROM THIS LIST):
{json.dumps(compact_signals, ensure_ascii=False)[:14000]}

STRICT INTEGRITY RULES:
1. NEVER invent, fabricate, or embellish developments, numbers, or URLs.
2. If a category has 0 signals (e.g., internal=0), you MUST set `"no_meaningful_developments": true` and explain explicitly in `status_note` that no data was collected/uploaded for that category in this period.
3. Clearly separate `verified_evidence` (what the source shows) from `strategic_implication` (what it means for {company['name']}).
4. Prioritize decision-relevant intelligence, NOT generic news summaries.
5. In `opportunities`, provide at least 3 concrete, actionable opportunities grounded in the signals above (or fewer ONLY if fewer than 3 signals exist, noting the limitation).
6. In `recommended_actions`, provide 4-6 crisp, prioritized actions for THIS WEEK with a clear reason and suggested owner (e.g., Founder/CEO, Head of Product, Growth Lead, Admissions/Ops Lead).

Return JSON with this exact schema:
{{
  "executive_summary": [
    {{"headline": "...", "category": "customers|competitors|market|internal", "urgency": "critical|high|medium|low", "summary": "...", "implication": "...", "source_url": "..."}}
  ],
  "customer_signals": {{
    "no_meaningful_developments": false,
    "status_note": "",
    "overview": "2-3 sentence synthesis of customer pain points, unmet needs, and sentiment",
    "developments": [
      {{"title": "...", "verified_evidence": "...", "strategic_implication": "...", "why_it_matters": "...", "source_url": "..."}}
    ]
  }},
  "competitor_intelligence": {{
    "no_meaningful_developments": false,
    "status_note": "",
    "overview": "...",
    "developments": [
      {{"title": "...", "competitor": "...", "verified_evidence": "...", "strategic_implication": "...", "why_it_matters": "...", "source_url": "..."}}
    ]
  }},
  "market_intelligence": {{
    "no_meaningful_developments": false,
    "status_note": "",
    "overview": "...",
    "developments": [
      {{"title": "...", "verified_evidence": "...", "strategic_implication": "...", "why_it_matters": "...", "source_url": "..."}}
    ]
  }},
  "internal_intelligence": {{
    "no_meaningful_developments": false,
    "status_note": "",
    "overview": "...",
    "developments": [
      {{"title": "...", "verified_evidence": "...", "strategic_implication": "...", "why_it_matters": "...", "source_url": "..."}}
    ]
  }},
  "opportunities": [
    {{"title": "...", "evidence": "...", "impact": "...", "next_step": "...", "priority": "P0|P1|P2"}}
  ],
  "risks_and_threats": [
    {{"title": "...", "description": "...", "evidence": "...", "impact": "...", "urgency": "critical|high|medium|low"}}
  ],
  "recommended_actions": [
    {{"priority": "P0|P1|P2", "action": "...", "reason": "...", "suggested_owner": "..."}}
  ],
  "what_to_watch": [
    {{"topic": "...", "why_watch": "...", "trigger": "..."}}
  ]
}}
"""
    brief_data = await generate_json(
        prompt,
        system="Write like a sharp McKinsey/founder chief of staff. Ground every single claim in provided signals. Never fabricate developments.",
    )

    # Deterministically build the Source Appendix from real DB records (zero hallucinated URLs)
    appendix = [
        {
            "signal_id": s["id"],
            "source_name": s.get("source_name") or "Direct Source",
            "category": s["category"],
            "title": s["title"],
            "url": s["url"],
            "published_at": s["published_at"],
            "discovered_at": s["discovered_at"],
            "evidence_snippet": s["raw_snippet"][:320],
            "verification_status": s["verification_status"],
            "source_reliability": s["source_reliability"],
            "evidence_strength": s["evidence_strength"],
            "strategic_relevance": s["strategic_relevance"],
            "composite_rank_score": s["composite_rank_score"],
        }
        for s in signals[:32]
    ]
    brief_data["source_appendix"] = appendix

    period_str = f"{period_start} to {period_end}"
    md = _render_markdown(company["name"], period_str, brief_data, appendix)
    now = utc_now()
    title = f"Monday Morning Brief — {company['name']} ({period_end})"

    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO briefs
               (company_id, title, period_start, period_end, brief_json, markdown_content,
                signals_included, generation_trigger, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                company_id,
                title,
                period_start,
                period_end,
                json.dumps(brief_data, ensure_ascii=False),
                md,
                len(appendix),
                trigger,
                now,
            ),
        )
        brief_id = cur.lastrowid

        for act in brief_data.get("recommended_actions", [])[:10]:
            conn.execute(
                """INSERT INTO brief_actions
                   (brief_id, company_id, action_text, reason, suggested_owner, priority, status, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, 'open', ?)""",
                (
                    brief_id,
                    company_id,
                    act.get("action", ""),
                    act.get("reason", ""),
                    act.get("suggested_owner", "Founder"),
                    act.get("priority", "P1"),
                    now,
                ),
            )

    return {
        "id": brief_id,
        "title": title,
        "period_start": period_start,
        "period_end": period_end,
        "signals_included": len(appendix),
        "brief": brief_data,
        "markdown": md,
        "created_at": now,
    }
