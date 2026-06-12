from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "intel.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  url TEXT UNIQUE NOT NULL,
  title TEXT,
  published_at TEXT,
  body TEXT,
  fetched_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS analyses (
  article_id INTEGER PRIMARY KEY REFERENCES articles(id) ON DELETE CASCADE,
  summary TEXT,
  relevance_score INTEGER,
  model TEXT,
  analyzed_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS iocs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  article_id INTEGER REFERENCES articles(id) ON DELETE CASCADE,
  type TEXT,
  value TEXT,
  defanged TEXT,
  UNIQUE(article_id, type, value)
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL lets the Streamlit dashboard read while pipeline.py is in the middle of writing
    # Without it, the dashboard blocks every time the LLM is analyzing
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    return conn


def connect_readonly() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn


def defang_value(value: str, ioc_type: str) -> str:
    """Return a safe display version of an IOC."""
    if ioc_type == "url":
        return (
            value.replace("https://", "hxxps://", 1)
            .replace("http://", "hxxp://", 1)
            .replace(".", "[.]")
        )

    if ioc_type in {"ipv4", "domain"}:
        return value.replace(".", "[.]")

    return value


def insert_article_if_new(conn: sqlite3.Connection, article: dict[str, Any]) -> int | None:
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO articles (url, title, published_at, body)
        VALUES (?, ?, ?, ?)
        """,
        (
            article["url"],
            article.get("title"),
            article.get("published"),
            article.get("body"),
        ),
    )

    if cur.rowcount == 0:
        return None

    return cur.lastrowid


def save_analysis(
    conn: sqlite3.Connection,
    article_id: int,
    summary: str,
    score: int,
    model: str,
) -> None:
    conn.execute(
        """
        INSERT INTO analyses (article_id, summary, relevance_score, model)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(article_id) DO UPDATE SET
          summary = excluded.summary,
          relevance_score = excluded.relevance_score,
          model = excluded.model,
          analyzed_at = CURRENT_TIMESTAMP
        """,
        (article_id, summary, score, model),
    )


def save_iocs(conn: sqlite3.Connection, article_id: int, iocs: list[dict[str, Any]]) -> None:
    rows = []

    for ioc in iocs:
        ioc_type = str(ioc.get("type") or "").strip().lower()
        ioc_value = str(ioc.get("value") or "").strip()

        if not ioc_type or not ioc_value:
            continue

        defanged = ioc.get("defanged") or defang_value(ioc_value, ioc_type)

        rows.append((article_id, ioc_type, ioc_value, defanged))

    if not rows:
        return

    conn.executemany(
        """
        INSERT OR IGNORE INTO iocs (article_id, type, value, defanged)
        VALUES (?, ?, ?, ?)
        """,
        rows,
    )
