"""Search the web for a topic and return the results the crawler starts from."""

from ddgs import DDGS


def search_topic(topic, max_results=10):
    """Search DuckDuckGo for a topic.

    Args:
        topic: The search terms entered by the user.
        max_results: The most results to ask for (the search may return fewer).

    Returns:
        A list of result dictionaries with "title", "href" (URL) and "body"
        (snippet) keys. Returns an empty list if the search fails.
    """
    urls = []
    try:
        results = DDGS().text(topic, max_results=max_results)
        for result in results:
            # Keep the whole result so the crawler can fall back to its title and snippet.
            urls.append(result)
    except Exception as e:
        print(f"Search failed for '{topic}' -> {e}")
    return urls


if __name__ == "__main__":
    # Demonstrate a search and print each result's URL.
    seeds = search_topic("python web scraping")
    print("Seeds found:", len(seeds))
    for result in seeds:
        print(result["href"])
