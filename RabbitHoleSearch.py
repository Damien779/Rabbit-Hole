"""Search the web for a topic and return seed URLs for the crawler."""

from ddgs import DDGS


def search_topic(topic, max_results=10):
    """Return a list of result URLs for the given topic."""
    urls = []
    try:
        results = DDGS().text(topic, max_results=max_results)   # (1) (2)
        for result in results:
            urls.append(result["href"])                   # (3) (4)
    except Exception as e:
        print(f"Search failed for '{topic}' -> {e}")
    return urls


if __name__ == "__main__":
    seeds = search_topic("python web scraping")
    print("Seeds found:", len(seeds))                   # (5)
    for url in seeds:
        print(url)