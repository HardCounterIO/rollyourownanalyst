from __future__ import annotations
from analyze import MODEL, analyze
from db import connect, insert_article_if_new, save_analysis, save_iocs
from fetch import fetch_all


def run() -> None:
    articles = fetch_all()
    print(f"\nProcessing {len(articles)} articles with {MODEL}...\n")

    conn = connect()

    try:
        for article in articles:
            print(f"- {article['title']}")

            try:
                article_id = insert_article_if_new(conn, article)

                if article_id is None:
                    print("    (already in db, skipping)")
                    conn.rollback()
                    continue

                result = analyze(article)

                summary = result.get("summary") or ""
                score = int(result.get("relevance_score") or 0)
                iocs = result.get("iocs") or []

                save_analysis(conn, article_id, summary, score, MODEL)
                save_iocs(conn, article_id, iocs)

                conn.commit()

                print(f"    Score={score}  IOCs={len(iocs)}")

            except Exception as exc:
                conn.rollback()
                print(f"    ! failed: {exc}")
                continue

    finally:
        conn.close()

    print("\nDone. Data in intel.db")


if __name__ == "__main__":
    run()