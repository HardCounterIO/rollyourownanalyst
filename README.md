<div align="center">

<img src="assets/hardcounter.png" alt="HardCounter" width="420">

# Roll Your Own Analyst

### Build a private, local AI threat intel pipeline

*A hands-on workshop presented by **HardCounter** at **ContinuumCon 2026***

<br>

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.36+-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Ollama](https://img.shields.io/badge/Ollama-local%20LLM-000000?logo=ollama&logoColor=white)](https://ollama.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](#-license)

</div>

---

## Why?

Every detection engineer drowns from the same firehose: blogs, social media, researchers, random people on GitHub dropping exploits in the middle of the day - it's everywhere. Some of it is rehashing, some of it isn't technical, and some of it is useful. It can be a mixed bag. Unless you have a lot of free time, it just isn't feasible to maintain.

That is the problem. It isn't finding the intelligence, it's being able to get useful information before you forget about the intelligence, attackers beat you to it, or 20 new articles have buried it.

This workshop walks you through building **your own analyst** — a small, fully local pipeline that reads the firehose for you and shows you what's worth your time.

By the end you'll have a tool that:

- **Pulls** the latest articles from any RSS/Atom feeds you point it at
- **Extracts** clean article text with `trafilatura`
- **Triages** every article with a **local LLM** that summarizes and scores it 0–100 for usefulness to a detection engineer
- **Extracts IOCs** (CVEs, IPs, domains, URLs, SHA-256 hashes) with a hallucination guard that drops anything not literally in the source text
- **Defangs** indicators automatically for safe display (`hxxps://evil[.]com`)
- **Stores** everything in a local SQLite database
- **Presents** it all in a clean, filterable Streamlit dashboard

---

## How It Works

![Workshop Diagram](assets/workshop_diagram.svg)

| File | Role |
|------|------|
| [`feeds.txt`](feeds.txt) | Plain-text list of feed URLs (one per line) |
| [`fetch.py`](fetch.py) | Pulls feed entries and extracts readable article bodies |
| [`analyze.py`](analyze.py) | Sends each article to a local LLM; returns summary, relevance score, and IOCs |
| [`db.py`](db.py) | SQLite schema, defanging, and read/write helpers (WAL mode) |
| [`pipeline.py`](pipeline.py) | The orchestrator — fetch → analyze → store |
| [`app.py`](app.py) | Streamlit dashboard for browsing, filtering, and searching results |

---

## Quick Start

### Prerequisites

- **Python 3.12+**
- **[Ollama](https://ollama.com/download)** installed and running locally

### 1. Pull a model

The pipeline talks to whatever model you have loaded in Ollama. Grab one:

This workshop package currently uses gemma4:e4b. If you have at least 16GB of RAM, you should be fine. If you only have 8 GB, it's suggested to use qwen3.5:4b.

```bash
ollama pull gemma4:e4b
```

> **Tip:** Point at a different model with the `OLLAMA_MODEL` environment variable:
> ```bash
> # Linux
> export OLLAMA_MODEL=qwen3.5:4b
> python pipeline.py
> ```
> ```powershell
> # Windows
> $env:OLLAMA_MODEL = "qwen3.5:4b"
> python pipeline.py
> ```

### 2. Set up the environment

```bash
# Clone and enter the project
git clone https://github.com/HardCounterIO/rollyourownanalyst.git
cd roll-your-own-analyst

# Create a virtual environment
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Run the pipeline

```bash
python pipeline.py
```

This fetches the feeds in [`feeds.txt`](feeds.txt), analyzes each article, and writes everything to `intel.db`.

### 4. Launch the dashboard

```bash
streamlit run app.py
```

Open the URL it prints (usually `http://localhost:8501`; if it's blank use `http://127.0.0.1:8501`), then filter by relevance score or search across titles, summaries, bodies, and IOCs.

---

## Docker

Prefer containers? A `Dockerfile` and `compose.yaml` are included. The compose file is pre-wired to reach an Ollama instance running on your host:

```bash
docker compose up --build
```

Then visit `http://localhost:8501` or `http://127.0.0.1:8501`.

> The container reaches your host's Ollama via `host.docker.internal:11434`. Make sure Ollama is running on the host before you start.

---

## Customizing Your Analyst

This is *your* analyst, so make it yours:

- **Feeds** — edit [`feeds.txt`](feeds.txt) to track the sources you actually care about.
- **The scoring rubric** — the system prompt in [`analyze.py`](analyze.py) defines exactly what "relevant" means. Tune the bands, change the audience (threat hunter? SOC analyst? red teamer?), or rewrite it entirely.
- **The model** — swap models via `OLLAMA_MODEL`. Bigger models score better; smaller models run faster. Use what your hardware can handle.
- **IOC types** — extend `ALLOWED_IOC_TYPES` in [`analyze.py`](analyze.py) to capture more indicator types.

---

## Tech Stack

| Layer | Tool |
|-------|------|
| Language | Python 3.12 |
| Feed parsing | [feedparser](https://github.com/kurtmckee/feedparser) |
| Article extraction | [trafilatura](https://trafilatura.readthedocs.io/) |
| Local inference | [Ollama](https://ollama.com/) |
| Storage | SQLite (WAL mode) |
| UI | [Streamlit](https://streamlit.io/) |
| Packaging | Docker + Compose |

---

## Disclaimer

This is workshop / educational code, built to be read and put together on in a single session. It is not hardened for production use. IOCs are extracted by an LLM and defanged for display, but always verify indicators against authoritative sources before acting on them.

---

## 📜 License

Released under the [MIT License](LICENSE).

<div align="center">
<br>
<sub>Presented at <b>ContinuumCon 2026</b></sub>
</div>
