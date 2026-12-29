"""Initial company research, dynamic competitor discovery, Signal Stack generation, and context reassessment."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any
from urllib.parse import quote_plus, urlparse

from .crawler import ddg_search, fetch_webpage, normalize_url
from .db import get_db, parse_json_field, utc_now
from .llm import generate_json

logger = logging.getLogger("signal_stack.research")


async def run_initial_research(company_id: int) -> dict[str, Any]:
    """Crawl company website + public search and synthesize verified facts vs assumptions."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone()
        if not row:
            raise ValueError("Company not found")
        company = dict(row)

    website = normalize_url(company["website"])
    name = company["name"]

    # 1. Fetch homepage
    home = await fetch_webpage(website, respect_robots=True)
    crawled_pages: list[dict[str, Any]] = []
    if home.get("ok"):
        crawled_pages.append(
            {
                "url": home.get("final_url", website),
                "title": home.get("title", ""),
                "meta_description": home.get("meta_description", ""),
                "headings": home.get("headings", [])[:12],
                "excerpt": home.get("text", "")[:2500],
            }
        )
        # Pick up to 3 high-value subpages (about, pricing, services, products, blog)
        keywords = ("about", "pricing", "product", "service", "solution", "platform", "blog", "feature")
        sub_urls = [
            u for u in home.get("internal_links", [])
            if any(k in urlparse(u).path.lower() for k in keywords) and u.rstrip("/") != website.rstrip("/")
        ][:3]
        if sub_urls:
            sub_results = await asyncio.gather(*[fetch_webpage(u, respect_robots=True) for u in sub_urls])
            for sp in sub_results:
                if sp.get("ok"):
                    crawled_pages.append(
                        {
                            "url": sp.get("final_url", ""),
                            "title": sp.get("title", ""),
                            "headings": sp.get("headings", [])[:8],
                            "excerpt": sp.get("text", "")[:1400],
                        }
                    )

    # 2. Public web searches for context, reviews, and positioning
    s1, s2 = await asyncio.gather(
        ddg_search(f'"{name}" company products services business model', max_results=6),
        ddg_search(f'"{name}" reviews OR competitors OR funding OR news', max_results=6),
    )
    search_evidence = s1 + s2

    prompt = f"""You are a senior strategy analyst researching a company for an executive intelligence system.
Company Name: {name}
Website: {website}

CRAWLED WEBSITE DATA:
{json.dumps(crawled_pages, ensure_ascii=False)[:7500]}

PUBLIC WEB SEARCH RESULTS:
{json.dumps(search_evidence, ensure_ascii=False)[:4500]}

TASK:
Produce a structured JSON research brief that STRICTLY distinguishes:
1. "verified_facts": ONLY facts directly supported by the crawled website or public search results above, each citing the exact source_url and short evidence_snippet.
2. "assumptions": Reasonable inferences or gaps that are NOT directly confirmed and should be validated during the founder interview.

Return JSON with this exact structure:
{{
  "industry": "string",
  "sub_industry": "string",
  "geography": "string (primary markets)",
  "company_summary": "2-3 sentence factual overview",
  "products_services": ["list of products/services observed"],
  "target_customer_segments": ["list of segments"],
  "positioning": "how the company positions itself",
  "business_model": "likely revenue model (note if inferred)",
  "verified_facts": [
    {{"fact": "...", "source_url": "...", "evidence_snippet": "..."}}
  ],
  "assumptions": [
    {{"assumption": "...", "rationale": "...", "verify_in_interview": "..."}}
  ]
}}
"""
    research = await generate_json(prompt, system="Never fabricate facts or URLs. Only cite URLs present in the input.")
    now = utc_now()

    profile = {
        "company_name": name,
        "website": website,
        "industry": research.get("industry", ""),
        "sub_industry": research.get("sub_industry", ""),
        "geography": research.get("geography", ""),
        "summary": research.get("company_summary", ""),
        "products_services": research.get("products_services", []),
        "target_customer_segments": research.get("target_customer_segments", []),
        "positioning": research.get("positioning", ""),
        "business_model": research.get("business_model", ""),
        "growth_priorities": [],
        "key_customer_problems": [],
        "differentiators": [],
        "key_risks_and_watchouts": [],
        "decision_priorities": [],
        "internal_data_sources_note": "",
        "founder_context_notes": "",
    }
    research["crawled_pages"] = [{"url": p["url"], "title": p["title"]} for p in crawled_pages]
    research["search_evidence_count"] = len(search_evidence)

    with get_db() as conn:
        conn.execute(
            """UPDATE companies SET industry=?, status='researched', initial_research_json=?,
               profile_json=?, updated_at=? WHERE id=?""",
            (
                research.get("industry", ""),
                json.dumps(research, ensure_ascii=False),
                json.dumps(profile, ensure_ascii=False),
                now,
                company_id,
            ),
        )

    return {"research": research, "profile": profile}


async def discover_and_build_signal_stack(company_id: int) -> dict[str, Any]:
    """Dynamically discover 5-10 competitors and 20+ justified sources across all 4 categories."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone()
        if not row:
            raise ValueError("Company not found")
        company = dict(row)
        iq_rows = conn.execute(
            "SELECT topic, question_text, answer_text FROM interview_questions WHERE company_id=? AND answer_text IS NOT NULL AND is_skipped=0 ORDER BY question_number",
            (company_id,),
        ).fetchall()

    profile = parse_json_field(company["profile_json"], {})
    name = company["name"]
    industry = profile.get("industry") or company.get("industry") or ""
    sub_industry = profile.get("sub_industry", "")
    geo = profile.get("geography", "")
    products = ", ".join(profile.get("products_services", [])[:5])
    interview_ctx = [dict(r) for r in iq_rows]

    # Live web discovery for competitors, customer communities, and market/regulatory sources
    q_comp1 = f'"{name}" competitors OR alternatives {industry}'
    q_comp2 = f"top {sub_industry or industry} platforms companies {geo}"
    q_cust = f"{sub_industry or industry} customer complaints OR problems reddit OR forum OR reviews {geo}"
    q_mkt = f"{sub_industry or industry} news regulation policy trends 2025 2026 {geo}"

    r_comp1, r_comp2, r_cust, r_mkt = await asyncio.gather(
        ddg_search(q_comp1, max_results=8),
        ddg_search(q_comp2, max_results=8),
        ddg_search(q_cust, max_results=6),
        ddg_search(q_mkt, max_results=6, news=True),
    )

    prompt = f"""You are designing a bespoke Signal Stack (intelligence monitoring architecture) for a company.
COMPANY PROFILE:
{json.dumps(profile, ensure_ascii=False)}

FOUNDER INTERVIEW ANSWERS:
{json.dumps(interview_ctx, ensure_ascii=False)[:4500]}

LIVE COMPETITOR DISCOVERY RESULTS:
{json.dumps(r_comp1 + r_comp2, ensure_ascii=False)[:4500]}

LIVE CUSTOMER DISCUSSION DISCOVERY:
{json.dumps(r_cust, ensure_ascii=False)[:2500]}

LIVE MARKET / REGULATORY DISCOVERY:
{json.dumps(r_mkt, ensure_ascii=False)[:2500]}

REQUIREMENTS:
1. Identify 6 to 8 real, specific competitors or substitutes grounded in the business and discovery results (NEVER invent fake companies). Include their real official homepage URLs.
2. Propose a rich, high-signal set of intelligence sources (aim for 22-26 total sources) across:
   - "customers" (6-7 sources): Where customers discuss the PROBLEMS this company solves (complaints, unmet needs, alternatives, reviews). Focus on customer problems rather than only company mentions.
   - "competitors" (8-10 sources): Official websites/blogs/pricing pages of the discovered competitors + targeted news/launch monitoring for top competitors.
   - "market" (6-8 sources): Regulatory bodies, official policy feeds, trade publications, industry news RSS/queries that materially impact this company.
3. For each source, pick the best supported `source_type`:
   - "webpage": An official public webpage (competitor homepage/blog/pricing, official regulator page, industry portal). Must be a real, accessible URL.
   - "rss": A real public RSS/Atom feed URL (ONLY if you are confident it is a valid RSS URL).
   - "google_news_rss": Google News RSS search URL formatted EXACTLY as:
     https://news.google.com/rss/search?q=<URL_ENCODED_QUERY>&hl=en&gl=US&ceid=US:en
     (use gl=IN&ceid=IN:en if India-focused). Great for competitor news, regulatory shifts, and market moves!
   - "web_search": A targeted public search query formatted EXACTLY as:
     search://web?q=<URL_ENCODED_QUERY>  or  search://news?q=<URL_ENCODED_QUERY>
     Great for customer problem discussions (e.g. site:reddit.com or reviews/complaints/forums) without violating site scraping blocks!
   - "hn_api": Hacker News Algolia API formatted as:
     https://hn.algolia.com/api/v1/search_by_date?query=<URL_ENCODED_QUERY>&tags=story&hitsPerPage=6
     (use when relevant to tech, SaaS, startups, education, fintech, etc.)
   - "stackexchange_api": StackExchange API formatted as:
     https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=creation&q=<URL_ENCODED_QUERY>&site=<SITE>&pagesize=6
     (valid sites: academia, stackoverflow, money, startups, softwareengineering, workplace)
4. Every source MUST have:
   - specific `reason_for_inclusion` (why it matters for THIS company)
   - `specificity_note` (what exact signal we watch for)
   - `credibility_score` (40-95 integer reflecting source reliability)

Return JSON:
{{
  "competitors": [
    {{
      "name": "...",
      "website": "https://...",
      "category": "direct|indirect|substitute",
      "description": "...",
      "why_it_matters": "...",
      "discovery_evidence": "..."
    }}
  ],
  "sources": [
    {{
      "category": "customers|competitors|market",
      "competitor_name": "optional exact competitor name if category is competitors",
      "name": "Short descriptive source name",
      "url": "...",
      "source_type": "webpage|rss|google_news_rss|web_search|hn_api|stackexchange_api",
      "reason_for_inclusion": "...",
      "specificity_note": "...",
      "credibility_score": 75
    }}
  ]
}}
"""
    data = await generate_json(prompt, system="Produce specific, real, non-generic sources tailored strictly to this company.")
    now = utc_now()

    competitors_out = data.get("competitors", [])[:10]
    sources_out = data.get("sources", [])

    # Probe competitor homepages for embedded RSS feeds (best-effort, fast)
    comp_map: dict[str, int] = {}
    with get_db() as conn:
        for comp in competitors_out:
            cname = (comp.get("name") or "").strip()
            if not cname:
                continue
            existing = conn.execute(
                "SELECT id FROM competitors WHERE company_id=? AND lower(name)=lower(?)",
                (company_id, cname),
            ).fetchone()
            if existing:
                comp_map[cname.lower()] = existing["id"]
                continue
            cur = conn.execute(
                """INSERT INTO competitors
                   (company_id, name, website, category, description, why_it_matters, discovery_evidence, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    company_id,
                    cname,
                    normalize_url(comp.get("website", "")),
                    comp.get("category", "direct"),
                    comp.get("description", ""),
                    comp.get("why_it_matters", ""),
                    comp.get("discovery_evidence", ""),
                    now,
                ),
            )
            comp_map[cname.lower()] = cur.lastrowid

        added_sources = 0
        for src in sources_out:
            cat = src.get("category", "market")
            if cat not in ("customers", "competitors", "market"):
                cat = "market"
            surl = (src.get("url") or "").strip()
            stype = src.get("source_type", "web_search")
            if stype not in ("webpage", "rss", "google_news_rss", "web_search", "hn_api", "stackexchange_api"):
                stype = "web_search"
            if not surl:
                continue
            if stype == "web_search" and not surl.startswith("search://"):
                surl = f"search://web?q={quote_plus(surl)}"
            elif stype != "web_search":
                surl = normalize_url(surl)

            comp_id = None
            if src.get("competitor_name"):
                comp_id = comp_map.get(src["competitor_name"].strip().lower())

            try:
                conn.execute(
                    """INSERT OR IGNORE INTO sources
                       (company_id, category, competitor_id, name, url, source_type, reason_for_inclusion,
                        specificity_note, credibility_score, status, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'approved', ?, ?)""",
                    (
                        company_id,
                        cat,
                        comp_id,
                        (src.get("name") or surl)[:140],
                        surl,
                        stype,
                        src.get("reason_for_inclusion", "Relevant intelligence source"),
                        src.get("specificity_note", ""),
                        max(30, min(98, int(src.get("credibility_score", 70)))),
                        now,
                        now,
                    ),
                )
                added_sources += 1
            except Exception as exc:
                logger.warning("Skipping source %s: %s", surl, exc)

        # Ensure an Internal Intelligence intake channel source exists
        conn.execute(
            """INSERT OR IGNORE INTO sources
               (company_id, category, name, url, source_type, reason_for_inclusion,
                specificity_note, credibility_score, status, health_status, created_at, updated_at)
               VALUES (?, 'internal', 'Internal Documents & CRM Uploads', 'internal://uploads', 'internal_upload',
                       'Captures first-party customer objections, lost-deal reasons, support tickets, and sales call insights not visible publicly.',
                       'Supports CSV, Excel (.xlsx), PDF, and plain text uploads.', 92, 'approved', 'healthy', ?, ?)""",
            (company_id, now, now),
        )

        # Ensure company status is active
        conn.execute("UPDATE companies SET status='active', updated_at=? WHERE id=?", (now, company_id))

        total_sources = conn.execute("SELECT COUNT(*) FROM sources WHERE company_id=?", (company_id,)).fetchone()[0]
        total_comps = conn.execute("SELECT COUNT(*) FROM competitors WHERE company_id=?", (company_id,)).fetchone()[0]

    return {
        "competitors_added": len(comp_map),
        "total_competitors": total_comps,
        "sources_added": added_sources,
        "total_sources": total_sources,
    }


async def reassess_signal_stack_on_context_change(company_id: int, change_summary: str = "") -> dict[str, Any]:
    """Re-evaluate existing sources against updated company profile, flag low-relevance sources, and recommend new ones."""
    with get_db() as conn:
        company = dict(conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone())
        sources = [
            dict(r)
            for r in conn.execute(
                "SELECT id, category, name, url, source_type, reason_for_inclusion, status, relevance_score FROM sources WHERE company_id=? AND source_type != 'internal_upload'",
                (company_id,),
            ).fetchall()
        ]
        competitors = [
            dict(r)
            for r in conn.execute("SELECT id, name, category, why_it_matters FROM competitors WHERE company_id=?", (company_id,)).fetchall()
        ]

    profile = parse_json_field(company["profile_json"], {})
    prompt = f"""A company has updated its business context / strategic priorities. Reassess its Signal Stack.

UPDATED COMPANY PROFILE:
{json.dumps(profile, ensure_ascii=False)}

CHANGE SUMMARY PROVIDED BY FOUNDER:
{change_summary or "Profile updated by founder."}

CURRENT SOURCES:
{json.dumps(sources, ensure_ascii=False)[:6500]}

CURRENT COMPETITORS:
{json.dumps(competitors, ensure_ascii=False)[:2000]}

TASK:
1. Evaluate each existing source's relevance (0-100) to the UPDATED business context.
2. Identify sources that are now declining in relevance or no longer useful (`sources_to_archive_or_flag`).
3. Recommend 3-6 NEW sources tailored to the new strategic direction (`recommended_new_sources`), using valid `source_type` values (`webpage`, `rss`, `google_news_rss`, `web_search`, `hn_api`, `stackexchange_api`).
4. Clearly explain what changed in the Signal Stack and why.

Return JSON:
{{
  "what_changed_explanation": "Clear executive explanation of how the strategy shift changes monitoring priorities.",
  "source_reassessments": [
    {{"source_id": 1, "new_relevance_score": 85, "action": "keep|flag_low_relevance|archive", "reason": "..."}}
  ],
  "recommended_new_sources": [
    {{
      "category": "customers|competitors|market",
      "name": "...",
      "url": "...",
      "source_type": "google_news_rss|web_search|webpage|rss|hn_api|stackexchange_api",
      "reason_for_inclusion": "...",
      "specificity_note": "...",
      "credibility_score": 75
    }}
  ]
}}
"""
    result = await generate_json(prompt, system="Be rigorous and concrete. Only flag sources that genuinely lose relevance under the new context.")
    now = utc_now()

    flagged_count = 0
    archived_count = 0
    added_pending = 0

    with get_db() as conn:
        for item in result.get("source_reassessments", []):
            sid = item.get("source_id")
            if not sid:
                continue
            score = max(0, min(100, int(item.get("new_relevance_score", 70))))
            action = item.get("action", "keep")
            if action == "archive":
                conn.execute(
                    "UPDATE sources SET relevance_score=?, status='archived', updated_at=? WHERE id=? AND company_id=?",
                    (score, now, sid, company_id),
                )
                archived_count += 1
            elif action == "flag_low_relevance":
                conn.execute(
                    "UPDATE sources SET relevance_score=?, status='flagged', updated_at=? WHERE id=? AND company_id=?",
                    (score, now, sid, company_id),
                )
                flagged_count += 1
            else:
                conn.execute(
                    "UPDATE sources SET relevance_score=?, updated_at=? WHERE id=? AND company_id=?",
                    (score, now, sid, company_id),
                )

        for nsrc in result.get("recommended_new_sources", []):
            surl = (nsrc.get("url") or "").strip()
            stype = nsrc.get("source_type", "web_search")
            if not surl:
                continue
            if stype == "web_search" and not surl.startswith("search://"):
                surl = f"search://web?q={quote_plus(surl)}"
            elif stype != "web_search":
                surl = normalize_url(surl)
            cur = conn.execute(
                """INSERT OR IGNORE INTO sources
                   (company_id, category, name, url, source_type, reason_for_inclusion,
                    specificity_note, credibility_score, status, relevance_score, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 90, ?, ?)""",
                (
                    company_id,
                    nsrc.get("category", "market") if nsrc.get("category") in ("customers", "competitors", "market") else "market",
                    (nsrc.get("name") or surl)[:140],
                    surl,
                    stype if stype in ("webpage", "rss", "google_news_rss", "web_search", "hn_api", "stackexchange_api") else "web_search",
                    nsrc.get("reason_for_inclusion", "Recommended after context shift"),
                    nsrc.get("specificity_note", ""),
                    max(30, min(98, int(nsrc.get("credibility_score", 75)))),
                    now,
                    now,
                ),
            )
            if cur.rowcount > 0:
                added_pending += 1

        report_payload = {
            "change_summary": change_summary,
            "what_changed_explanation": result.get("what_changed_explanation", ""),
            "flagged_count": flagged_count,
            "archived_count": archived_count,
            "new_pending_sources_count": added_pending,
            "source_reassessments": result.get("source_reassessments", []),
            "recommended_new_sources": result.get("recommended_new_sources", []),
        }
        conn.execute(
            """INSERT INTO audit_reports (company_id, audit_type, summary, report_json, trigger_source, created_at)
               VALUES (?, 'context_reassessment', ?, ?, 'context_change', ?)""",
            (
                company_id,
                result.get("what_changed_explanation", "Signal Stack reassessed after business context update."),
                json.dumps(report_payload, ensure_ascii=False),
                now,
            ),
        )

    return report_payload
