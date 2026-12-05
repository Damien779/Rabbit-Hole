"""Crawl outward from search results, collecting resources one level deep."""

import time
from urllib.parse import unquote, urlsplit

import requests

from RabbitHoleSearch import search_topic
from RabbitHoleFetcher import fetch_page
from RabbitHoleParser import language_code, parse_page
from RabbitHoleRelevance import relevance_score, topic_keywords, url_score

# Seconds to wait between requests, so no site gets hammered.
DELAY = 1

# Stop after downloading this many pages per result wanted (max_pages), so a
# crawl where most pages get skipped (wrong language, blocked) can't run forever.
ATTEMPTS_PER_RESULT = 4

# Sites whose pages are videos even though they're served as HTML.
VIDEO_SITES = ("youtube.com", "youtu.be", "vimeo.com", "dailymotion.com")


def on_site(url, sites):
    """Return True if the URL is on one of the sites (including subdomains like www.)."""
    host = urlsplit(url).netloc.lower()
    return any(host == site or host.endswith("." + site) for site in sites)


def site_name(url):
    """Return the website a URL belongs to, like "geeksforgeeks.org".

    Subdomains count as the same website, so www.geeksforgeeks.org and
    practice.geeksforgeeks.org are both "geeksforgeeks.org". Country domains
    like "bbc.co.uk" keep their last three parts.
    """
    host = urlsplit(url).netloc.lower().split(":")[0]   # drop a port like ":8080"
    parts = host.split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and len(parts[-2]) <= 3:
        return ".".join(parts[-3:])   # e.g. bbc.co.uk, abc.net.au
    return ".".join(parts[-2:])


def resource_type(url, content_type=""):
    """Classify a resource as "PDF", "Video" or "Page", or None if it isn't one.

    Args:
        url: The resource's address.
        content_type: The Content-Type header, lowercased ("" if unknown).
    """
    path = urlsplit(url).path.lower()
    if "application/pdf" in content_type or path.endswith(".pdf"):
        return "PDF"
    if content_type.startswith("video/") or on_site(url, VIDEO_SITES):
        return "Video"
    if "html" in content_type or not content_type:
        return "Page"
    return None  # images, zip files, plain text, etc.


def file_name(url):
    """Return the last part of a URL's path, like "guide.pdf", to use as a title."""
    name = unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
    return name or urlsplit(url).netloc


def size_text(response):
    """Return " (1.2 MB)" from the Content-Length header, or "" if the size is unknown."""
    length = response.headers.get("Content-Length", "")
    if length.isdigit():
        return f" ({int(length) / 1_000_000:.1f} MB)"
    return ""


def print_result(result):
    """Default on_result callback: print one line per result."""
    note = " (from search)" if result["source"] == "search" else ""
    language = result["language"] or "?"
    print(f"depth {result['depth']} [{result['type']}] [{language}] "
          f"{result['relevance']:4.0%} {result['title']}{note}")


def crawl(topic, max_depth=1, max_pages=30, language=None, max_per_site=3, min_relevance=0.4,
          on_result=None, on_status=None, stop_event=None):
    """Search for a topic and crawl the results breadth-first.

    Args:
        topic: The search terms entered by the user.
        max_depth: How many levels of links to follow past the search results.
        max_pages: The most resources to collect before stopping.
        language: A two-letter code like "es" to keep only pages in that language,
            or None for any language. Pages that don't state a language are kept.
        max_per_site: The most results to keep from any one website, or None for no limit.
        min_relevance: The lowest relevance score (0.0-1.0) a page found by following
            links (depth 1+) needs to be kept. Search results (depth 0) are always
            kept: the search engine already chose them. 0 turns the filter off.
        on_result: Called with each result dictionary as soon as it's found.
        on_status: Called with short progress messages ("Searching...", "Done.").
        stop_event: A threading.Event; when it's set, the crawl stops early.

    Returns:
        A list of dictionaries with "title", "url", "summary", "links", "depth",
        "type" ("Page", "PDF" or "Video"), "language" (code or ""),
        "relevance" (0.0-1.0) and "source" ("page" or "search") keys.
    """
    if on_result is None:
        on_result = print_result
    if on_status is None:
        on_status = print

    keywords = topic_keywords(topic)
    results = []
    per_site = {}           # website -> how many results it has so far
    skipped_language = 0
    skipped_off_topic = 0

    def off_topic(score, depth):
        return depth > 0 and score < min_relevance

    def add(result):
        results.append(result)
        site = site_name(result["url"])
        per_site[site] = per_site.get(site, 0) + 1
        on_result(result)

    def site_is_full(url):
        return max_per_site is not None and per_site.get(site_name(url), 0) >= max_per_site

    def stopped():
        return stop_event is not None and stop_event.is_set()

    def pause():
        # With a stop_event, pressing Stop interrupts the wait right away.
        if stop_event is not None:
            stop_event.wait(DELAY)
        else:
            time.sleep(DELAY)

    # Seed the queue with (url, depth) tuples, and remember each search result's
    # title and snippet in case the site blocks the crawler.
    on_status(f"Searching for '{topic}'...")
    queue = []
    seed_info = {}
    for result in search_topic(topic, language=language):
        url = result["href"]
        queue.append((url, 0))
        seed_info[url] = result

    if not seed_info:
        on_status("The search returned no results.")
        return results
    on_status(f"Search found {len(seed_info)} results. Crawling...")

    visited = set()
    downloads = 0
    max_downloads = max_pages * ATTEMPTS_PER_RESULT

    while queue and len(results) < max_pages and downloads < max_downloads and not stopped():
        # Take the oldest item first so every depth-0 page is visited before depth 1 (BFS).
        url, depth = queue.pop(0)

        # Skip pages we've already been to, and sites that already have enough
        # results (checked before downloading, so it costs no time).
        if url in visited or site_is_full(url):
            continue
        visited.add(url)

        downloads += 1
        response = fetch_page(url)
        if response is None:
            # Blocked, disallowed or broken: fall back to what the search engine told us.
            if url in seed_info:
                info = seed_info[url]
                add({
                    "title": info["title"],
                    "url": url,
                    "summary": info["body"],
                    "links": [],
                    "depth": depth,
                    "type": resource_type(url) or "Page",
                    "language": "",
                    "relevance": relevance_score(keywords, info["title"], url, info["body"]),
                    "source": "search",
                })
            pause()
            continue

        content_type = response.headers.get("Content-Type", "").lower()
        header_language = language_code(response.headers.get("Content-Language", ""))
        kind = resource_type(url, content_type)
        if kind is None:
            response.close()
            pause()
            continue

        if kind != "Page" and "html" not in content_type:
            # A file (PDF or video): record it without downloading the whole thing.
            if language and header_language and header_language != language:
                skipped_language += 1
                response.close()
                pause()
                continue
            # Seeds get their search title and snippet; other files use their file name.
            title = file_name(url)
            summary = f"{kind} file{size_text(response)}"
            if url in seed_info:
                title = seed_info[url]["title"]
                summary += ". " + seed_info[url]["body"]
            # Only the title, address and summary are known (the file wasn't downloaded).
            score = relevance_score(keywords, title, url, summary)
            if off_topic(score, depth):
                skipped_off_topic += 1
                response.close()
                pause()
                continue
            add({
                "title": title,
                "url": url,
                "summary": summary,
                "links": [],
                "depth": depth,
                "type": kind,
                "language": header_language,
                "relevance": score,
                "source": "page",
            })
            response.close()
            pause()
            continue

        # Download the HTML. Reading the body can still fail partway through.
        try:
            body = response.content
        except requests.RequestException as e:
            print(f"Failed: {url} -> {e}")
            pause()
            continue

        # Pass raw bytes so BeautifulSoup decodes the page with its own charset.
        # response.url is the final address after any redirects.
        title, summary, links, page_lang, text = parse_page(body, response.url)
        page_lang = page_lang or header_language

        # Wrong language: skip the page and don't follow its links (they'd mostly
        # lead to more pages in that language).
        if language and page_lang and page_lang != language:
            skipped_language += 1
            pause()
            continue

        # Off topic (only checked for pages found by following links): skip the page
        # and don't follow its links either.
        score = relevance_score(keywords, title, response.url, summary, text)
        if off_topic(score, depth):
            skipped_off_topic += 1
            pause()
            continue

        add({
            "title": title,
            "url": url,
            "summary": summary,
            "links": links,
            "depth": depth,
            "type": kind,
            "language": page_lang,
            "relevance": score,
            "source": "page",
        })

        # Queue this page's links, but only for normal pages (a video page's links
        # are mostly other videos), only if we haven't hit the depth limit, and
        # not for sites that are already full. Links whose address contains topic
        # words go first, so menus and "Jobs" pages don't use up a site's slots.
        # sorted() keeps the page's own order for links with the same score.
        if kind == "Page" and depth < max_depth:
            for link in sorted(links, key=lambda link: url_score(keywords, link), reverse=True):
                if link not in visited and not site_is_full(link):
                    queue.append((link, depth + 1))

        pause()

    message = f"Collected {len(results)} resources from {len(per_site)} websites."
    if skipped_off_topic:
        message += f" Skipped {skipped_off_topic} off-topic pages."
    if skipped_language:
        message += f" Skipped {skipped_language} pages in other languages."
    if stopped():
        on_status("Stopped. " + message)
    else:
        on_status("Done. " + message)
    return results


if __name__ == "__main__":
    # Demonstrate a small crawl.
    pages = crawl("python web scraping", max_pages=10)
    print("Pages collected:", len(pages))
