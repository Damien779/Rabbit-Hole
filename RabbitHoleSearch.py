"""Search the web for a topic and return the results the crawler starts from."""

from ddgs import DDGS

# Search engines to ask. The library's default ("auto") also mixes in Wikipedia and
# Grokipedia as if they were search engines, and when the real engines are busy
# they can fill the whole result list, so they're left out on purpose.
BACKENDS = "duckduckgo, brave, mojeek, startpage, yahoo"

# Search region for each language code ("es-es" = Spain/Spanish). The region
# makes search engines prefer pages in that language.
REGIONS = {
    "en": "us-en", "es": "es-es", "fr": "fr-fr", "de": "de-de", "it": "it-it",
    "pt": "br-pt", "nl": "nl-nl", "pl": "pl-pl", "ru": "ru-ru", "ja": "jp-jp",
    "ko": "kr-kr", "zh": "cn-zh",
}


def search_topic(topic, max_results=10, language=None):
    """Search the web for a topic.

    Args:
        topic: The search terms entered by the user.
        max_results: The most results to ask for (the search may return fewer).
        language: A two-letter language code like "es", or None for any language.

    Returns:
        A list of result dictionaries with "title", "href" (URL) and "body"
        (snippet) keys. Returns an empty list if the search fails.
    """
    region = REGIONS.get(language, "us-en")
    urls = []
    try:
        results = DDGS().text(topic, region=region, backend=BACKENDS, max_results=max_results)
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
