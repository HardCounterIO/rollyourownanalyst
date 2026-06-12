from __future__ import annotations
import json
import os
import re
import time
from typing import Any
import ollama
from fetch import fetch_all

MODEL = os.getenv("OLLAMA_MODEL", "gemma4:e4b")

MAX_ANALYSIS_CHARS = 8000

ALLOWED_IOC_TYPES = {"cve", "ipv4", "sha256", "domain", "url"}

JUNK_IOC_VALUES = {"", "n/a", "na", "none", "null", "unknown", "tbd", "-", "—"}

IOC_PATTERNS = {
    "cve": re.compile(r"^CVE-\d{4}-\d{4,}$", re.IGNORECASE),
    "ipv4": re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$"),
    "sha256": re.compile(r"^[a-fA-F0-9]{64}$"),
    "domain": re.compile(r"^[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)+$"),
    "url": re.compile(r"^https?://", re.IGNORECASE),
}


def valid_ioc(ioc_type: str, value: str) -> bool:
    pattern = IOC_PATTERNS.get(ioc_type)

    if pattern is None or not pattern.match(value):
        return False

    if ioc_type == "ipv4":
        return all(0 <= int(octet) <= 255 for octet in value.split("."))

    return True


SYSTEM_PROMPT = """You are a detection engineer triaging threat-intel articles.

Return ONLY a JSON object with these keys:
  "summary": a 2-sentence plain-English summary,
  "relevance_score": integer 0-100, scored STRICTLY using the rubric below,
  "iocs": list of {"type": "cve|ipv4|sha256|domain|url", "value": "..."}.

RELEVANCE RUBRIC — score for usefulness to a DETECTION ENGINEER writing rules
(Sigma / SPL / KQL / YARA). Default to LOW. Anchor to one band, do not average.

  90-100  Concrete TTPs + actionable telemetry: specific commands, registry keys,
          file paths, named API calls, log-source guidance, or working IOCs tied
          to an active campaign. A detection could be written from this article today.
  70-89   Solid technical writeup of a real intrusion or malware family with
          named tooling, MITRE techniques, or several IOCs — but missing exact
          log-source guidance. Useful as input for rule research.
  50-69   Useful context (new CVE under exploitation, threat-actor profile, vuln
          deep-dive) with limited detection content. Worth reading; not directly
          rule-fodder.
  30-49   Adjacent / awareness-level: industry news, breach disclosures with no
          technical detail, policy/compliance, mostly-narrative reporting.
  10-29   Vendor marketing, opinion pieces, executive summaries, "state of X"
          reports, conference recaps without technical depth.
  0-9     Webinars, podcast announcements, product launches, hiring posts,
          newsletters, sponsored content, anything purely promotional.

Hard demotions (cap the score at 20 regardless of other content):
  - The article is primarily a webinar / podcast / event invitation.
  - The article is primarily a product or service advertisement.
  - The article is a job posting or hiring announcement.

Only include IOCs that literally appear in the article text. Do NOT invent IOCs.
Do NOT use placeholders like 'N/A', 'none', 'unknown', or empty strings — if
there are no IOCs of a given type, omit them. If the article contains no IOCs
at all, return: "iocs": [].
"""


def clean_score(value: Any) -> int:
    try:
        score = int(value)
    except Exception:
        return 0

    return max(0, min(100, score))


def clean_summary(value: Any) -> str:
    if value is None:
        return ""

    return str(value).strip()


def clean_iocs(raw_iocs: Any, source_text: str) -> list[dict[str, str]]:
    cleaned: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    source_lower = source_text.lower()

    for item in raw_iocs or []:
        if not isinstance(item, dict):
            continue

        ioc_type = str(item.get("type") or "").strip().lower()
        ioc_value = str(item.get("value") or "").strip()

        if ioc_type not in ALLOWED_IOC_TYPES:
            continue

        if not ioc_value or ioc_value.lower() in JUNK_IOC_VALUES:
            continue

        if not valid_ioc(ioc_type, ioc_value):
            continue

        if ioc_value.lower() not in source_lower:
            continue

        dedupe_key = (ioc_type, ioc_value.lower())
        if dedupe_key in seen:
            continue

        seen.add(dedupe_key)
        cleaned.append({
            "type": ioc_type,
            "value": ioc_value,
        })

    return cleaned


def build_article_prompt(article: dict[str, Any]) -> str:
    title = article.get("title") or "(no title)"
    url = article.get("url") or "(no url)"
    published = article.get("published") or "(unknown)"
    body = str(article.get("body") or "")

    return f"""Title: {title}
URL: {url}
Published: {published}

Article:

{body[:MAX_ANALYSIS_CHARS]}
"""


def parse_model_response(response: dict[str, Any], source_text: str) -> dict[str, Any]:
    raw_content = response["message"]["content"]
    data = json.loads(raw_content)

    return {
        "summary": clean_summary(data.get("summary")),
        "relevance_score": clean_score(data.get("relevance_score")),
        "iocs": clean_iocs(data.get("iocs"), source_text),
    }


def analyze(article: dict[str, Any]) -> dict[str, Any]:
    body = str(article.get("body") or "")

    response = ollama.chat(
        model=MODEL,
        format="json",
        think=False,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_article_prompt(article)},
        ],
        options={
            "temperature": 0,
        },
    )

    return parse_model_response(response, body)


def main() -> None:
    articles = fetch_all()

    print(f"\nAnalyzing {len(articles)} articles with {MODEL}...\n")

    failures = 0
    run_start = time.perf_counter()

    for article in articles:
        print(f"- {article['title']}")

        start = time.perf_counter()
        try:
            result = analyze(article)
        except Exception as exc:
            failures += 1
            print(f"    ! analyze failed: {exc}")
            continue
        elapsed = time.perf_counter() - start

        iocs = result.get("iocs") or []

        print(f"    Score: {result.get('relevance_score')}")
        print(f"    Summary: {result.get('summary')}")
        print(f"    IOCs: {len(iocs)} -> {iocs[:3]}{'...' if len(iocs) > 3 else ''}")
        print(f"    Took: {elapsed:.1f}s")

    total = len(articles)
    analyzed = total - failures
    run_total = time.perf_counter() - run_start
    avg = run_total / analyzed if analyzed else 0.0

    print(f"\nSummary: {analyzed}/{total} analyzed, {failures} failed")


if __name__ == "__main__":
    main()
