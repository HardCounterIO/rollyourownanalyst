from __future__ import annotations
import html
from collections import defaultdict
from typing import Any
import streamlit as st
from db import DB_PATH, connect_readonly

IOC_COLORS = {
    "cve": "#d97706",
    "sha256": "#7c3aed",
    "ipv4": "#dc2626",
    "domain": "#0891b2",
    "url": "#0891b2",
}


@st.cache_data(ttl=5)
def load_articles(min_score: int, search: str) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        return []

    search = search.strip()
    conn = connect_readonly()

    try:
        q = """
            SELECT a.id, a.title, a.url, a.published_at, a.body,
                   an.summary, an.relevance_score, an.model, an.analyzed_at
            FROM articles a
            JOIN analyses an ON an.article_id = a.id
            WHERE an.relevance_score >= ?
        """

        params: list[int | str] = [min_score]

        if search:
            pattern = f"%{search}%"
            q += """
                AND (
                    a.title LIKE ?
                    OR a.url LIKE ?
                    OR a.body LIKE ?
                    OR an.summary LIKE ?
                    OR EXISTS (
                        SELECT 1
                        FROM iocs io
                        WHERE io.article_id = a.id
                          AND (
                              io.type LIKE ?
                              OR io.value LIKE ?
                              OR io.defanged LIKE ?
                          )
                    )
                )
            """
            params.extend([pattern] * 7)

        q += """
            ORDER BY an.relevance_score DESC, a.fetched_at DESC
        """

        article_rows = conn.execute(q, params).fetchall()

        article_ids = [row["id"] for row in article_rows]
        placeholders = ",".join("?" for _ in article_ids)

        ioc_rows = conn.execute(
            f"""
            SELECT article_id, type, defanged
            FROM iocs
            WHERE article_id IN ({placeholders})
            ORDER BY type, defanged
            """,
            article_ids,
        ).fetchall() if article_ids else []

        iocs_by_article: dict[int, list[dict[str, str]]] = defaultdict(list)

        for row in ioc_rows:
            iocs_by_article[row["article_id"]].append(
                {
                    "type": row["type"],
                    "defanged": row["defanged"],
                }
            )

        return [
            {
                **dict(row),
                "iocs": iocs_by_article[row["id"]],
            }
            for row in article_rows
        ]

    finally:
        conn.close()


def ioc_chip(kind: str, value: str) -> str:
    safe_kind = html.escape(kind)
    safe_value = html.escape(value)
    color = IOC_COLORS.get(kind, "#475569")

    return (
        f'<span style="background:{color};color:white;padding:2px 8px;'
        f'border-radius:10px;font-size:0.78rem;margin:2px;display:inline-block;'
        f'font-family:monospace;">{safe_kind}: {safe_value}</span>'
    )


st.set_page_config(page_title="Local Intel", layout="wide")
st.title("Local AI Intel Pipeline")

if not DB_PATH.exists():
    st.warning(
        f"No `intel.db` found at `{DB_PATH}`.\n\n"
        f"Run:\n```\npython pipeline.py\n```\nthen reload this page."
    )
    st.stop()

with st.sidebar:
    st.header("Filters")
    min_score = st.slider("Minimum relevance score", 0, 100, 0, step=5)
    search = st.text_input("Search title / URL / summary / body / IOCs")

articles = load_articles(min_score, search)

st.caption(f"{len(articles)} article(s) matching filters")

for article in articles:
    score = article["relevance_score"] or 0
    title = article["title"] or "(no title)"

    with st.expander(f"[{score:3d}] {title}", expanded=False):
        st.markdown(f"**Source:** [{article['url']}]({article['url']})")

        if article.get("published_at"):
            st.caption(
                f"Published: {article['published_at']}  ·  "
                f"Model: {article['model']}  ·  "
                f"Analyzed: {article['analyzed_at']}"
            )
        else:
            st.caption(
                f"Model: {article['model']}  ·  "
                f"Analyzed: {article['analyzed_at']}"
            )

        st.markdown(f"**Summary:** {article['summary']}")

        if article["iocs"]:
            st.markdown("**IOCs**")
            chips = "".join(
                ioc_chip(ioc["type"], ioc["defanged"])
                for ioc in article["iocs"]
            )
            st.markdown(chips, unsafe_allow_html=True)

        with st.popover("Show article body"):
            body = article.get("body") or ""

            for para in body[:4000].split("\n"):
                para = para.strip()

                if para:
                    st.markdown(para)
