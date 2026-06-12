from __future__ import annotations
from calendar import timegm
from datetime import datetime, timedelta, timezone
from pathlib import Path
import feedparser
import trafilatura

MAX_AGE_HOURS = 24
MAX_ARTICLES_PER_FEED = 10
MAX_BODY_CHARS = 8000

ROOT = Path(__file__).resolve().parent
FEEDS_FILE = ROOT / "feeds.txt"


def read_feed_urls() -> list[str]:
    urls: list[str] = []

    for line in FEEDS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if line and not line.startswith("#"):
            urls.append(line)

    return urls


def entry_published(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        parsed_time = entry.get(key)

        if parsed_time:
            return datetime.fromtimestamp(timegm(parsed_time), tz=timezone.utc)

    return None


def fetch_feed(url: str) -> list[dict]:
    print(f"  fetching {url}")

    parsed = feedparser.parse(url)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)

    articles: list[dict] = []

    for entry in parsed.entries:
        link = entry.get("link")
        if not link:
            continue

        published = entry_published(entry)

        if published and published < cutoff:
            continue

        articles.append({
            "title": entry.get("title", "(no title)"),
            "url": link,
            "published": published.isoformat() if published else None,
        })

        if len(articles) >= MAX_ARTICLES_PER_FEED:
            break

    return articles


def extract_body(url: str) -> str | None:
    downloaded = trafilatura.fetch_url(url)

    if not downloaded:
        return None

    return trafilatura.extract(downloaded)


def fetch_all() -> list[dict]:
    articles: list[dict] = []
    seen_urls: set[str] = set()

    try:
        feed_urls = read_feed_urls()
    except Exception as exc:
        print(f"! could not read feeds.txt: {exc}")
        return articles

    for feed_url in feed_urls:
        try:
            feed_articles = fetch_feed(feed_url)
        except Exception as exc:
            print(f"  ! feed failed for {feed_url}: {exc}")
            continue

        for meta in feed_articles:
            url = meta["url"]

            if url in seen_urls:
                continue

            seen_urls.add(url)

            try:
                body = extract_body(url)
            except Exception as exc:
                print(f"  ! article failed for {url}: {exc}")
                continue

            if not body:
                continue

            articles.append({
                **meta,
                "body": body[:MAX_BODY_CHARS],
            })

    return articles


if __name__ == "__main__":
    articles = fetch_all()

    print(f"\nGot {len(articles)} articles:\n")

    for article in articles:
        print(f"- Title: {article['title']}")
        print(f"    URL: {article['url']}")
        print(f"    Published: {article.get('published')}")
        print(f"    Body Length: {len(article['body'])} Characters")