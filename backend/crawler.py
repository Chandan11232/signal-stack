"""Respectful public web, RSS, and API crawler with robots.txt compliance, rate limiting, and deduplication."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import feedparser
import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS

from .db import get_db, utc_now

logger = logging.getLogger("signal_stack.crawler")

USER_AGENT = "SignalStackBot/1.0 (+https://github.com/signal-stack; respectful public intelligence monitor)"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

_robots_cache: dict[str, tuple[float, RobotFileParser | None]] = {}
_domain_last_hit: dict[str, float] = {}
MIN_DOMAIN_DELAY_SEC = 1.0


def compute_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8", errors="ignore")).hexdigest()[:32]


def normalize_url(url: str) -> str:
    url = url.strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://", "search://")):
        url = "https://" + url
    return url


def _parse_date(val: Any) -> str | None:
    if not val:
        return None
    if isinstance(val, str):
        val = val.strip()
        try:
            dt = parsedate_to_datetime(val)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
        except Exception:
            pass
        for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(val[:25], fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
            except Exception:
                continue
    return None


async def _rate_limit(url: str) -> None:
    host = urlparse(url).netloc.lower()
    if not host:
        return
    now = time.monotonic()
    last = _domain_last_hit.get(host, 0.0)
    wait = MIN_DOMAIN_DELAY_SEC - (now - last)
    if wait > 0:
        await asyncio.sleep(wait)
    _domain_last_hit[host] = time.monotonic()


async def check_robots_allowed(url: str, client: httpx.AsyncClient) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return True
    origin = f"{parsed.scheme}://{parsed.netloc}"
    now = time.monotonic()
    cached = _robots_cache.get(origin)
    if cached and (now - cached[0]) < 3600:
        rp = cached[1]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    robots_url = f"{origin}/robots.txt"
    rp = RobotFileParser()
    try:
        resp = await client.get(robots_url, timeout=8.0, follow_redirects=True)
        if resp.status_code == 200 and "user-agent" in resp.text.lower():
            rp.parse(resp.text.splitlines())
            _robots_cache[origin] = (now, rp)
            return rp.can_fetch(USER_AGENT, url)
        _robots_cache[origin] = (now, None)
        return True
    except Exception:
        _robots_cache[origin] = (now, None)
        return True


def extract_clean_text(html: str, base_url: str = "") -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    meta_desc = ""
    meta = soup.find("meta", attrs={"name": re.compile(r"description", re.I)})
    if meta and meta.get("content"):
        meta_desc = str(meta.get("content")).strip()

    rss_links: list[str] = []
    for link in soup.find_all("link", rel=re.compile(r"alternate", re.I)):
        ltype = (link.get("type") or "").lower()
        href = link.get("href")
        if href and ("rss" in ltype or "atom" in ltype or "xml" in ltype):
            rss_links.append(urljoin(base_url, str(href)))

    internal_links: list[str] = []
    base_host = urlparse(base_url).netloc.lower()
    for a in soup.find_all("a", href=True):
        full = urljoin(base_url, str(a["href"])).split("#")[0]
        p = urlparse(full)
        if p.scheme in ("http", "https") and p.netloc.lower() == base_host:
            if full not in internal_links:
                internal_links.append(full)

    for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
        tag.decompose()

    headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"]) if h.get_text(strip=True)]
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    return {
        "title": title,
        "meta_description": meta_desc,
        "headings": headings[:25],
        "text": text[:12000],
        "rss_links": rss_links[:5],
        "internal_links": internal_links[:40],
    }


async def fetch_webpage(url: str, respect_robots: bool = True) -> dict[str, Any]:
    url = normalize_url(url)
    async with httpx.AsyncClient(headers=HEADERS, timeout=18.0, follow_redirects=True) as client:
        if respect_robots and not await check_robots_allowed(url, client):
            return {"ok": False, "status_code": 403, "health": "blocked_robots", "error": "Disallowed by robots.txt"}
        await _rate_limit(url)
        try:
            resp = await client.get(url)
            if resp.status_code >= 400:
                health = "dead" if resp.status_code in (404, 410) else "degraded"
                return {"ok": False, "status_code": resp.status_code, "health": health, "error": f"HTTP {resp.status_code}"}
            parsed = extract_clean_text(resp.text, str(resp.url))
            parsed["ok"] = True
            parsed["status_code"] = resp.status_code
            parsed["final_url"] = str(resp.url)
            parsed["health"] = "healthy"
            parsed["content_hash"] = compute_hash(parsed["title"] + "|" + parsed["text"][:3000])
            return parsed
        except Exception as exc:
            return {"ok": False, "status_code": 0, "health": "degraded", "error": str(exc)[:200]}


def ddg_search_sync(query: str, max_results: int = 8, news: bool = False) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    try:
        ddgs = DDGS()
        if news:
            raw = ddgs.news(query, max_results=max_results)
        else:
            raw = ddgs.text(query, max_results=max_results)
        for r in raw or []:
            url = r.get("url") or r.get("href") or ""
            title = r.get("title") or ""
            body = r.get("body") or r.get("snippet") or ""
            date = r.get("date")
            if url and title:
                results.append(
                    {
                        "title": title.strip(),
                        "url": url.strip(),
                        "snippet": body.strip()[:800],
                        "published_at": _parse_date(date),
                    }
                )
    except Exception as exc:
        logger.warning("DDG search failed for %r: %s", query, exc)
    return results


async def ddg_search(query: str, max_results: int = 8, news: bool = False) -> list[dict[str, Any]]:
    return await asyncio.to_thread(ddg_search_sync, query, max_results, news)


async def fetch_source_items(source: dict[str, Any]) -> dict[str, Any]:
    """Fetch new candidate items from a single configured source."""
    stype = source["source_type"]
    url = source["url"]
    items: list[dict[str, Any]] = []

    if stype == "internal_upload":
        return {"ok": True, "status_code": 200, "health": "healthy", "items": [], "content_hash": None}

    if stype == "web_search":
        # Format: search://web?q=... or search://news?q=...
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        query = (qs.get("q") or [source["name"]])[0]
        is_news = parsed.netloc == "news"
        results = await ddg_search(query, max_results=6, news=is_news)
        if not results and is_news:
            results = await ddg_search(query, max_results=6, news=False)
        for r in results:
            items.append(
                {
                    "title": r["title"],
                    "url": r["url"],
                    "snippet": r["snippet"] or r["title"],
                    "published_at": r.get("published_at"),
                }
            )
        return {
            "ok": True,
            "status_code": 200,
            "health": "healthy" if items else "degraded",
            "items": items,
            "content_hash": compute_hash("|".join(i["url"] for i in items)),
        }

    if stype in ("rss", "google_news_rss"):
        async with httpx.AsyncClient(headers=HEADERS, timeout=18.0, follow_redirects=True) as client:
            if stype == "rss" and not await check_robots_allowed(url, client):
                return {"ok": False, "status_code": 403, "health": "blocked_robots", "error": "Disallowed by robots.txt", "items": []}
            await _rate_limit(url)
            try:
                resp = await client.get(url)
                if resp.status_code >= 400:
                    health = "dead" if resp.status_code in (404, 410) else "degraded"
                    return {"ok": False, "status_code": resp.status_code, "health": health, "error": f"HTTP {resp.status_code}", "items": []}
                feed = feedparser.parse(resp.text)
                for entry in (feed.entries or [])[:8]:
                    title = (entry.get("title") or "").strip()
                    link = (entry.get("link") or "").strip()
                    summary = entry.get("summary") or entry.get("description") or ""
                    clean_summary = re.sub(r"<[^>]+>", " ", summary)
                    clean_summary = re.sub(r"\s+", " ", clean_summary).strip()[:900]
                    pub = _parse_date(entry.get("published") or entry.get("updated"))
                    if title and link:
                        items.append(
                            {
                                "title": title,
                                "url": link,
                                "snippet": clean_summary or title,
                                "published_at": pub,
                            }
                        )
                return {
                    "ok": True,
                    "status_code": resp.status_code,
                    "health": "healthy" if items else "degraded",
                    "items": items,
                    "content_hash": compute_hash("|".join(i["url"] for i in items)),
                }
            except Exception as exc:
                return {"ok": False, "status_code": 0, "health": "degraded", "error": str(exc)[:200], "items": []}

    if stype == "hn_api":
        async with httpx.AsyncClient(headers=HEADERS, timeout=15.0) as client:
            await _rate_limit(url)
            try:
                resp = await client.get(url)
                if resp.status_code >= 400:
                    return {"ok": False, "status_code": resp.status_code, "health": "degraded", "error": f"HTTP {resp.status_code}", "items": []}
                data = resp.json()
                for hit in (data.get("hits") or [])[:6]:
                    title = hit.get("title") or hit.get("story_title") or ""
                    obj_id = hit.get("objectID")
                    link = hit.get("url") or f"https://news.ycombinator.com/item?id={obj_id}"
                    snippet = hit.get("story_text") or hit.get("comment_text") or f"HN discussion ({hit.get('points', 0)} pts, {hit.get('num_comments', 0)} comments): {title}"
                    snippet = re.sub(r"<[^>]+>", " ", snippet)
                    snippet = re.sub(r"\s+", " ", snippet).strip()[:900]
                    if title:
                        items.append(
                            {
                                "title": title,
                                "url": link,
                                "snippet": snippet,
                                "published_at": _parse_date(hit.get("created_at")),
                            }
                        )
                return {
                    "ok": True,
                    "status_code": resp.status_code,
                    "health": "healthy",
                    "items": items,
                    "content_hash": compute_hash("|".join(i["url"] for i in items)),
                }
            except Exception as exc:
                return {"ok": False, "status_code": 0, "health": "degraded", "error": str(exc)[:200], "items": []}

    if stype == "stackexchange_api":
        async with httpx.AsyncClient(headers=HEADERS, timeout=15.0) as client:
            await _rate_limit(url)
            try:
                resp = await client.get(url)
                if resp.status_code >= 400:
                    return {"ok": False, "status_code": resp.status_code, "health": "degraded", "error": f"HTTP {resp.status_code}", "items": []}
                data = resp.json()
                for q in (data.get("items") or [])[:6]:
                    title = q.get("title") or ""
                    link = q.get("link") or ""
                    tags = ", ".join(q.get("tags") or [])
                    ts = q.get("creation_date")
                    pub = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None
                    if title and link:
                        items.append(
                            {
                                "title": title,
                                "url": link,
                                "snippet": f"StackExchange question (tags: {tags}; answers: {q.get('answer_count', 0)}; score: {q.get('score', 0)}): {title}",
                                "published_at": pub,
                            }
                        )
                return {
                    "ok": True,
                    "status_code": resp.status_code,
                    "health": "healthy",
                    "items": items,
                    "content_hash": compute_hash("|".join(i["url"] for i in items)),
                }
            except Exception as exc:
                return {"ok": False, "status_code": 0, "health": "degraded", "error": str(exc)[:200], "items": []}

    # Default: webpage crawl with change detection
    page = await fetch_webpage(url, respect_robots=True)
    if not page.get("ok"):
        return {
            "ok": False,
            "status_code": page.get("status_code", 0),
            "health": page.get("health", "degraded"),
            "error": page.get("error", "Fetch failed"),
            "items": [],
        }

    # Check if page changed since last crawl (or first crawl)
    prev_hash = source.get("last_content_hash")
    new_hash = page.get("content_hash")
    if prev_hash and prev_hash == new_hash:
        return {"ok": True, "status_code": page["status_code"], "health": "healthy", "items": [], "content_hash": new_hash}

    title = page.get("title") or source["name"]
    headings = "; ".join(page.get("headings", [])[:6])
    snippet = f"{page.get('meta_description', '')} | Headings: {headings} | {page.get('text', '')[:650]}".strip(" |")
    items.append(
        {
            "title": f"{source['name']}: {title[:120]}",
            "url": page.get("final_url") or url,
            "snippet": snippet[:950],
            "published_at": utc_now(),
        }
    )
    return {
        "ok": True,
        "status_code": page["status_code"],
        "health": "healthy",
        "items": items,
        "content_hash": new_hash,
    }


async def run_company_crawl(company_id: int, run_type: str = "manual", source_ids: list[int] | None = None) -> dict[str, Any]:
    """Crawl approved sources for a company, deduplicate, store raw intelligence items, and log crawl run."""
    started_at = utc_now()
    with get_db() as conn:
        if source_ids:
            placeholders = ",".join("?" for _ in source_ids)
            rows = conn.execute(
                f"SELECT * FROM sources WHERE company_id=? AND id IN ({placeholders})",
                [company_id, *source_ids],
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM sources WHERE company_id=? AND status='approved' AND source_type != 'internal_upload'",
                (company_id,),
            ).fetchall()
        sources = [dict(r) for r in rows]
        cur = conn.execute(
            "INSERT INTO crawl_runs (company_id, run_type, status, started_at) VALUES (?, ?, 'running', ?)",
            (company_id, run_type, started_at),
        )
        run_id = cur.lastrowid

    checked = 0
    failed = 0
    discovered = 0
    duplicates = 0
    created_ids: list[int] = []
    errors: list[str] = []

    # Crawl in controlled batches of 4 for politeness & speed
    sem = asyncio.Semaphore(4)

    async def _crawl_one(src: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        async with sem:
            res = await fetch_source_items(src)
            return src, res

    results = await asyncio.gather(*[_crawl_one(s) for s in sources], return_exceptions=True)

    now = utc_now()
    with get_db() as conn:
        for entry in results:
            if isinstance(entry, Exception):
                failed += 1
                errors.append(str(entry)[:180])
                continue
            src, res = entry
            checked += 1
            ok = res.get("ok", False)
            health = res.get("health", "unknown")
            status_code = res.get("status_code", 0)
            new_hash = res.get("content_hash")
            if not ok:
                failed += 1
                errors.append(f"{src['name']}: {res.get('error', 'unknown error')}")
                conn.execute(
                    """UPDATE sources SET health_status=?, last_http_status=?, last_checked_at=?,
                       consecutive_failures=consecutive_failures+1, updated_at=? WHERE id=?""",
                    (health, status_code, now, now, src["id"]),
                )
                continue

            new_items_for_src = 0
            for item in res.get("items", []):
                discovered += 1
                chash = compute_hash(f"{item['url'].lower()}|{item['title'].lower()[:120]}")
                existing = conn.execute(
                    "SELECT id FROM intelligence_items WHERE company_id=? AND content_hash=?",
                    (company_id, chash),
                ).fetchone()
                if existing:
                    duplicates += 1
                    continue
                cur = conn.execute(
                    """INSERT INTO intelligence_items
                       (company_id, source_id, competitor_id, category, title, url, content_hash,
                        published_at, discovered_at, raw_snippet, source_reliability, is_analyzed)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                    (
                        company_id,
                        src["id"],
                        src.get("competitor_id"),
                        src["category"],
                        item["title"][:280],
                        item["url"],
                        chash,
                        item.get("published_at"),
                        now,
                        item["snippet"][:1200],
                        src.get("credibility_score", 65),
                    ),
                )
                created_ids.append(cur.lastrowid)
                new_items_for_src += 1

            conn.execute(
                """UPDATE sources SET health_status=?, last_http_status=?, last_checked_at=?,
                   last_content_hash=COALESCE(?, last_content_hash), consecutive_failures=0,
                   items_collected=items_collected+?, updated_at=? WHERE id=?""",
                (health, status_code, now, new_hash, new_items_for_src, now, src["id"]),
            )

        run_status = "completed" if failed == 0 else ("partial" if checked > failed else "failed")
        conn.execute(
            """UPDATE crawl_runs SET status=?, sources_checked=?, sources_failed=?,
               items_discovered=?, duplicates_skipped=?, signals_created=?, error_log=?, finished_at=?
               WHERE id=?""",
            (
                run_status,
                checked,
                failed,
                discovered,
                duplicates,
                len(created_ids),
                "\n".join(errors[:25]),
                utc_now(),
                run_id,
            ),
        )

    return {
        "run_id": run_id,
        "status": run_status,
        "sources_checked": checked,
        "sources_failed": failed,
        "items_discovered": discovered,
        "duplicates_skipped": duplicates,
        "signals_created": len(created_ids),
        "created_item_ids": created_ids,
        "errors": errors[:10],
    }
