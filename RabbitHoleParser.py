"""Parse fetched HTML into a page title, summary, and normalized links."""

from urllib.parse import urljoin, urldefrag

from bs4 import BeautifulSoup

from RabbitHoleFetcher import fetch_page

# Links ending in these aren't resources (robots.txt, sitemaps, stylesheets, scripts).
SKIP_ENDINGS = ("robots.txt", ".xml", ".css", ".js")

# Longest summary to keep when it comes from the page's first paragraph.
MAX_SUMMARY = 300


def find_summary(soup):
    """Return the best short description of a page.

    Tries the meta description, then the Open Graph description (used for
    link previews on social media), then the first real paragraph of text.
    """
    for attrs in ({"name": "description"}, {"property": "og:description"}):
        meta = soup.find("meta", attrs=attrs)
        if meta is not None and meta.get("content"):
            return " ".join(meta.get("content").split())

    for paragraph in soup.find_all("p"):
        # split()/join collapses runs of spaces and line breaks into single spaces.
        text = " ".join(paragraph.get_text(" ").split())
        if len(text) >= 40:  # skip tiny paragraphs like "Share" or "Menu"
            if len(text) > MAX_SUMMARY:
                text = text[:MAX_SUMMARY - 3].rstrip() + "..."
            return text

    return "No summary"


def parse_page(html, base_url):
    """Extract a page title, summary, and absolute link URLs.

    Args:
        html: The page body (raw bytes, so BeautifulSoup can detect the charset).
        base_url: URL used to resolve relative links in the document.

    Returns:
        A tuple containing the page title, summary, and list of cleaned links.
    """
    # Parse the response body into a searchable HTML document.
    soup = BeautifulSoup(html, "html.parser")

    # Use the document title when available; get_text() never returns None,
    # and split()/join removes the line breaks and indentation some pages add.
    if soup.title is not None and soup.title.get_text().strip():
        title = " ".join(soup.title.get_text().split())
    else:
        title = "No title"

    summary = find_summary(soup)

    # Collect every valid anchor href and convert each one to an absolute URL.
    links = []
    for tag in soup.find_all("a", href=True):
        # Resolve relative paths against the page URL rather than assuming a domain.
        full_url = urljoin(base_url, tag.get("href"))

        # Strip the #fragment so the same page isn't counted twice.
        full_url = urldefrag(full_url).url

        # Skip anything that isn't a web link (mailto:, javascript:, etc.).
        if not full_url.startswith("http"):
            continue

        # Skip files that aren't resources.
        if full_url.endswith(SKIP_ENDINGS):
            continue

        # Only keep links we haven't already collected.
        if full_url not in links:
            links.append(full_url)

    return title, summary, links


if __name__ == "__main__":
    # Demonstrate fetching the site and parsing its HTML with a known base URL.
    response = fetch_page("https://www.python.org")
    if response is not None:
        title, summary, links = parse_page(response.content, "https://www.python.org")
        print("Title:", title)
        print("Summary:", summary)
        print("Links found:", len(links))
        print(links[:5])  # Limit sample output to the first five discovered links.
