"""Search the web, videos, news, images and books for a topic.

Every search function has the same parameters and returns three things:

    results      a list of result dictionaries (keys below)
    next_cursor  pass this back as `cursor` to get the next page ("Load more"),
                 or None when there are no more pages
    source       a short description of where the results came from, for the status bar

Result dictionary keys (the same for every kind, so the app can show any of them):

    kind       "Web", "Video", "News", "Image" or "Book"
    title      the result's title
    url        the page to open
    summary    a short description ("" if there isn't one)
    source     the website, channel, news outlet or author
    date       a date like "2026-09-05" ("" if unknown)
    thumbnail  a picture URL for the preview ("" if none)
    details    extra facts for this kind, like {"Length": "12:09", "Views": "1,234"}

Where results come from:
    - With a Brave Search API key: Brave for Web, News, Images (and Videos if there's
      no YouTube key). With a YouTube Data API key: YouTube for Videos.
    - Without keys, or if an API fails on the first page: free search engines through
      the ddgs library (DuckDuckGo, Brave's website, Mojeek, Startpage, Yahoo, Bing).
    - Books: Open Library, then Google Books, then the Internet Archive (no keys needed).

When a search can't be done, the functions raise SearchError with a message that's
safe to show the user.
"""

import html
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import requests
from ddgs import DDGS

HEADERS = {"User-Agent": "RabbitHole/2.2 (+https://github.com/Damien779/Rabbit-Hole)"}
TIMEOUT = (8, 20)   # seconds to connect, seconds to wait for the answer

# Free web search engines to ask. The library's default ("auto") also mixes in
# Wikipedia and Grokipedia as if they were search engines, and when the real engines
# are busy they can fill the whole result list, so they're left out on purpose.
WEB_BACKENDS = "duckduckgo, brave, mojeek, startpage, yahoo"

# Search region for each language code ("es-es" = Spain/Spanish). The region makes
# the free search engines prefer pages in that language.
REGIONS = {
    "en": "us-en", "es": "es-es", "fr": "fr-fr", "de": "de-de", "it": "it-it",
    "pt": "br-pt", "nl": "nl-nl", "pl": "pl-pl", "ru": "ru-ru", "ja": "jp-jp",
    "ko": "kr-kr", "zh": "cn-zh",
}

# Open Library and the Internet Archive use three-letter (MARC) language codes.
BOOK_LANGUAGES = {
    "en": "eng", "es": "spa", "fr": "fre", "de": "ger", "it": "ita", "pt": "por",
    "nl": "dut", "pl": "pol", "ru": "rus", "ja": "jpn", "ko": "kor", "zh": "chi",
}

# Days for each Time setting (used to work out YouTube's "published after" date).
TIME_DAYS = {"d": 1, "w": 7, "m": 31, "y": 365}

RETRY_DELAY = 3   # seconds to wait before trying a failed free search once more


class SearchError(Exception):
    """A search failed; str(error) is a friendly message to show the user."""


# ----- Helpers --------------------------------------------------------------------

def site_of(url):
    """Return a URL's website without "www.", like "realpython.com"."""
    return urlsplit(url).netloc.lower().removeprefix("www.")


def short_date(value):
    """Turn "2026-09-05T12:01:07.000" into "2026-09-05" ("" stays "")."""
    return (value or "")[:10]


def clean(text):
    """Collapse runs of spaces and line breaks into single spaces, and turn &amp; into &."""
    return " ".join(html.unescape(text or "").split())


def format_views(count):
    """Turn 1234567 (or "1234567") into "1,234,567" ("" if unknown)."""
    try:
        return f"{int(count):,}"
    except (TypeError, ValueError):
        return ""


def next_page(source, page, has_more):
    """The cursor for the following page, or None if there isn't one."""
    return {"source": source, "page": page + 1} if has_more else None


# ----- Free search engines (ddgs) ------------------------------------------------------

def run_ddgs(method, topic, **options):
    """Call a ddgs search method, retrying once, and turn its errors into SearchError.

    ddgs raises an exception that says "No results found" both when there really
    are no results and when the engines are rate limiting us, so one retry after a
    short wait often succeeds, and the final message mentions both causes.
    """
    for attempt in (1, 2):
        try:
            return getattr(DDGS(), method)(topic, **options)
        except Exception as e:
            if attempt == 1:
                time.sleep(RETRY_DELAY)
                continue
            if "no results" in str(e).lower():
                raise SearchError(
                    "No results found. The free search engines limit how many searches can "
                    "be made in a short time, so if you've searched a lot, wait a few minutes "
                    "and press Search again (or add API keys in Settings).") from e
            raise SearchError(f"The free search engines aren't answering right now. Wait a few "
                              f"minutes and try again. ({type(e).__name__}: {e})") from e


def free_web(topic, language, max_results, timelimit, page):
    raw = run_ddgs("text", topic, region=REGIONS.get(language, "us-en"), backend=WEB_BACKENDS,
                   timelimit=timelimit, max_results=max_results, page=page)
    return [{
        "kind": "Web", "title": clean(r.get("title")), "url": r.get("href", ""),
        "summary": clean(r.get("body")), "source": site_of(r.get("href", "")),
        "date": "", "thumbnail": "", "details": {},
    } for r in raw]


def free_videos(topic, language, max_results, timelimit, page):
    raw = run_ddgs("videos", topic, region=REGIONS.get(language, "us-en"),
                   timelimit=None if timelimit == "y" else timelimit,
                   max_results=max_results, page=page)
    results = []
    for r in raw:
        images = r.get("images") or {}
        results.append({
            "kind": "Video", "title": clean(r.get("title")), "url": r.get("content", ""),
            "summary": clean(r.get("description")),
            "source": r.get("uploader") or r.get("publisher") or "",
            "date": short_date(r.get("published")),
            "thumbnail": images.get("medium") or images.get("large") or images.get("small") or "",
            "details": {"Length": r.get("duration", ""),
                        "Views": format_views((r.get("statistics") or {}).get("viewCount")),
                        "Site": r.get("publisher", "")},
        })
    return results


def free_news(topic, language, max_results, timelimit, page):
    raw = run_ddgs("news", topic, region=REGIONS.get(language, "us-en"),
                   timelimit=timelimit, max_results=max_results, page=page)
    return [{
        "kind": "News", "title": clean(r.get("title")), "url": r.get("url", ""),
        "summary": clean(r.get("body")), "source": r.get("source") or site_of(r.get("url", "")),
        "date": short_date(r.get("date")), "thumbnail": r.get("image") or "", "details": {},
    } for r in raw]


def free_images(topic, language, max_results, timelimit, page):
    raw = run_ddgs("images", topic, region=REGIONS.get(language, "us-en"),
                   timelimit=timelimit, max_results=max_results, page=page)
    results = []
    for r in raw:
        width, height = r.get("width"), r.get("height")
        results.append({
            "kind": "Image", "title": clean(r.get("title")), "url": r.get("url", ""),
            "summary": "", "source": site_of(r.get("url", "")), "date": "",
            "thumbnail": r.get("thumbnail") or r.get("image") or "",
            "details": {"Size": f"{width} Ã— {height}" if width and height else "",
                        "Image": r.get("image", "")},
        })
    return results


# ----- YouTube videos found through the free web engines (video backup) --------------

def youtube_id(url):
    """Return a YouTube video's ID from its address, or "" if it isn't a YouTube video.

    Handles youtube.com/watch?v=ID, youtu.be/ID and youtube.com/shorts/ID.
    """
    parts = urlsplit(url)
    host = parts.netloc.lower().removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        return parts.path.strip("/").split("/")[0]
    if host == "youtube.com":
        if parts.path == "/watch":
            return (parse_qs(parts.query).get("v") or [""])[0]
        match = re.match(r"/shorts/([\w-]+)", parts.path)
        if match:
            return match.group(1)
    return ""


def youtube_oembed(url):
    """Ask YouTube for a video's exact title and channel name (its public oEmbed service).

    Returns {"title": ..., "channel": ...}, or {} if YouTube doesn't answer.
    """
    try:
        response = requests.get("https://www.youtube.com/oembed",
                                params={"url": url, "format": "json"},
                                headers=HEADERS, timeout=(5, 10))
        response.raise_for_status()
        data = response.json()
        return {"title": data.get("title", ""), "channel": data.get("author_name", "")}
    except (requests.RequestException, ValueError):
        return {}


def free_youtube_pages(topic, language, max_results, timelimit, page):
    """Find YouTube videos through the free web engines.

    Search engines' titles for YouTube pages are often messy, so each video's real
    title and channel come from YouTube's oEmbed service (several at once, using a
    thread pool). There's no length or views, but the thumbnail can be built from
    the video ID, because YouTube serves every video's thumbnail at a fixed address.
    """
    raw = run_ddgs("text", f"{topic} site:youtube.com", region=REGIONS.get(language, "us-en"),
                   backend=WEB_BACKENDS, timelimit=timelimit, max_results=max_results, page=page)
    results = []
    for r in raw:
        video_id = youtube_id(r.get("href", ""))
        if not video_id:
            continue   # a channel or playlist page, not a video
        results.append({
            "kind": "Video",
            # Search engines add " - YouTube" (sometimes with more text glued on): cut it off.
            "title": clean(r.get("title")).split(" - YouTube")[0],
            "url": r.get("href", ""), "summary": clean(r.get("body")), "source": "", "date": "",
            "thumbnail": f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
            "details": {"Length": "", "Views": "", "Site": "YouTube"},
        })
    if not results:
        raise SearchError("No videos found.")

    # Look up the real titles and channels, up to 8 at a time.
    with ThreadPoolExecutor(max_workers=8) as pool:
        lookups = pool.map(youtube_oembed, [result["url"] for result in results])
    for result, info in zip(results, lookups):
        result["title"] = info.get("title") or result["title"]
        result["source"] = info.get("channel", "")
    return results


# ----- Brave Search API (needs a key) -------------------------------------------------

BRAVE_URL = "https://api.search.brave.com/res/v1/{}/search"
BRAVE_MAX_COUNT = {"web": 20, "news": 50, "videos": 50, "images": 200}
BRAVE_MAX_PAGE = 10   # Brave's offset goes from 0 to 9
BRAVE_FRESHNESS = {"d": "pd", "w": "pw", "m": "pm", "y": "py"}
# Brave's language codes are mostly two letters, with a few exceptions.
BRAVE_LANGUAGES = {"pt": "pt-br", "ja": "jp", "zh": "zh-hans"}


def brave_get(kind, topic, key, language=None, count=20, timelimit=None, page=1):
    """Ask the Brave Search API; return its JSON answer or raise SearchError."""
    params = {"q": topic, "count": min(count, BRAVE_MAX_COUNT[kind]), "safesearch": "moderate"}
    if kind != "images":
        params["offset"] = page - 1
        if timelimit:
            params["freshness"] = BRAVE_FRESHNESS[timelimit]
    if language:
        params["search_lang"] = BRAVE_LANGUAGES.get(language, language)
    try:
        response = requests.get(BRAVE_URL.format(kind), params=params, timeout=TIMEOUT,
                                headers={**HEADERS, "Accept": "application/json",
                                         "X-Subscription-Token": key})
    except requests.RequestException as e:
        raise SearchError(f"Couldn't reach the Brave Search API ({type(e).__name__}).") from e

    if response.ok:
        return response.json()

    # Brave explains errors with a code, like {"error": {"code": "SUBSCRIPTION_TOKEN_INVALID",
    # "detail": "..."}}. The HTTP status alone isn't enough: a bad key comes back as 422.
    try:
        error = response.json().get("error") or {}
    except ValueError:
        error = {}
    code = error.get("code", "")
    if "TOKEN" in code or response.status_code in (401, 403):
        raise SearchError("Brave rejected the API key. Check it in Settings.")
    if "RATE_LIMIT" in code or "QUOTA" in code or response.status_code == 429:
        raise SearchError("Brave says too many requests, or this month's free credits are used up.")
    if response.status_code == 422:
        raise SearchError(f"Brave didn't accept the search settings (try Language: Any). "
                          f"{error.get('detail', '')}".strip())
    raise SearchError(f"The Brave Search API returned an error (HTTP {response.status_code}). "
                      f"{error.get('detail', '')}".strip())


def brave_thumbnail(item):
    return (item.get("thumbnail") or {}).get("src", "")


def brave_site(item):
    return ((item.get("meta_url") or {}).get("hostname") or site_of(item.get("url", ""))).removeprefix("www.")


def brave_web(topic, key, language, max_results, timelimit, page):
    data = brave_get("web", topic, key, language, max_results, timelimit, page)
    results = [{
        "kind": "Web", "title": clean(r.get("title")), "url": r.get("url", ""),
        "summary": clean(re.sub(r"<[^>]+>", "", r.get("description", ""))),   # drop <strong> tags
        "source": brave_site(r), "date": short_date(r.get("page_age")),
        "thumbnail": brave_thumbnail(r), "details": {},
    } for r in (data.get("web") or {}).get("results", [])]
    more = (data.get("query") or {}).get("more_results_available", False)
    return results, bool(results) and more and page < BRAVE_MAX_PAGE


def brave_news(topic, key, language, max_results, timelimit, page):
    data = brave_get("news", topic, key, language, max_results, timelimit, page)
    results = [{
        "kind": "News", "title": clean(r.get("title")), "url": r.get("url", ""),
        "summary": clean(re.sub(r"<[^>]+>", "", r.get("description", ""))),
        "source": brave_site(r), "date": short_date(r.get("page_age")) or r.get("age", ""),
        "thumbnail": brave_thumbnail(r), "details": {},
    } for r in data.get("results", [])]
    return results, len(results) >= min(max_results, 50) and page < BRAVE_MAX_PAGE


def brave_videos(topic, key, language, max_results, timelimit, page):
    data = brave_get("videos", topic, key, language, max_results, timelimit, page)
    results = []
    for r in data.get("results", []):
        video = r.get("video") or {}
        results.append({
            "kind": "Video", "title": clean(r.get("title")), "url": r.get("url", ""),
            "summary": clean(r.get("description")),
            "source": video.get("creator") or (video.get("author") or {}).get("name", ""),
            "date": short_date(r.get("page_age")), "thumbnail": brave_thumbnail(r),
            "details": {"Length": video.get("duration") or "", "Views": format_views(video.get("views")),
                        "Site": video.get("publisher") or brave_site(r)},
        })
    return results, len(results) >= min(max_results, 50) and page < BRAVE_MAX_PAGE


def brave_images(topic, key, language, max_results, timelimit, page):
    # Image search has no pages: it returns up to 200 results in one go.
    data = brave_get("images", topic, key, language, max_results, timelimit)
    results = []
    for r in data.get("results", []):
        properties = r.get("properties") or {}
        width, height = properties.get("width"), properties.get("height")
        results.append({
            "kind": "Image", "title": clean(r.get("title")), "url": r.get("url", ""),
            "summary": "", "source": (r.get("source") or brave_site(r)).removeprefix("www."),
            "date": "", "thumbnail": brave_thumbnail(r) or properties.get("url", ""),
            "details": {"Size": f"{width} Ã— {height}" if width and height else "",
                        "Image": properties.get("url", "")},
        })
    return results, False


# ----- YouTube Data API (needs a key) -------------------------------------------------

YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


def youtube_error(response):
    """Turn a YouTube API error answer into a friendly message."""
    try:
        error = response.json()["error"]
        reason = (error.get("errors") or [{}])[0].get("reason", "")
        message = error.get("message", "")
    except (ValueError, KeyError, TypeError):
        reason, message = "", ""
    if reason in ("quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"):
        return "Your YouTube API key's daily limit is used up. It resets at midnight Pacific time."
    if reason in ("keyInvalid", "badRequest") and "key" in message.lower() or "API key not valid" in message:
        return "YouTube rejected the API key. Check it in Settings."
    if reason == "accessNotConfigured" or "has not been used" in message or "disabled" in message:
        return ("The YouTube Data API isn't turned on for your key's Google Cloud project. "
                "Enable \"YouTube Data API v3\" in the Google Cloud console.")
    return f"YouTube returned an error (HTTP {response.status_code}): {message or 'no details'}"


def iso_duration(value):
    """Turn YouTube's "PT1H2M9S" into "1:02:09" and "PT12M9S" into "12:09"."""
    match = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value or "")
    if not match:
        return ""
    days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    hours += days * 24
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def youtube_videos(topic, key, language, max_results, timelimit, page_token):
    """Search YouTube with the Data API. Returns (results, next page token or None).

    search.list finds the videos; videos.list (one extra, cheap request for all of
    them) adds each video's length and views.
    """
    params = {"part": "snippet", "q": topic, "type": "video", "maxResults": min(max_results, 50),
              "safeSearch": "moderate", "key": key}
    if page_token:
        params["pageToken"] = page_token
    if language:
        params["relevanceLanguage"] = language
    if timelimit:
        after = datetime.now(timezone.utc) - timedelta(days=TIME_DAYS[timelimit])
        params["publishedAfter"] = after.strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        response = requests.get(YOUTUBE_SEARCH_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise SearchError(f"Couldn't reach the YouTube API ({type(e).__name__}).") from e
    if not response.ok:
        raise SearchError(youtube_error(response))
    data = response.json()

    items = [item for item in data.get("items", []) if (item.get("id") or {}).get("videoId")]
    ids = [item["id"]["videoId"] for item in items]

    # Length and views for all the videos in one request (if it fails, they stay blank).
    extra = {}
    if ids:
        try:
            details = requests.get(YOUTUBE_VIDEOS_URL, headers=HEADERS, timeout=TIMEOUT,
                                   params={"part": "contentDetails,statistics",
                                           "id": ",".join(ids), "key": key})
            if details.ok:
                for video in details.json().get("items", []):
                    extra[video["id"]] = {
                        "Length": iso_duration((video.get("contentDetails") or {}).get("duration")),
                        "Views": format_views((video.get("statistics") or {}).get("viewCount")),
                    }
        except requests.RequestException:
            pass

    results = []
    for item in items:
        video_id = item["id"]["videoId"]
        snippet = item.get("snippet") or {}
        thumbnails = snippet.get("thumbnails") or {}
        results.append({
            "kind": "Video", "title": clean(snippet.get("title")),
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "summary": clean(snippet.get("description")), "source": clean(snippet.get("channelTitle")),
            "date": short_date(snippet.get("publishedAt")),
            "thumbnail": (thumbnails.get("medium") or thumbnails.get("default") or {}).get("url", ""),
            "details": {"Length": extra.get(video_id, {}).get("Length", ""),
                        "Views": extra.get(video_id, {}).get("Views", ""), "Site": "YouTube"},
        })
    return results, data.get("nextPageToken")


# ----- Choosing a source, with fallbacks ----------------------------------------------

def search_with_fallback(sources, cursor, topic, language, max_results, timelimit):
    """Try each available source in order and return the first that works.

    sources is a list of (name, label, function). Each function is called as
    function(topic, language, max_results, timelimit, page) and returns
    (results, has_more_or_next_page). For "Load more", only the cursor's source is used.

    Returns (results, next_cursor, label). If a source fails on the first page, the
    next one is tried, and the label says why the earlier one was skipped.
    """
    if cursor is not None:
        sources = [source for source in sources if source[0] == cursor["source"]]
    page = cursor["page"] if cursor else 1
    problems = []
    for name, label, function in sources:
        try:
            results, more = function(topic, language, max_results, timelimit, page)
        except SearchError as e:
            if cursor is not None:
                raise
            problems.append(f"{label}: {e}")
            continue
        if isinstance(more, str):          # YouTube gives a page token instead of a number
            next_cursor = {"source": name, "page": more}
        else:
            next_cursor = next_page(name, page if isinstance(page, int) else 1, more)
        if problems:
            label += " (" + " ".join(problems) + ")"
        return results, next_cursor, label
    raise SearchError("\n\n".join(problems) if problems else "No search source is available.")


def free_paged(function):
    """Wrap a free search so it reports "there may be more" when it found something."""
    def search(topic, language, max_results, timelimit, page):
        results = function(topic, language, max_results, timelimit, page)
        return results, bool(results)
    return search


def keyed(function, key):
    """Wrap an API search so the key is passed in."""
    def search(topic, language, max_results, timelimit, page):
        return function(topic, key, language, max_results, timelimit, page)
    return search


# ----- "Search in" places for the Web tab --------------------------------------------

# Forums and question-and-answer sites searched by "Forums and Q&A".
FORUM_SITES = ("reddit.com", "stackoverflow.com", "stackexchange.com", "superuser.com",
               "serverfault.com", "askubuntu.com", "quora.com")


def clean_domain(text):
    """Turn what the user typed ("https://www.RealPython.com/blog") into "realpython.com".

    Returns "" if it doesn't look like a website.
    """
    text = text.strip().lower()
    if "://" not in text:
        text = "https://" + text          # urlsplit needs a scheme to find the host
    host = urlsplit(text).netloc.split(":")[0].removeprefix("www.")
    return host if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host) else ""


def on_sites(url, domains):
    """True if the URL is on one of the domains (or a subdomain, like meta.stackexchange.com)."""
    host = urlsplit(url).netloc.lower().split(":")[0]
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def site_filter(domains):
    """The search operator for some sites: "site:a.com", or "(site:a.com OR site:b.com)"."""
    if len(domains) == 1:
        return f"site:{domains[0]}"
    return "(" + " OR ".join(f"site:{domain}" for domain in domains) + ")"


def only_on(function, domains):
    """Wrap a search so it keeps only results on the given sites.

    The site: operator asks the search engine for those sites, but not every engine
    obeys it, so the results are checked too.
    """
    def search(topic, language, max_results, timelimit, page):
        results, more = function(topic, language, max_results, timelimit, page)
        return [result for result in results if on_sites(result["url"], domains)], more
    return search


def wikipedia_search(topic, language, max_results, timelimit, page):
    """Search Wikipedia with its own free API (in the chosen language's Wikipedia).

    One request gets each article's address, a short intro and a thumbnail.
    """
    count = min(max_results, 50)
    wiki = language or "en"
    data = book_request(f"https://{wiki}.wikipedia.org/w/api.php", {
        "action": "query", "format": "json", "generator": "search", "gsrsearch": topic,
        "gsrlimit": count, "gsroffset": (page - 1) * count,
        "prop": "pageimages|extracts|info", "exintro": 1, "explaintext": 1, "exsentences": 3,
        "exlimit": "max", "piprop": "thumbnail", "pithumbsize": 300, "inprop": "url"})
    pages = sorted((data.get("query") or {}).get("pages", {}).values(),
                   key=lambda article: article.get("index", 0))   # keep Wikipedia's ranking
    results = [{
        "kind": "Web", "title": article.get("title", ""),
        "url": article.get("fullurl") or f"https://{wiki}.wikipedia.org/?curid={article.get('pageid')}",
        "summary": clean(article.get("extract")), "source": f"{wiki}.wikipedia.org",
        "date": short_date(article.get("touched")),
        "thumbnail": (article.get("thumbnail") or {}).get("source", ""), "details": {},
    } for article in pages]
    return results, "continue" in data


def search_web(topic, language=None, max_results=20, timelimit=None, cursor=None, keys=None,
               place=None):
    """Search web pages. timelimit: None, "d" (day), "w" (week), "m" (month) or "y" (year).

    place limits where to search: None (everywhere), ("forums", ""), ("wikipedia", "")
    or ("site", "realpython.com").
    """
    keys = keys or {}
    kind, domain = place or (None, "")

    if kind == "wikipedia":
        sources = [("wikipedia", "Wikipedia", wikipedia_search)]
        return search_with_fallback(sources, cursor, topic, language, max_results, timelimit)

    domains = FORUM_SITES if kind == "forums" else (domain,) if kind == "site" else ()
    sources = []
    if keys.get("brave_api_key"):
        sources.append(("brave", "Brave Search API", keyed(brave_web, keys["brave_api_key"])))
    sources.append(("free", "free search engines", free_paged(free_web)))
    if domains:
        topic = f"{topic} {site_filter(domains)}"
        sources = [(name, label, only_on(function, domains)) for name, label, function in sources]
    return search_with_fallback(sources, cursor, topic, language, max_results, timelimit)


def search_videos(topic, language=None, max_results=20, timelimit=None, cursor=None, keys=None):
    """Search videos: YouTube API, then Brave, then the free engines (and their YouTube backup)."""
    keys = keys or {}
    sources = []
    if keys.get("youtube_api_key"):
        def youtube(topic, language, max_results, timelimit, page):
            return youtube_videos(topic, keys["youtube_api_key"], language, max_results, timelimit,
                                  page if isinstance(page, str) else None)
        sources.append(("youtube", "YouTube Data API", youtube))
    if keys.get("brave_api_key"):
        sources.append(("brave", "Brave Search API", keyed(brave_videos, keys["brave_api_key"])))
    sources.append(("free", "free search engines", free_paged(free_videos)))
    sources.append(("free-youtube", "YouTube pages found by the free web engines (no length or views)",
                    free_paged(free_youtube_pages)))
    return search_with_fallback(sources, cursor, topic, language, max_results, timelimit)


def search_news(topic, language=None, max_results=20, timelimit=None, cursor=None, keys=None):
    """Search news articles."""
    keys = keys or {}
    sources = []
    if keys.get("brave_api_key"):
        sources.append(("brave", "Brave Search API", keyed(brave_news, keys["brave_api_key"])))
    sources.append(("free", "free search engines", free_paged(free_news)))
    return search_with_fallback(sources, cursor, topic, language, max_results, timelimit)


def search_images(topic, language=None, max_results=20, timelimit=None, cursor=None, keys=None):
    """Search images. "url" is the page the image is on; details["Image"] is the picture itself."""
    keys = keys or {}
    sources = []
    if keys.get("brave_api_key"):
        sources.append(("brave", "Brave Search API", keyed(brave_images, keys["brave_api_key"])))
    sources.append(("free", "free search engines", free_paged(free_images)))
    return search_with_fallback(sources, cursor, topic, language, max_results, timelimit)


# ----- Books (Open Library, then Google Books, then the Internet Archive) ------------

EBOOK_ACCESS = {
    "public": "Free to read (public domain)",
    "borrowable": "Free to borrow with an Open Library account",
    "printdisabled": "Available for print-disabled readers",
    "no_ebook": "",
}


def book_request(url, params):
    """GET a book service's JSON, turning failures into SearchError."""
    try:
        response = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise SearchError("can't be reached right now.") from e
    if response.status_code == 429:
        raise SearchError("is limiting requests right now.")
    if not response.ok:
        raise SearchError(f"returned an error (HTTP {response.status_code}).")
    return response.json()


def open_library_books(topic, language, max_results, timelimit, page):
    query = topic + (f" language:{BOOK_LANGUAGES[language]}" if language in BOOK_LANGUAGES else "")
    data = book_request("https://openlibrary.org/search.json", {
        "q": query, "limit": max_results, "page": page,
        "fields": "key,title,subtitle,author_name,first_publish_year,cover_i,"
                  "ebook_access,number_of_pages_median,subject"})
    results = []
    for doc in data.get("docs", []):
        title = doc.get("title", "") + (": " + doc["subtitle"] if doc.get("subtitle") else "")
        subjects = ", ".join((doc.get("subject") or [])[:6])
        cover = doc.get("cover_i")
        results.append({
            "kind": "Book", "title": clean(title),
            "url": "https://openlibrary.org" + doc.get("key", ""),
            "summary": f"Subjects: {subjects}" if subjects else "",
            "source": ", ".join((doc.get("author_name") or [])[:3]),
            "date": str(doc.get("first_publish_year") or ""),
            "thumbnail": f"https://covers.openlibrary.org/b/id/{cover}-M.jpg" if cover else "",
            "details": {"Pages": str(doc.get("number_of_pages_median") or ""),
                        "E-book": EBOOK_ACCESS.get(doc.get("ebook_access"), ""),
                        "From": "Open Library"},
        })
    return results, len(results) >= max_results


def google_books(topic, language, max_results, timelimit, page):
    count = min(max_results, 40)
    params = {"q": topic, "maxResults": count, "startIndex": (page - 1) * count, "printType": "books"}
    if language:
        params["langRestrict"] = language
    data = book_request("https://www.googleapis.com/books/v1/volumes", params)
    results = []
    for item in data.get("items", []):
        info = item.get("volumeInfo", {})
        access = item.get("accessInfo", {})
        title = info.get("title", "") + (": " + info["subtitle"] if info.get("subtitle") else "")
        if access.get("publicDomain"):
            ebook = "Free to read (public domain)"
        elif access.get("viewability") == "PARTIAL":
            ebook = "Preview available"
        else:
            ebook = ""
        results.append({
            "kind": "Book", "title": clean(title),
            "url": info.get("infoLink") or info.get("previewLink") or "",
            "summary": clean(info.get("description")),
            "source": ", ".join((info.get("authors") or [])[:3]),
            "date": info.get("publishedDate", "")[:4],
            "thumbnail": (info.get("imageLinks") or {}).get("thumbnail", "").replace("http://", "https://"),
            "details": {"Pages": str(info.get("pageCount") or ""), "E-book": ebook,
                        "From": "Google Books"},
        })
    return results, len(results) >= count


def internet_archive_books(topic, language, max_results, timelimit, page):
    # Match the topic in the title so results are about it, not just mention it.
    query = f"title:({topic}) AND mediatype:texts"
    if language in BOOK_LANGUAGES:
        query += f" AND language:{BOOK_LANGUAGES[language]}"
    data = book_request("https://archive.org/advancedsearch.php", {
        "q": query, "rows": max_results, "page": page, "output": "json",
        "fl[]": ["identifier", "title", "creator", "year", "date", "description"]})
    results = []
    for doc in data.get("response", {}).get("docs", []):
        identifier = doc.get("identifier", "")
        creator = doc.get("creator") or ""
        if isinstance(creator, list):          # one author is a string, several are a list
            creator = ", ".join(creator[:3])
        description = doc.get("description") or ""
        if isinstance(description, list):
            description = " ".join(description)
        results.append({
            "kind": "Book", "title": clean(doc.get("title")),
            "url": f"https://archive.org/details/{identifier}",
            "summary": clean(re.sub(r"<[^>]+>", " ", description))[:600],   # remove HTML tags
            "source": creator, "date": str(doc.get("year") or doc.get("date") or "")[:4],
            "thumbnail": f"https://archive.org/services/img/{identifier}",
            "details": {"Pages": "", "E-book": "Read or borrow on archive.org",
                        "From": "Internet Archive"},
        })
    return results, len(results) >= max_results


def search_books(topic, language=None, max_results=20, timelimit=None, cursor=None, keys=None):
    """Search books: Open Library, then Google Books, then the Internet Archive.

    timelimit and keys are accepted so every search function has the same parameters,
    but they're ignored.
    """
    sources = [("openlibrary", "Open Library", open_library_books),
               ("googlebooks", "Google Books", google_books),
               ("archive", "Internet Archive", internet_archive_books)]
    return search_with_fallback(sources, cursor, topic, language, max_results, timelimit)


# Which function searches each tab.
SEARCHES = {
    "Web": search_web,
    "Videos": search_videos,
    "News": search_news,
    "Images": search_images,
    "Books": search_books,
}


# ----- Checking API keys (used by the Settings window) --------------------------------

def test_brave_key(key):
    """Make one tiny Brave search; return a message saying whether the key works."""
    try:
        brave_get("web", "python", key, count=1)
        return True, "Brave key works."
    except SearchError as e:
        return False, f"Brave: {e}"


def test_youtube_key(key):
    """Make one tiny YouTube search; return a message saying whether the key works."""
    try:
        youtube_videos("python", key, None, 1, None, None)
        return True, "YouTube key works."
    except SearchError as e:
        return False, f"YouTube: {e}"


if __name__ == "__main__":
    # Demonstrate one search of each kind with the saved keys (if any), plus "Load more".
    from RabbitHoleSettings import load_settings
    saved_keys = load_settings()
    for tab, search in SEARCHES.items():
        try:
            found, more, source = search("python web scraping", max_results=5, keys=saved_keys)
            print(f"--- {tab}: {len(found)} from {source}; next page: {more}")
            for result in found[:3]:
                print("   ", result["title"][:60], "|", result["source"][:30], "|", result["date"])
        except SearchError as e:
            print(f"--- {tab}: {e}")
        time.sleep(3)
