# Rabbit Hole

A Python desktop app that finds learning resources on any topic. Type a topic, and Rabbit Hole searches the web, visits the results, follows their links one level deep, and collects each resource's **type**, **title**, **URL**, **summary** and **links**: web pages, PDFs and videos.

## Features

- **Topic search:** gets starting points from web search engines (DuckDuckGo, Brave, Mojeek, Startpage, Yahoo).
- **Breadth-first crawl:** visits every search result before any of the links found on them, with adjustable **depth** (0–2) and **max results** (10–100).
- **Language:** pick a language (English, Spanish, French, German and 8 more) to search that language's region and skip pages that say they're in another language. A **Lang** column shows each page's language.
- **Skip Wikipedia & Grokipedia** (on by default): keeps encyclopedia pages out of the results and the links that get followed. The search also uses real search engines only (DuckDuckGo, Brave, Mojeek, Startpage, Yahoo), not the library's Wikipedia/Grokipedia sources.
- **Resource types:** web pages, **PDFs** and **videos** (YouTube, Vimeo, Dailymotion or direct video files). PDFs and video files are recorded without being downloaded.
- **Results table:** filter by type, and double-click a row to open it in your browser.
- **Details pane:** the title, a clickable URL, the summary and every link found on the page (double-click a link to open it).
- **Export:** save the results as a **CSV** spreadsheet or a **Markdown** list.
- **Instructions** button: a built-in guide to every feature.
- **Red and black theme** with a matching rabbit-hole icon.
- **Responsive:** the crawl runs in a background thread, so the window never freezes, and **Stop** ends a crawl early.
- **Polite:** respects each site's `robots.txt`, waits 1 second between requests, and identifies itself with a `User-Agent` that links to this repo.
- **Blocked sites:** if a search result can't be fetched (blocked, disallowed or down), it's kept using the search engine's title and snippet, marked *(from search)*.
- **Clean data:** removes `#fragments`, duplicates, non-web links and non-resource files (`robots.txt`, `.xml`, `.css`, `.js`); decodes each page with its own charset; trims titles; falls back to the Open Graph description or first paragraph when a page has no meta description.

## How it works

```
topic ──► search_topic() ──► seed URLs (depth 0)
                                 │
                 ┌───────────────┘
                 ▼
     robots.txt ok? ──► fetch_page() ──► PDF / video file ──► record it
                                     └─► HTML ──► parse_page() ──► title / summary / links
                                                       │
                                                       └──► links (depth 1) ──► back into the queue
```

## Project structure

| File | Purpose |
|---|---|
| `RabbitHole.py` | **The app.** tkinter window: search bar, results table, details pane, export |
| `RabbitHoleCrawler.py` | `crawl(topic, max_depth, max_pages, ...)`: runs the crawl and reports each result |
| `RabbitHoleSearch.py` | `search_topic(topic, language)`: gets search results from DuckDuckGo and other engines |
| `RabbitHoleFetcher.py` | `fetch_page(url)`: checks `robots.txt` and downloads a page; returns the response or `None` |
| `RabbitHoleParser.py` | `parse_page(html, base_url)`: returns the title, summary, cleaned links and language |
| `build.ps1` | Builds `dist\Rabbit Hole.exe` with PyInstaller |
| `rabbit_hole.ico`, `version_info.txt` | The app icon and the .exe's version details |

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
python RabbitHole.py
```

Or run the Windows app, `dist\Rabbit Hole.exe`, after building it (below). It needs no Python install.

Type a topic, choose a depth and the maximum number of results, and press **Search** (or Enter).

You can also run the crawler without the window (`python RabbitHoleCrawler.py`), and each module has its own test block.

## Building the .exe

```powershell
pip install pyinstaller
.\build.ps1
```

This creates `dist\Rabbit Hole.exe`: a single file with the red and black rabbit icon and version details (right-click > Properties > Details). The `build`, `dist` and `.spec` outputs are ignored by Git.

## Good to know

- Search engines sometimes limit automated searches. If a search returns nothing, wait a minute and try again.
- Some sites refuse crawlers. Those results show up *(from search)* with no links.
- Depth 2 can take a long time. Use **Max results** to keep crawls small.
- Language detection uses each page's own `lang` tag. Pages that don't declare a language show **?** and are kept. For best results, type the topic in the language you picked.
- A crawl stops after trying 4 pages per result wanted, so a search where most pages get skipped can't run forever.

## Roadmap

- [x] Fetch pages, parse titles, summaries and links
- [x] Topic search for seed URLs
- [x] Breadth-first crawler with depth and result limits
- [x] Encoding fix, trimmed titles, blocked-site fallback, junk-URL filter
- [x] PDFs and videos
- [x] Respect `robots.txt`
- [x] tkinter GUI with background crawling, type filter and CSV/Markdown export
- [ ] Relevance scoring (rank results by how well they match the topic)
- [ ] Save past searches
- [x] Windows `.exe` with PyInstaller

## Built with

Python, tkinter, [requests](https://requests.readthedocs.io/), [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) and [ddgs](https://pypi.org/project/ddgs/).

Built by Damien Redd as a Python learning project.
