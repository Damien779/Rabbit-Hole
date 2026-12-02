from bs4 import BeautifulSoup
from RabbitHoleFetcher import fetch_page
from urllib.parse import urljoin

def parse_page(html, base_url):
    soup = BeautifulSoup(html, "html.parser")

    # Title: if the page has a <title>, use its text; otherwise "No title"
    if soup.title is not None:
        title = soup.title.string
    else:
        title = "No title"

    # Summary: find the meta description tag
    meta = soup.find("meta", attrs={"name": "description"})
    if meta is not None:
        summary = meta.get("content")
    else:
        summary = "No summary"
        
    links = []                        # start with an empty list
    for tag in soup.find_all("a", href=True):
        full_url = urljoin(base_url, tag.get("href"))
        links.append(full_url)        # add it to the list

    return title, summary, links

if __name__ == "__main__":
    r = fetch_page("https://www.python.org")
    if r is not None:
        title, summary, links = parse_page(r.text, "https://www.python.org")
        print("Links found:", len(links))
        print(links[:5])              # just the first 5