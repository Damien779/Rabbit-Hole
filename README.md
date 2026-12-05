# Rabbit Hole

A Python desktop app that finds learning resources on any topic. Type a topic, and Rabbit Hole searches the web, visits the results, follows their links one level deep, and collects each resource's **type**, **title**, **URL**, **summary** and **links**: web pages, PDFs and videos.

## Features

- **Topic search:** gets starting points from web search engines (DuckDuckGo, Brave, Mojeek, Startpage, Yahoo).
- **Breadth-first crawl:** visits every search result before any of the links found on them, with adjustable **depth** (0–2) and **max results** (10–100).
- **Language:** pick a language (English, Spanish, French, German and 8 more) to search that language's region and skip pages that say they're in another language. A **Lang** column shows each page's language.
- **Per site limit** (3 by default, 1–10 or No limit): caps how many results any one website can contribute, so a single big site can't fill the list. Subdomains count as one site (`docs.python.org` and `www.python.org` are both `python.org`). A full site's remaining pages are skipped without being downloaded, which also speeds up the crawl.
- **Relevance scoring and filtering:** every result gets a 0–100% **Score** for how well it matches the topic (topic words in the title count most, then the address and summary; body text only counts for words repeated several times; generic words like "tutorial" count half). Pages found by following links must reach the **Relevance** level (Off, Loose 25%, Normal 40%, Strict 60%); search results are always kept. Links with topic words in their address are followed first, so menus and sign-in or job pages don't use up a site's slots.
- **Sortable table:** click any column heading to sort (click again to reverse); sort by **Score** to put the best matches on top.
- **Real search engines only:** the search library's default mode also mixes in Wikipedia and Grokipedia as if they were search engines (and they flood the results when the real engines are busy), so Rabbit Hole leaves them out.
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
| `RabbitHoleParser.py` | `parse_page(html, base_url)`: returns the title, summary, cleaned links, language and visible text |
| `RabbitHoleRelevance.py` | `relevance_score(...)` and `url_score(...)`: how well a page or link matches the topic |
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

Type a topic, choose a depth, the maximum number of results, a per-site limit, a language and a relevance level, and press **Search** (or Enter). The **Instructions** button explains every setting.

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
- A crawl stops after downloading 4 pages per result wanted, so a search where most pages get skipped can't run forever.
- If results still lean on one website, lower **Per site** (1 gives the most variety).
- If useful pages are being skipped as off-topic, set **Relevance** to Loose or Off; if too many unrelated pages get through, use Strict.

## Roadmap

- [x] Fetch pages, parse titles, summaries and links
- [x] Topic search for seed URLs
- [x] Breadth-first crawler with depth and result limits
- [x] Encoding fix, trimmed titles, blocked-site fallback, junk-URL filter
- [x] PDFs and videos
- [x] Respect `robots.txt`
- [x] tkinter GUI with background crawling, type filter and CSV/Markdown export
- [x] Relevance scoring, filtering and sortable results
- [ ] Save past searches
- [x] Windows `.exe` with PyInstaller

## Built with

Python, tkinter, [requests](https://requests.readthedocs.io/), [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) and [ddgs](https://pypi.org/project/ddgs/).

Built by Damien Redd as a Python learning project.
