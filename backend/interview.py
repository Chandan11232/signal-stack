"""Adaptive 10-question founder interview engine that maintains a structured Company Intelligence Profile."""
from __future__ import annotations

import json
import logging
from typing import Any

from .db import get_db, parse_json_field, utc_now
from .llm import generate_json

logger = logging.getLogger("signal_stack.interview")

TOTAL_INTERVIEW_QUESTIONS = 10


async def get_or_create_next_question(company_id: int) -> dict[str, Any]:
    """Return the current unanswered question, or dynamically generate the next adaptive question (1..10)."""
    with get_db() as conn:
        company = dict(conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone())
        existing = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM interview_questions WHERE company_id=? ORDER BY question_number ASC, id ASC",
                (company_id,),
            ).fetchall()
        ]

    # If there's an unanswered, non-skipped question, return it
    for q in existing:
        if q["answer_text"] is None and not q["is_skipped"]:
            return {"done": False, "question": q, "progress": len(existing), "total": TOTAL_INTERVIEW_QUESTIONS}

    if len(existing) >= TOTAL_INTERVIEW_QUESTIONS:
        return {"done": True, "question": None, "progress": TOTAL_INTERVIEW_QUESTIONS, "total": TOTAL_INTERVIEW_QUESTIONS}

    next_num = len(existing) + 1
    research = parse_json_field(company["initial_research_json"], {})
    profile = parse_json_field(company["profile_json"], {})

    prior_qa = [
        {
            "number": q["question_number"],
            "topic": q["topic"],
            "question": q["question_text"],
            "answer": "[SKIPPED - CONFIDENTIAL]" if q["is_skipped"] else q["answer_text"],
        }
        for q in existing
    ]

    prompt = f"""You are conducting a sharp, adaptive 10-question executive onboarding interview for Signal Stack (a company intelligence system).
You are generating Question #{next_num} of {TOTAL_INTERVIEW_QUESTIONS}.

COMPANY: {company['name']} ({company['website']})
INITIAL RESEARCH (verified facts & assumptions to probe):
{json.dumps(research, ensure_ascii=False)[:3500]}

CURRENT STRUCTURED PROFILE:
{json.dumps(profile, ensure_ascii=False)[:2000]}

PREVIOUS QUESTIONS & ANSWERS (DO NOT REPEAT ANY TOPIC OR QUESTION ALREADY ASKED):
{json.dumps(prior_qa, ensure_ascii=False)[:3500]}

CORE STRATEGIC AREAS TO COVER ACROSS THE 10 QUESTIONS (adapt phrasing deeply to {company['name']}'s specific business, products, and prior answers):
1. Primary business lines & revenue streams
2. Highest-value customer segments
3. Current customer pain points & unmet needs
4. Differentiation / why customers choose {company['name']} over alternatives
5. Key competitors or substitutes (including indirect ones)
6. Major industry, regulatory, or market shifts affecting the business
7. External developments that could materially help or hurt the business
8. Growth priorities over the next 6-12 months
9. Internal data sources (CRM, transcripts, tickets) that should shape decisions
10. Specific leadership decisions the Monday Morning Brief should help the founder make

RULES:
- Ask ONE focused, concrete, company-specific question tailored to {company['name']}.
- Reference concrete details from the initial research or the founder's previous answer when relevant (making it a genuine adaptive follow-up).
- Never repeat a previously asked topic.
- Keep the question concise (1-3 sentences) and easy for a busy founder to answer.

Return JSON:
{{
  "topic": "Short 2-4 word topic label",
  "question_text": "The tailored question for the founder",
  "rationale": "1 sentence explaining why this question matters for building the Signal Stack",
  "is_followup": true_or_false
}}
"""
    qdata = await generate_json(prompt, system="Generate a bespoke, high-signal executive interview question tailored specifically to this company.")
    now = utc_now()

    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO interview_questions
               (company_id, question_number, topic, question_text, rationale, is_followup, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                company_id,
                next_num,
                qdata.get("topic", f"Strategic Area {next_num}"),
                qdata.get("question_text", f"What are {company['name']}'s top priorities right now?"),
                qdata.get("rationale", ""),
                1 if qdata.get("is_followup") else 0,
                now,
            ),
        )
        new_q = dict(conn.execute("SELECT * FROM interview_questions WHERE id=?", (cur.lastrowid,)).fetchone())

    return {"done": False, "question": new_q, "progress": next_num, "total": TOTAL_INTERVIEW_QUESTIONS}


async def submit_interview_answer(
    company_id: int,
    question_id: int,
    answer_text: str | None = None,
    skip: bool = False,
) -> dict[str, Any]:
    """Save or update an interview answer (or skip), refresh the structured profile, and return the next question."""
    now = utc_now()
    with get_db() as conn:
        qrow = conn.execute(
            "SELECT * FROM interview_questions WHERE id=? AND company_id=?",
            (question_id, company_id),
        ).fetchone()
        if not qrow:
            raise ValueError("Interview question not found")

        if skip:
            conn.execute(
                "UPDATE interview_questions SET is_skipped=1, answer_text=NULL, answered_at=? WHERE id=?",
                (now, question_id),
            )
        else:
            conn.execute(
                "UPDATE interview_questions SET is_skipped=0, answer_text=?, answered_at=? WHERE id=?",
                ((answer_text or "").strip(), now, question_id),
            )

        all_qs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM interview_questions WHERE company_id=? ORDER BY question_number ASC",
                (company_id,),
            ).fetchall()
        ]
        company = dict(conn.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone())

    # Update structured Company Intelligence Profile from all answers so far
    answered_count = sum(1 for q in all_qs if q["answer_text"] or q["is_skipped"])
    profile = await synthesize_company_profile(company_id, company, all_qs)

    if answered_count >= TOTAL_INTERVIEW_QUESTIONS:
        with get_db() as conn:
            conn.execute(
                "UPDATE companies SET status=CASE WHEN status='active' THEN 'active' ELSE 'interviewed' END, updated_at=? WHERE id=?",
                (now, company_id),
            )
        return {"done": True, "profile": profile, "next_question": None, "answered_count": answered_count}

    nxt = await get_or_create_next_question(company_id)
    return {
        "done": nxt["done"],
        "profile": profile,
        "next_question": nxt["question"],
        "answered_count": answered_count,
    }


async def synthesize_company_profile(
    company_id: int,
    company: dict[str, Any],
    all_qs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Merge initial research and founder interview answers into the structured Company Intelligence Profile."""
    current_profile = parse_json_field(company["profile_json"], {})
    qa_pairs = [
        {"topic": q["topic"], "question": q["question_text"], "answer": q["answer_text"]}
        for q in all_qs
        if q["answer_text"] and not q["is_skipped"]
    ]
    if not qa_pairs:
        return current_profile

    prompt = f"""Update this structured Company Intelligence Profile by integrating the founder's interview answers.
Preserve factual fields from initial research unless corrected by the founder.

CURRENT PROFILE:
{json.dumps(current_profile, ensure_ascii=False)}

FOUNDER INTERVIEW ANSWERS:
{json.dumps(qa_pairs, ensure_ascii=False)[:5000]}

Return updated JSON with these exact keys:
{{
  "company_name": "{company['name']}",
  "website": "{company['website']}",
  "industry": "...",
  "sub_industry": "...",
  "geography": "...",
  "summary": "...",
  "products_services": ["..."],
  "target_customer_segments": ["..."],
  "positioning": "...",
  "business_model": "...",
  "growth_priorities": ["..."],
  "key_customer_problems": ["..."],
  "differentiators": ["..."],
  "named_competitors": ["..."],
  "key_risks_and_watchouts": ["..."],
  "decision_priorities": ["..."],
  "internal_data_sources_note": "...",
  "founder_context_notes": "..."
}}
"""
    updated = await generate_json(prompt, system="Synthesize accurately without inventing claims not stated in the profile or answers.")
    now = utc_now()
    with get_db() as conn:
        conn.execute(
            "UPDATE companies SET profile_json=?, industry=?, updated_at=? WHERE id=?",
            (json.dumps(updated, ensure_ascii=False), updated.get("industry", company.get("industry", "")), now, company_id),
        )
    return updated
