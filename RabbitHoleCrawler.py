"""Crawl outward from search results, collecting resources one level deep."""

import time
from urllib.parse import unquote, urlsplit

import requests

from RabbitHoleSearch import search_topic
from RabbitHoleFetcher import fetch_page
from RabbitHoleParser import parse_page

# Seconds to wait between requests, so no site gets hammered.
DELAY = 1

# Sites whose pages are videos even though they're served as HTML.
VIDEO_SITES = ("youtube.com", "youtu.be", "vimeo.com", "dailymotion.com")


def is_video_site(url):
    """Return True if the URL is on a video site (including subdomains like www.)."""
    host = urlsplit(url).netloc.lower()
    return any(host == site or host.endswith("." + site) for site in VIDEO_SITES)


def resource_type(url, content_type=""):
    """Classify a resource as "PDF", "Video" or "Page", or None if it isn't one.

    Args:
        url: The resource's address.
        content_type: The Content-Type header, lowercased ("" if unknown).
    """
    path = urlsplit(url).path.lower()
    if "application/pdf" in content_type or path.endswith(".pdf"):
        return "PDF"
    if content_type.startswith("video/") or is_video_site(url):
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
    print(f"depth {result['depth']} [{result['type']}] {result['title']}{note}")


def crawl(topic, max_depth=1, max_pages=30, on_result=None, on_status=None, stop_event=None):
    """Search for a topic and crawl the results breadth-first.

    Args:
        topic: The search terms entered by the user.
        max_depth: How many levels of links to follow past the search results.
        max_pages: The most resources to collect before stopping.
        on_result: Called with each result dictionary as soon as it's found.
        on_status: Called with short progress messages ("Searching...", "Done.").
        stop_event: A threading.Event; when it's set, the crawl stops early.

    Returns:
        A list of dictionaries with "title", "url", "summary", "links", "depth",
        "type" ("Page", "PDF" or "Video") and "source" ("page" or "search") keys.
    """
    if on_result is None:
        on_result = print_result
    if on_status is None:
        on_status = print

    results = []

    def add(result):
        results.append(result)
        on_result(result)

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
    for result in search_topic(topic):
        url = result["href"]
        queue.append((url, 0))
        seed_info[url] = result

    if not seed_info:
        on_status("The search returned no results.")
        return results
    on_status(f"Search found {len(seed_info)} results. Crawling...")

    visited = set()

    while queue and len(results) < max_pages and not stopped():
        # Take the oldest item first so every depth-0 page is visited before depth 1 (BFS).
        url, depth = queue.pop(0)

        # Skip pages we've already been to.
        if url in visited:
            continue
        visited.add(url)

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
                    "source": "search",
                })
            pause()
            continue

        content_type = response.headers.get("Content-Type", "").lower()
        kind = resource_type(url, content_type)
        if kind is None:
            response.close()
            pause()
            continue

        if kind != "Page" and "html" not in content_type:
            # A file (PDF or video): record it without downloading the whole thing.
            # Seeds get their search title and snippet; other files use their file name.
            title = file_name(url)
            summary = f"{kind} file{size_text(response)}"
            if url in seed_info:
                title = seed_info[url]["title"]
                summary += ". " + seed_info[url]["body"]
            add({
                "title": title,
                "url": url,
                "summary": summary,
                "links": [],
                "depth": depth,
                "type": kind,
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
        title, summary, links = parse_page(body, response.url)
        add({
            "title": title,
            "url": url,
            "summary": summary,
            "links": links,
            "depth": depth,
            "type": kind,
            "source": "page",
        })

        # Queue this page's links, but only for normal pages (a video page's links
        # are mostly other videos) and only if we haven't hit the depth limit.
        if kind == "Page" and depth < max_depth:
            for link in links:
                if link not in visited:
                    queue.append((link, depth + 1))

        pause()

    if stopped():
        on_status(f"Stopped. Collected {len(results)} resources.")
    else:
        on_status(f"Done. Collected {len(results)} resources.")
    return results


if __name__ == "__main__":
    # Demonstrate a small crawl.
    pages = crawl("python web scraping", max_pages=10)
    print("Pages collected:", len(pages))
