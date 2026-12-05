# Rabbit Hole

A Python web crawler that finds learning resources on any topic. Type a topic, and Rabbit Hole searches the web, visits the results, follows their links one level deep, and collects each page's **title**, **URL**, **summary** and **links**.

> **Status:** in progress. The crawler works from the command line; the tkinter GUI is next.

## How it works

```
topic ──► search_topic() ──► seed URLs (depth 0)
                                 │
                 ┌───────────────┘
                 ▼
             fetch_page() ──► parse_page() ──► title / url / summary / links
                                   │
                                   └──► links found (depth 1) ──► back into the queue
```

- **Breadth-first crawl:** every search result is visited before any of the links found on them.
- **Limits:** `max_depth` (default 1) and `max_pages` (default 30) keep the crawl small.
- **Polite:** waits 1 second between requests and identifies itself with a `User-Agent`.
- **Blocked sites:** if a search result refuses the crawler (for example, HTTP 403), Rabbit Hole keeps it and uses the title and snippet from the search engine instead.
- **Clean links:** removes `#fragments`, duplicates, non-web links (`mailto:`, `javascript:`) and non-resource files (`robots.txt`, `.xml`, `.css`, `.js`).
- **Correct text:** passes raw bytes to BeautifulSoup so pages are decoded with their own charset.

## Project structure

| File | Purpose |
|---|---|
| `RabbitHoleSearch.py` | `search_topic(topic, max_results=10)`: gets search results from DuckDuckGo |
| `RabbitHoleFetcher.py` | `fetch_page(url)`: downloads a page; returns the response or `None` |
| `RabbitHoleParser.py` | `parse_page(html, base_url)`: returns the title, summary and cleaned links |
| `RabbitHoleCrawler.py` | `crawl(topic, max_depth=1, max_pages=30)`: runs the whole crawl and returns a list of results |

## Setup (Windows)

```powershell
git clone https://github.com/Damien779/Rabbit-Hole.git
cd Rabbit-Hole
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell says running scripts is disabled, run this once:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

## Usage

```powershell
python RabbitHoleCrawler.py
```

Each file also has its own test block, so you can run `RabbitHoleSearch.py`, `RabbitHoleFetcher.py` or `RabbitHoleParser.py` on their own.

## Roadmap

- [x] Fetch pages, parse titles, summaries and links
- [x] Topic search for seed URLs
- [x] Breadth-first crawler with depth and page limits
- [x] Encoding fix, trimmed titles, blocked-site fallback, junk-URL filter
- [ ] PDFs and videos (detected by `Content-Type`)
- [ ] tkinter GUI with background crawling
- [ ] Respect `robots.txt`

## Built with

Python, [requests](https://requests.readthedocs.io/), [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) and [ddgs](https://pypi.org/project/ddgs/).

Built by Damien Redd as a Python learning project.
