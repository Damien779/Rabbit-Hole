"""Deep dive: open one result page and find the related pages it links to.

This is what's left of Rabbit Hole version 1 (the topic crawler). It downloads the
page you picked, collects its links, checks the most promising ones (respecting
each site's robots.txt), and keeps the pages that match your topic, scored by
relevance from 0% to 100%.

deep_dive() runs in a background thread; it reports each page it keeps through
the on_result callback and its progress through on_status.
"""

import re
import time
from collections import Counter
from urllib.parse import parse_qsl, unquote, urldefrag, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from RabbitHoleSearch import HEADERS

# ----- Limits -------------------------------------------------------------------

MAX_RESULTS = 15          # stop after keeping this many related pages
MAX_CHECKS = 40           # most links to download, so a dive can't run forever
MAX_PER_SITE = 4          # most related pages to keep from any one website
MIN_RELEVANCE = 0.4       # lowest relevance score (0.0-1.0) a page needs to be kept
SITE_DELAY = 1.0          # seconds between two requests to the same website
MAX_PAGE_BYTES = 3_000_000   # skip pages bigger than this (3 MB)
TIMEOUT = 10

# Pages that are never resources: sharing buttons, sign-in pages, legal pages...
SKIP_SITES = ("facebook.com", "twitter.com", "x.com", "linkedin.com", "pinterest.com",
              "instagram.com", "tiktok.com", "t.me", "whatsapp.com", "threads.net")
SKIP_PATH_WORDS = ("login", "log-in", "signin", "sign-in", "signup", "sign-up", "register",
                   "account", "privacy", "terms", "cookie", "cookies", "careers", "jobs",
                   "cart", "checkout", "subscribe", "advertise", "share", "intent", "sharer")
SKIP_ENDINGS = (".xml", ".css", ".js", ".json", ".png", ".jpg", ".jpeg", ".gif", ".svg",
                ".webp", ".ico", ".zip", ".exe", ".mp3", ".mp4", ".pdf", "robots.txt")
# Query parameters that only track where a click came from.
TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "ref_src")

# Longest summary to keep when it comes from the page's first paragraph.
MAX_SUMMARY = 300
# How much of a page's visible text to keep for relevance scoring (characters).
MAX_TEXT = 50_000


# ----- Websites and robots.txt ---------------------------------------------------

def site_name(url):
    """Return the website a URL belongs to, like "geeksforgeeks.org".

    Subdomains count as the same website (www. and practice. are both
    geeksforgeeks.org). Country domains like "bbc.co.uk" keep three parts.
    """
    host = urlsplit(url).netloc.lower().split(":")[0]   # drop a port like ":8080"
    parts = host.split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and len(parts[-2]) <= 3:
        return ".".join(parts[-3:])   # e.g. bbc.co.uk, abc.net.au
    return ".".join(parts[-2:])


# One parsed robots.txt per website, so each site's rules are downloaded only once.
_robots_cache = {}


def allowed_by_robots(url):
    """Return True if the site's robots.txt lets Rabbit Hole fetch the URL.

    A missing or unreachable robots.txt allows everything. A 401 or 403 on
    robots.txt itself means "no crawling", the same rule Python's own parser uses.
    """
    parts = urlsplit(url)
    site = f"{parts.scheme}://{parts.netloc}"
    if site not in _robots_cache:
        rules = RobotFileParser()
        try:
            response = requests.get(site + "/robots.txt", headers=HEADERS, timeout=TIMEOUT)
            if response.status_code in (401, 403):
                rules.disallow_all = True
            elif response.status_code == 200:
                rules.parse(response.text.splitlines())
            else:
                rules.allow_all = True
        except requests.RequestException:
            rules.allow_all = True
        _robots_cache[site] = rules
    return _robots_cache[site].can_fetch(HEADERS["User-Agent"], url)


def fetch_html(url):
    """Download a web page. Returns (final_url, body_bytes), or None if it can't be used.

    None means: robots.txt says no, the request failed, the status wasn't 200,
    it isn't an HTML page, or it's too big. stream=True lets us look at the
    headers before downloading the body.
    """
    if not allowed_by_robots(url):
        return None
    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True)
    except requests.RequestException:
        return None
    with response:   # closes the connection even if we skip the body
        content_type = response.headers.get("Content-Type", "").lower()
        length = response.headers.get("Content-Length", "")
        if response.status_code != 200 or "html" not in content_type:
            return None
        if length.isdigit() and int(length) > MAX_PAGE_BYTES:
            return None
        try:
            body = response.content
        except requests.RequestException:
            return None
        # response.url is the final address after any redirects.
        return response.url, body


# ----- Reading a page ------------------------------------------------------------

def clean_url(url):
    """Remove the #fragment and tracking tags (utm_source=..., fbclid=...) from a URL,
    so the same page found through two links counts once."""
    parts = urlsplit(urldefrag(url).url)
    query = [(name, value) for name, value in parse_qsl(parts.query, keep_blank_values=True)
             if not name.lower().startswith(TRACKING_PREFIXES)]
    return urlunsplit(parts._replace(query=urlencode(query)))


def clean_text(text):
    """Collapse runs of spaces and line breaks into single spaces."""
    return " ".join(text.split())


def find_summary(soup):
    """Return the best short description of a page.

    Tries the meta description, then the Open Graph description (used for
    link previews on social media), then the first real paragraph.
    """
    for attrs in ({"name": "description"}, {"property": "og:description"}):
        meta = soup.find("meta", attrs=attrs)
        if meta is not None and meta.get("content"):
            return clean_text(meta.get("content"))

    for paragraph in soup.find_all("p"):
        text = clean_text(paragraph.get_text(" "))
        if len(text) >= 40:   # skip tiny paragraphs like "Share" or "Menu"
            if len(text) > MAX_SUMMARY:
                text = text[:MAX_SUMMARY - 3].rstrip() + "..."
            return text
    return ""


def parse_page(html, base_url):
    """Read a page's title, summary, links and visible text.

    Args:
        html: The page body as raw bytes (BeautifulSoup detects the character set).
        base_url: The page's address, used to turn relative links into full ones.

    Returns:
        (title, summary, links, text), where links is a list of
        (url, link_text) pairs with no repeats.
    """
    soup = BeautifulSoup(html, "html.parser")

    title = ""
    if soup.title is not None:
        title = clean_text(soup.title.get_text())

    summary = find_summary(soup)

    links = {}   # url -> link text (a dict keeps the page's order and removes repeats)
    for tag in soup.find_all("a", href=True):
        # Make the link absolute and clean it, so the same page isn't counted twice.
        url = clean_url(urljoin(base_url, tag.get("href")))
        if not url.startswith("http"):
            continue   # mailto:, javascript:, tel: ...
        text = clean_text(tag.get_text(" ")) or tag.get("title", "")
        # If a page links to the same address twice, keep the longer link text.
        if len(text) > len(links.get(url, "")):
            links[url] = text
        else:
            links.setdefault(url, text)

    # The visible text: remove scripts and styles (code, not words people read).
    # Done last because it changes the soup.
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = clean_text(soup.get_text(" "))[:MAX_TEXT]

    return title, summary, list(links.items()), text


# ----- Relevance -----------------------------------------------------------------

# Small words that say nothing about the topic (English, Spanish, French, German),
# plus words people add to find a resource type ("pdf", "youtube").
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in", "into",
    "is", "it", "of", "on", "or", "the", "to", "what", "with", "your", "you", "about",
    "de", "la", "el", "en", "y", "para", "con", "los", "las", "un", "una", "del", "por",
    "que", "como", "le", "les", "des", "du", "et", "pour", "avec", "comment",
    "der", "die", "das", "und", "für", "mit", "ein", "eine", "wie", "zu", "von",
    "pdf", "youtube", "video", "videos",
}

# Words that describe the kind of resource more than the subject ("python web
# scraping TUTORIAL"). They still count, but only half as much.
GENERIC_WORDS = {
    "tutorial", "tutorials", "guide", "guides", "learn", "learning", "course", "courses",
    "introduction", "intro", "beginner", "beginners", "basics", "example", "examples",
    "tips", "best", "complete", "free", "online", "step",
}
GENERIC_IMPORTANCE = 0.5

# How strongly a topic word counts depending on where it's found. Each word
# scores only its best place.
TITLE_WEIGHT = 3
URL_WEIGHT = 2
SUMMARY_WEIGHT = 2
# Body text counts by how often a word appears, because menus and footers mention
# lots of words once: 5+ times scores 1, 2-4 times scores 0.5.
TEXT_MANY = (5, 1.0)
TEXT_FEW = (2, 0.5)


def words_in(text):
    """Return the lowercase words in a piece of text ("Web-Scraping 101" -> web, scraping, 101)."""
    return re.findall(r"[^\W_]+", text.lower())


def topic_keywords(topic):
    """Return the meaningful words of a topic, like ["python", "web", "scraping"]."""
    words = words_in(topic)
    keywords = [word for word in words if word not in STOP_WORDS] or words
    return list(dict.fromkeys(keywords))   # remove repeats, keep the order


def stem(word):
    """Shorten long words so related forms match: "scraping" -> "scrap" (scrape, scraper)."""
    return word[:5] if len(word) > 6 else word


def count_matches(word_counts, keyword):
    """Return how many times words starting with the keyword's stem appear."""
    root = stem(keyword)
    return sum(count for word, count in word_counts.items() if word.startswith(root))


def address_words(url):
    """Return the words in a URL's site and path (not its ?query, which often
    repeats where you came from and would make a sign-in page look relevant)."""
    parts = urlsplit(url)
    return Counter(words_in(unquote(parts.netloc + " " + parts.path)))


def relevance_score(keywords, title, url, summary, text=""):
    """Return how well a page matches the topic keywords, from 0.0 to 1.0."""
    if not keywords:
        return 1.0
    title_words = Counter(words_in(title))
    url_words = address_words(url)
    summary_words = Counter(words_in(summary))
    text_words = Counter(words_in(text))

    total = 0.0
    best_possible = 0.0
    for keyword in keywords:
        importance = GENERIC_IMPORTANCE if keyword in GENERIC_WORDS else 1.0
        best = 0.0
        if count_matches(title_words, keyword):
            best = TITLE_WEIGHT
        elif count_matches(url_words, keyword):
            best = URL_WEIGHT
        elif count_matches(summary_words, keyword):
            best = SUMMARY_WEIGHT
        else:
            times = count_matches(text_words, keyword)
            if times >= TEXT_MANY[0]:
                best = TEXT_MANY[1]
            elif times >= TEXT_FEW[0]:
                best = TEXT_FEW[1]
        total += importance * best
        best_possible += importance * TITLE_WEIGHT
    return total / best_possible


def link_score(keywords, url, link_text):
    """How promising a link looks before downloading it: topic words in its
    text count double, topic words in its address count once."""
    text_words = Counter(words_in(link_text))
    url_words = address_words(url)
    return sum(2 * bool(count_matches(text_words, keyword)) + bool(count_matches(url_words, keyword))
               for keyword in keywords)


def worth_checking(url, start_url):
    """False for links that are never resources (sharing, sign-in, files...)."""
    if urldefrag(url).url.rstrip("/") == urldefrag(start_url).url.rstrip("/"):
        return False   # a link back to the same page
    parts = urlsplit(url)
    host = parts.netloc.lower()
    if any(host == site or host.endswith("." + site) for site in SKIP_SITES):
        return False
    path = parts.path.lower()
    if path.endswith(SKIP_ENDINGS):
        return False
    path_words = set(re.split(r"[/_.\-]+", path))
    if path_words & set(SKIP_PATH_WORDS):
        return False
    return parts.path not in ("", "/") or bool(parts.query)   # skip bare home pages


# ----- The deep dive -------------------------------------------------------------

def deep_dive(start_url, topic, on_result, on_status, stop_event=None):
    """Find the pages a result links to that match the topic.

    Args:
        start_url: The result page to start from.
        topic: The search topic, used to score relevance.
        on_result: Called with each related page as a result dictionary (same
            fields as search results, plus "relevance" from 0.0 to 1.0).
        on_status: Called with short progress messages.
        stop_event: A threading.Event; when it's set, the dive stops early.

    Returns:
        A one-line summary of how it went.
    """
    keywords = topic_keywords(topic)
    last_request = {}   # website -> time of the last request, to space them out

    def stopped():
        return stop_event is not None and stop_event.is_set()

    def polite_fetch(url):
        """fetch_html, waiting first if this website was asked something a moment ago."""
        site = site_name(url)
        wait = SITE_DELAY - (time.monotonic() - last_request.get(site, 0))
        if wait > 0:
            if stop_event is not None:
                stop_event.wait(wait)   # pressing Stop interrupts the wait
            else:
                time.sleep(wait)
        last_request[site] = time.monotonic()
        return fetch_html(url)

    on_status("Opening the page...")
    page = polite_fetch(start_url)
    if page is None:
        return ("Couldn't open this page: the site blocks automated visitors, doesn't allow "
                "it in its robots.txt, or isn't a normal web page.")
    final_url, body = page
    _title, _summary, links, _text = parse_page(body, final_url)

    # Check the most promising links first. sorted() keeps the page's own order
    # for links that score the same.
    candidates = [(url, text) for url, text in links if worth_checking(url, final_url)]
    candidates.sort(key=lambda link: link_score(keywords, *link), reverse=True)
    if not candidates:
        return "This page doesn't link to any other pages Rabbit Hole can check."

    kept = 0
    checked = 0
    off_topic = 0
    unusable = 0
    per_site = Counter()
    seen = {final_url}
    total = min(len(candidates), MAX_CHECKS)

    for url, link_text in candidates:
        if stopped() or kept >= MAX_RESULTS or checked >= MAX_CHECKS:
            break
        site = site_name(url)
        if url in seen or per_site[site] >= MAX_PER_SITE:
            continue
        seen.add(url)
        checked += 1
        on_status(f"Checking link {checked} of {total}... ({kept} related pages so far)")

        page = polite_fetch(url)
        if page is None:
            unusable += 1
            continue
        page_url, body = page
        page_url = clean_url(page_url)   # a redirect can add tracking tags back
        if page_url in seen and page_url != url:
            continue   # redirected to a page we already have
        seen.add(page_url)

        title, summary, _links, text = parse_page(body, page_url)
        title = title or link_text or page_url
        score = relevance_score(keywords, title, page_url, summary, text)
        if score < MIN_RELEVANCE:
            off_topic += 1
            continue

        kept += 1
        per_site[site] += 1
        on_result({
            "kind": "Page",
            "title": title,
            "url": page_url,
            "summary": summary,
            "source": site_name(page_url),
            "date": "",
            "thumbnail": "",
            "details": {"Relevance": f"{score:.0%}"},
            "relevance": score,
        })

    message = f"Found {kept} related pages after checking {checked} links."
    skipped = []
    if off_topic:
        skipped.append(f"{off_topic} off topic")
    if unusable:
        skipped.append(f"{unusable} blocked or not web pages")
    if skipped:
        message += " Skipped " + ", ".join(skipped) + "."
    if stopped():
        message = "Stopped. " + message
    return message


if __name__ == "__main__":
    # Try a deep dive from the command line.
    print(deep_dive("https://realpython.com/python-web-scraping-practical-introduction/",
                    "python web scraping",
                    on_result=lambda r: print(f"{r['relevance']:4.0%}  {r['title']}  {r['url']}"),
                    on_status=print))
