import requests

HEADERS = {"User-Agent": "Rabbit Hole Web Crawler"}

def fetch_page(url):
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code != 200:
            print(f"Bad URL: {url} -> status {response.status_code}")
            return None
        return response
    except requests.RequestException as e:
        print(f"Failed: {url} -> {e}")
        return None
    
if __name__ == "__main__":
    r = fetch_page("https://www.python.org/123456")
    if r is None:
        print("Page not Working!!!")
    else:
        print(r.status_code)
        print(r.headers.get("Content-Type"))