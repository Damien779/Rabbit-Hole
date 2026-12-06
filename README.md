# Rabbit Hole

A Python desktop app for finding resources on any topic. Type a topic and Rabbit Hole searches the **web, videos, news, images and books**, showing each in its own tab with a preview picture and details. It works with no setup, and optional free API keys make the results fuller and more dependable.

## Features

- **Five result tabs:**
  - **Web:** web pages and the site each one is on.
  - **Videos:** mostly YouTube, with channel, length, views and publish date.
  - **News:** articles with the news outlet and date.
  - **Images:** pictures with the site they're on and their size, plus a link to the full-size image.
  - **Books:** authors, first publish year, page count and whether there's a free or borrowable e-book.
- **Search in** (Web tab): **Everywhere**, **Forums and Q&A** (Reddit, Stack Overflow and the other Stack Exchange sites, and Quora), **Wikipedia** (using Wikipedia's own search API), or a **Custom site** you type in, like `realpython.com`.
- **Load more:** gets the next page for the tab you're on and skips anything already shown. If a page brings back almost nothing new, it automatically tries up to two more pages.
- **Deep dive** (Web and News tabs): select a result and press **Deep dive** (or right-click it). Rabbit Hole opens that page, checks up to 40 of its links (most promising first, skipping sign-in, sharing and legal pages) and lists the linked pages that match your topic in a new window, best matches first with a relevance score. It obeys each site's `robots.txt`, spaces out visits to the same site, and can be stopped or exported.
- **Preview pane:** click a result to see its video thumbnail, image or book cover, along with its title, link, details and summary.
- **Settings:** optional **Brave Search** and **YouTube Data** API keys, with links to get them, step-by-step instructions in the app, and a **Test keys** button. The status bar always says where a tab's results came from.
- **Search options:** **Language** (12 languages), **Results** per page (10–50) and **Time** (past day, week, month or year).
- **Searches each tab when you open it**, so one search doesn't send five requests at once.
- **Fallbacks everywhere:** if an API key fails, the free engines take over and the status bar says why.
  - Videos without keys fall back to YouTube results from the web engines. YouTube's oEmbed service supplies the exact title and channel.
  - Books try Open Library, then Google Books, then the Internet Archive.
- **Sortable columns** and **Export** to CSV or Markdown.
- **Instructions** button, **red and black theme** and a matching rabbit-hole icon.
- **Responsive:** searches and preview pictures download in background threads.

## Where results come from

| Tab | With API keys | Without keys (or if a key fails) |
|---|---|---|
| Web | Brave Search API | DuckDuckGo, Brave, Mojeek, Startpage and Yahoo through [ddgs](https://pypi.org/project/ddgs/) (its Wikipedia and Grokipedia "engines" are left out) |
| Videos | YouTube Data API, then Brave Search API | ddgs video search, then YouTube pages from the web engines plus [YouTube oEmbed](https://oembed.com/) |
| News | Brave Search API | ddgs news (DuckDuckGo, Bing, Yahoo) |
| Images | Brave Search API (up to 200 at once) | ddgs images (DuckDuckGo, Bing) |
| Web, "Search in" a forum or site | Brave Search API with `site:` filters (e.g. `(site:reddit.com OR site:stackoverflow.com ...)`), plus a check that every result is really on those sites | The same filters on the free engines (they sometimes ignore them when busy) |
| Web, "Search in" Wikipedia | [Wikipedia's API](https://www.mediawiki.org/wiki/API:Search) (no key needed) | Same |
| Books | No key needed | [Open Library](https://openlibrary.org/developers/api), then [Google Books](https://developers.google.com/books), then the [Internet Archive](https://archive.org/advancedsearch.php) |
| Deep dive | No key needed | The result page itself and the pages it links to, downloaded directly and read with [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) |

**Why not Google?** Google has no free search API for new developers: its Custom Search JSON API is closed to new customers and shuts down on January 1, 2027.

**Why the free engines can be limited:** they're websites built for people, not programs, so they stop answering when one computer searches a lot. API keys avoid that.

## Getting the API keys (optional, free)

Open **Settings** in the app. Each key has a link to where you get it, and **How do I get these keys?** opens step-by-step instructions inside the app. Each key takes about 5 minutes, and you can add just one.

**Brave Search API** (Web, News, Images, and Videos without a YouTube key)

1. Go to [api-dashboard.search.brave.com](https://api-dashboard.search.brave.com/), sign up and confirm your email.
2. Open **Plans**, choose the **Search** plan and subscribe.
3. Enter a credit card. Brave requires one even for the free credit, as an anti-fraud check. Each month includes $5 of free credit (about 1,000 searches), and Brave says the card isn't charged while you stay within it. Leave auto-reload off to be safe.
4. Open **API Keys**, click **Add API key** and copy it.

**YouTube Data API v3** (Videos, free, about 100 searches a day, no card)

1. Go to the [Google Cloud console](https://console.cloud.google.com/apis/library/youtube.googleapis.com) and sign in with any Google account.
2. Create a project (project picker > **New project**) and make sure it's selected.
3. **APIs & Services > Library** > **YouTube Data API v3** > **Enable**.
4. **APIs & Services > Credentials > Create credentials > API key**. If asked, choose **Public data**. You don't need OAuth or the Google Auth Platform.
5. Recommended: edit the key and restrict it to **YouTube Data API v3**.

Paste the keys, press **Test keys**, then **Save**. The keys are saved in `%APPDATA%\Rabbit Hole\settings.json` on your PC, **not** in the project folder, so they can't be committed to GitHub.

## Project structure

| File | Purpose |
|---|---|
| `RabbitHole.py` | **The app.** tkinter window: search bar, result tabs, preview pane, Load more, Deep dive window, Settings, export, Instructions |
| `RabbitHoleSearch.py` | `search_web`, `search_videos`, `search_news`, `search_images` and `search_books`. Each returns `(results, next_cursor, source)` and picks an API or free engine with fallbacks |
| `RabbitHoleDeepDive.py` | `deep_dive`: fetches a page (checking `robots.txt`), parses its title, summary, links and text, ranks the links, and scores each linked page's relevance to the topic. This is version 1's crawler, fetcher, parser and relevance code, combined and trimmed |
| `RabbitHoleSettings.py` | Loads and saves the API keys in `%APPDATA%\Rabbit Hole\settings.json` |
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

Or run the Windows app, `dist\Rabbit Hole.exe`, after building it (below). It doesn't need Python installed.

Type a topic, optionally choose where the Web tab searches ("in Forums and Q&A", for example), and press **Search** (or Enter), then click the tabs. Press **Load more** for more results, double-click a result to open it in your browser, or select a web page or news article and press **Deep dive** to find the related pages it links to. The **Instructions** button explains everything.

You can also try the searches without the window: `python RabbitHoleSearch.py`. It uses your saved keys if you have any. `python RabbitHoleDeepDive.py` runs a sample deep dive.

## Building the .exe

```powershell
pip install pyinstaller
.\build.ps1
```

This creates `dist\Rabbit Hole.exe`: a single file with the red and black rabbit icon and version details (right-click > Properties > Details). The .exe uses the same saved keys. The `build`, `dist` and `.spec` outputs are ignored by Git.

## Good to know

- Without keys, if a tab says nothing was found, wait a few minutes and press **Search** again (or add keys in Settings).
- Video results from the free YouTube backup have no length, views or date.
- Brave's image search has no pages, so with a Brave key, Images returns everything at once (raise **Results**) and **Load more** is grayed out.
- Some sites (Reddit, for example) block automated visitors, so a Deep dive from them says it couldn't open the page. A dive takes about half a minute; press **Stop** to end it early and keep what it found.

## Roadmap

- [x] Version 1: topic crawler (fetch, parse, breadth-first crawl, language and relevance filters)
- [x] Version 2: tabbed search for web, videos, news, images and books, with previews
- [x] Version 2.1: optional Brave and YouTube API keys, Load more
- [x] Version 2.2: "Search in" Forums and Q&A, Wikipedia or a custom site
- [x] Version 2.3: Deep dive into a result's links (reusing version 1's crawler), version 1 files retired
- [x] Version 2.3.1: step-by-step API key instructions in the app
- [x] Windows `.exe` with PyInstaller
- [ ] Save past searches

## Built with

Python, tkinter, [Pillow](https://python-pillow.org/), [requests](https://requests.readthedocs.io/), [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/) and [ddgs](https://pypi.org/project/ddgs/), plus the Brave Search API and YouTube Data API.

Built by Damien Redd as a Python learning project.
