-- Signal Stack: Company Intelligence & Executive Briefing Engine
-- SQLite Schema (WAL mode enabled at runtime)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    website TEXT NOT NULL,
    industry TEXT DEFAULT '',
    status TEXT DEFAULT 'setup', -- setup | researched | interviewed | active
    initial_research_json TEXT DEFAULT '{}', -- verified_facts, assumptions, summary, crawled_pages
    profile_json TEXT DEFAULT '{}', -- structured company intelligence profile (editable)
    context_version INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    question_number INTEGER NOT NULL,
    topic TEXT NOT NULL,
    question_text TEXT NOT NULL,
    rationale TEXT DEFAULT '',
    answer_text TEXT,
    is_skipped INTEGER DEFAULT 0,
    is_followup INTEGER DEFAULT 0,
    parent_question_id INTEGER,
    answered_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS competitors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    website TEXT DEFAULT '',
    category TEXT DEFAULT 'direct', -- direct | indirect | substitute
    description TEXT DEFAULT '',
    why_it_matters TEXT DEFAULT '',
    discovery_evidence TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    category TEXT NOT NULL, -- customers | competitors | market | internal
    competitor_id INTEGER REFERENCES competitors(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    source_type TEXT NOT NULL, -- rss | webpage | hn_api | stackexchange_api | gdelt_api | google_news_rss | internal_upload
    reason_for_inclusion TEXT NOT NULL,
    specificity_note TEXT DEFAULT '',
    credibility_score INTEGER DEFAULT 70, -- 0-100 baseline source reliability
    status TEXT DEFAULT 'approved', -- approved | pending | archived | flagged
    health_status TEXT DEFAULT 'unknown', -- healthy | degraded | dead | blocked_robots | duplicate | unknown
    last_http_status INTEGER,
    last_checked_at TEXT,
    last_content_hash TEXT,
    consecutive_failures INTEGER DEFAULT 0,
    relevance_score INTEGER DEFAULT 80, -- 0-100 updated on context reassessment / audit
    items_collected INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(company_id, url)
);

CREATE TABLE IF NOT EXISTS crawl_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    run_type TEXT NOT NULL, -- manual | weekly_brief | monthly_audit | single_source
    status TEXT NOT NULL, -- running | completed | partial | failed
    sources_checked INTEGER DEFAULT 0,
    sources_failed INTEGER DEFAULT 0,
    items_discovered INTEGER DEFAULT 0,
    duplicates_skipped INTEGER DEFAULT 0,
    signals_created INTEGER DEFAULT 0,
    error_log TEXT DEFAULT '',
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS intelligence_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    competitor_id INTEGER REFERENCES competitors(id) ON DELETE SET NULL,
    category TEXT NOT NULL, -- customers | competitors | market | internal
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    published_at TEXT,
    discovered_at TEXT NOT NULL,
    raw_snippet TEXT NOT NULL,
    -- Analysis fields (separating verified facts from strategic interpretation)
    what_happened TEXT DEFAULT '',
    verified_facts TEXT DEFAULT '',
    strategic_interpretation TEXT DEFAULT '',
    why_it_matters TEXT DEFAULT '',
    business_area TEXT DEFAULT '',
    sentiment_or_type TEXT DEFAULT 'neutral', -- opportunity | threat | neutral
    urgency TEXT DEFAULT 'medium', -- critical | high | medium | low
    recommended_action TEXT DEFAULT '',
    verification_status TEXT DEFAULT 'unverified', -- verified_primary | corroborated | single_source | internal_record | unverified
    -- Separate ranking measures (0-100 each)
    source_reliability INTEGER DEFAULT 60,
    evidence_strength INTEGER DEFAULT 60,
    strategic_relevance INTEGER DEFAULT 60,
    business_impact INTEGER DEFAULT 50,
    urgency_score INTEGER DEFAULT 50,
    recency_score INTEGER DEFAULT 50,
    novelty_score INTEGER DEFAULT 50,
    composite_rank_score REAL DEFAULT 50.0,
    ranking_explanation TEXT DEFAULT '',
    is_analyzed INTEGER DEFAULT 0,
    UNIQUE(company_id, content_hash)
);

CREATE TABLE IF NOT EXISTS internal_uploads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL, -- csv | xlsx | pdf | txt
    row_or_page_count INTEGER DEFAULT 0,
    extracted_summary TEXT DEFAULT '',
    insights_json TEXT DEFAULT '{}', -- objections, lost_deals, product_requests, sales_patterns, risks
    uploaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS briefs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    period_start TEXT,
    period_end TEXT,
    brief_json TEXT NOT NULL, -- structured 10-section report
    markdown_content TEXT NOT NULL,
    signals_included INTEGER DEFAULT 0,
    generation_trigger TEXT DEFAULT 'manual', -- manual | scheduled_weekly
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS brief_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    brief_id INTEGER NOT NULL REFERENCES briefs(id) ON DELETE CASCADE,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    action_text TEXT NOT NULL,
    reason TEXT DEFAULT '',
    suggested_owner TEXT DEFAULT 'Founder',
    priority TEXT DEFAULT 'P1',
    status TEXT DEFAULT 'open', -- open | in_progress | done | dismissed
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    audit_type TEXT DEFAULT 'monthly_health', -- monthly_health | context_reassessment
    summary TEXT NOT NULL,
    report_json TEXT NOT NULL,
    trigger_source TEXT DEFAULT 'manual', -- manual | scheduled_monthly | context_change
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS company_settings (
    company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE,
    briefing_day TEXT DEFAULT 'mon', -- mon..sun
    briefing_time TEXT DEFAULT '07:00', -- HH:MM
    timezone TEXT DEFAULT 'UTC',
    monitoring_frequency TEXT DEFAULT 'daily', -- hourly | daily | weekly
    source_refresh_frequency TEXT DEFAULT 'weekly',
    monthly_audit_day INTEGER DEFAULT 1,
    weekly_job_enabled INTEGER DEFAULT 1,
    monthly_audit_enabled INTEGER DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS job_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER REFERENCES companies(id) ON DELETE CASCADE,
    job_name TEXT NOT NULL, -- weekly_brief | monthly_audit
    status TEXT NOT NULL, -- success | failed | running
    message TEXT DEFAULT '',
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_sources_company ON sources(company_id, category, status);
CREATE INDEX IF NOT EXISTS idx_items_company ON intelligence_items(company_id, category, composite_rank_score DESC);
CREATE INDEX IF NOT EXISTS idx_briefs_company ON briefs(company_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_job_logs_company ON job_logs(company_id, started_at DESC);
