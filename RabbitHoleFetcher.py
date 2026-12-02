"""Fetch web pages for the Rabbit Hole web crawler."""

import requests

# Identify the crawler in outbound HTTP requests and reuse the settings for all fetches.
HEADERS = {"User-Agent": "Rabbit Hole Web Crawler"}


def fetch_page(url):
    """Fetch a URL and return its HTTP response only for successful requests.

    Args:
        url: The absolute URL of the web page to retrieve.

    Returns:
        The requests response object when the server returns status 200.
        Returns None for HTTP errors or request failures.
    """
    try:
        # Send a bounded HTTP request with crawler identification headers.
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code != 200:
            print(f"Bad URL: {url} -> status {response.status_code}")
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