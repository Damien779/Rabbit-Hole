"""Crawl outward from search results, collecting page info one level deep."""

import time

from RabbitHoleSearch import search_topic
from RabbitHoleFetcher import fetch_page
from RabbitHoleParser import parse_page


def crawl(topic, max_depth=1, max_pages=30):
    """Search for a topic and crawl the results breadth-first.

    Args:
        topic: The search terms entered by the user.
        max_depth: How many levels of links to follow past the search results.
        max_pages: The most pages to collect before stopping.

    Returns:
        A list of dictionaries with "title", "url", "summary", "links" and "depth" keys.
    """
    # Seed the queue with (url, depth) tuples, and remember each search result's
    # title and snippet in case the site blocks the crawler.
    queue = []
    seed_info = {}
    for result in search_topic(topic):
        url = result["href"]
        queue.append((url, 0))
        seed_info[url] = result

    visited = set()
    results = []

    while queue and len(results) < max_pages:
        # Take the oldest item first so every depth-0 page is visited before depth 1 (BFS).
        url, depth = queue.pop(0)

        # Skip pages we've already been to.
        if url in visited:
            continue
        visited.add(url)

        response = fetch_page(url)
        if response is None:
            # Blocked or broken: fall back to what the search engine told us.
            if url in seed_info:
                info = seed_info[url]
                results.append({
                    "title": info["title"],
                    "url": url,
                    "summary": info["body"],
                    "links": [],
                    "depth": depth,
                })
                print(f"[{len(results)}] depth {depth}: {info['title']} (from search)")
            continue

        # Only parse HTML for now; PDFs and videos come in Step 5b-3.
        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type:
            continue

        # Pass raw bytes so BeautifulSoup decodes the page with its own charset.
        title, summary, links = parse_page(response.content, url)
        results.append({
            "title": title,
            "url": url,
            "summary": summary,
            "links": links,
            "depth": depth,
        })
        print(f"[{len(results)}] depth {depth}: {title}")

        # Queue this page's links, but only if we haven't hit the depth limit.
        if depth < max_depth:
            for link in links:
                queue.append((link, depth + 1))

        time.sleep(1)   # be polite: wait 1 second between requests

    return results


if __name__ == "__main__":
    # Demonstrate a small crawl.
    pages = crawl("python web scraping", max_pages=10)
    print("Pages collected:", len(pages))
