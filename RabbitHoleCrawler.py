"""Crawl outward from search results, collecting page info one level deep."""

import time

from RabbitHoleSearch import search_topic
from RabbitHoleFetcher import fetch_page
from RabbitHoleParser import parse_page


def crawl(topic, max_depth=1, max_pages=30):
    """Return a list of dictionaries describing the pages found for a topic."""
    # Seed the queue with search results; each item is a (url, depth) tuple.
    queue = []
    for url in search_topic(topic):
        queue.append((url, 0))

    visited = set()
    results = []

    while queue and len(results) < max_pages:
        url, depth = queue.pop(0)                               # (1)

        # Skip pages we've already been to.
        if url in visited:                                       # (2)
            continue
        visited.add(url)

        response = fetch_page(url)
        if response is None:                                       # (3)
            continue

        # Only parse HTML for now; PDFs and videos come in Step 5b.
        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type:
            continue

        title, summary, links = parse_page(response.content, url)    # (4)
        results.append({
            "title": title,
            "url": url,
            "summary": summary,
            "links": links,
            "depth": depth,
        })
        print(f"[{len(results)}] depth {depth}: {title}")

        # Queue this page's links, but only if we haven't hit the depth limit.
        if depth < max_depth:                                           # (5)
            for link in links:
                queue.append((link, depth + 1))                 # (6)

        time.sleep(1)   # be polite: wait 1 second between requests

    return results


if __name__ == "__main__":
    pages = crawl("python web scraping", max_pages=10)
    print("Pages collected:", len(pages))                         # (7)