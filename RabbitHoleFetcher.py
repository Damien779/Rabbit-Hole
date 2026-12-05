"""Fetch web pages for the Rabbit Hole web crawler, respecting robots.txt."""

from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests

# Identify the crawler honestly, with a link so site owners can see what it is.
HEADERS = {"User-Agent": "RabbitHole/1.0 (+https://github.com/Damien779/Rabbit-Hole)"}

# One parsed robots.txt per site, so each site's rules are downloaded only once.
_robots_cache = {}


def allowed_by_robots(url):
    """Return True if the site's robots.txt lets this crawler fetch the URL.

    A missing or unreachable robots.txt allows everything. A 401 or 403 on
    robots.txt itself means "no crawling", the same rule Python's own parser uses.
    """
    parts = urlsplit(url)
    site = f"{parts.scheme}://{parts.netloc}"

    if site not in _robots_cache:
        rules = RobotFileParser()
        try:
            response = requests.get(site + "/robots.txt", headers=HEADERS, timeout=10)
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


def fetch_page(url):
    """Fetch a URL and return its HTTP response only for allowed, successful requests.

    The request uses stream=True, so the body isn't downloaded until something
    reads response.content. Callers that skip the body (PDFs, video files)
    should call response.close().

    Args:
        url: The absolute URL of the web page to retrieve.

    Returns:
        The requests response object when the server returns status 200.
        Returns None when robots.txt disallows the URL, for HTTP errors, or
        for request failures.
    """
    if not allowed_by_robots(url):
        print(f"Skipped: {url} -> disallowed by robots.txt")
        return None

    try:
        response = requests.get(url, headers=HEADERS, timeout=10, stream=True)
        if response.status_code != 200:
            print(f"Bad URL: {url} -> status {response.status_code}")
            response.close()
            return None
        return response
    except requests.RequestException as e:
        print(f"Failed: {url} -> {e}")
        return None


if __name__ == "__main__":
    # Demonstrate fetching a deliberately invalid Python website path.
    response = fetch_page("https://www.python.org/123456")
    if response is None:
        print("Page not Working!!!")
    else:
        print(response.status_code)
        print(response.headers.get("Content-Type"))
        response.close()
