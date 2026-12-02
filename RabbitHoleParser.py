"""Parse fetched HTML into a page title, summary, and normalized links."""

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from RabbitHoleFetcher import fetch_page


def parse_page(html, base_url):
    """Extract a page title, meta-description summary, and absolute link URLs.

    Args:
        html: Raw HTML returned for the page.
        base_url: URL used to resolve relative links in the document.

    Returns:
        A tuple containing the page title, summary, and list of resolved links.
    """
    # Parse the response body into a searchable HTML document.
    soup = BeautifulSoup(html, "html.parser")

    # Use the document title when available; otherwise provide a clear fallback.
    if soup.title is not None:
        title = soup.title.string
    else:
        title = "No title"

    # Search for the conventional meta description used by many pages as a summary.
    meta = soup.find("meta", attrs={"name": "description"})
    if meta is not None:
        summary = meta.get("content")
    else:
        summary = "No summary"

    # Collect every valid anchor href and convert each one to an absolute URL.
    links = []
    for tag in soup.find_all("a", href=True):
        # Resolve relative paths against the page URL rather than assuming a domain.
        full_url = urljoin(base_url, tag.get("href"))
        links.append(full_url)

    return title, summary, links


if __name__ == "__main__":
    # Demonstrate fetching the site and parsing its HTML with a known base URL.
    response = fetch_page("https://www.python.org")
    if response is not None:
        title, summary, links = parse_page(response.text, "https://www.python.org")
        print("Links found:", len(links))
        print(links[:5])  # Limit sample output to the first five discovered links.