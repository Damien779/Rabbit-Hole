"""Score how well a page matches the user's topic (0.0 = not at all, 1.0 = perfectly)."""

import re
from collections import Counter
from urllib.parse import unquote, urlsplit

# Small words that say nothing about the topic (English, Spanish, French, German),
# plus words people add to find a resource type ("pdf", "youtube"): a page about
# the topic shouldn't need to contain them.
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in", "into",
    "is", "it", "of", "on", "or", "the", "to", "what", "with", "your", "you", "about",
    "de", "la", "el", "en", "y", "para", "con", "los", "las", "un", "una", "del", "por",
    "que", "como", "le", "les", "des", "du", "et", "pour", "avec", "comment",
    "der", "die", "das", "und", "für", "mit", "ein", "eine", "wie", "zu", "von",
    "pdf", "youtube", "video", "videos",
}

# Words that describe the kind of resource more than the subject ("python web
# scraping TUTORIAL"). They still count, but only half as much, so a page like
# "Tutorials Point - Apps on Google Play" can't match on "tutorial" alone.
GENERIC_WORDS = {
    "tutorial", "tutorials", "guide", "guides", "learn", "learning", "course", "courses",
    "introduction", "intro", "beginner", "beginners", "basics", "example", "examples",
    "tips", "best", "complete", "free", "online", "step",
}
GENERIC_IMPORTANCE = 0.5

# How strongly a topic word counts depending on where it's found. Each word
# scores only its best place, so a word in the title scores 3 whether or not
# it's also in the body.
TITLE_WEIGHT = 3
URL_WEIGHT = 2
SUMMARY_WEIGHT = 2

# The body text counts by how often a word appears, because menus and footers
# mention lots of words once: 5+ times scores 1, 2-4 times scores 0.5.
TEXT_MANY = (5, 1.0)
TEXT_FEW = (2, 0.5)


def words_in(text):
    """Return the lowercase words in a piece of text ("Web-Scraping 101" -> web, scraping, 101)."""
    return re.findall(r"[^\W_]+", text.lower())


def topic_keywords(topic):
    """Return the meaningful words of a topic, like ["python", "web", "scraping"]."""
    words = words_in(topic)
    keywords = [word for word in words if word not in STOP_WORDS]
    # If every word was a stop word, use them all rather than nothing.
    keywords = keywords or words
    # Remove repeats but keep the order.
    return list(dict.fromkeys(keywords))


def stem(word):
    """Shorten long words so related forms match: "scraping" -> "scrap" (scrape, scraper)."""
    return word[:5] if len(word) > 6 else word


def count_matches(word_counts, keyword):
    """Return how many times words starting with the keyword's stem appear."""
    root = stem(keyword)
    return sum(count for word, count in word_counts.items() if word.startswith(root))


def address_words(url):
    """Return the words in a URL's site and path, leaving out the query string.

    The query string often repeats where you came from (?next=/tutorials/web-scraping/),
    which would make a sign-in page look relevant.
    """
    parts = urlsplit(url)
    return Counter(words_in(unquote(parts.netloc + " " + parts.path)))


def relevance_score(keywords, title, url, summary, text=""):
    """Return how well a page matches the topic keywords, from 0.0 to 1.0.

    Args:
        keywords: The topic's words from topic_keywords().
        title: The page title.
        url: The page address (its words count too, like /python-web-scraping/).
        summary: The page summary or search snippet.
        text: The page's visible text ("" if it wasn't downloaded).
    """
    if not keywords:
        return 1.0

    title_words = Counter(words_in(title))
    url_words = address_words(url)
    summary_words = Counter(words_in(summary))
    text_words = Counter(words_in(text))

    total = 0.0
    best_possible = 0.0
    for keyword in keywords:
        importance = GENERIC_IMPORTANCE if keyword in GENERIC_WORDS else 1.0

        # The keyword's best place (0 if it doesn't appear at all).
        best = 0.0
        if count_matches(title_words, keyword):
            best = TITLE_WEIGHT
        elif count_matches(url_words, keyword):
            best = URL_WEIGHT
        elif count_matches(summary_words, keyword):
            best = SUMMARY_WEIGHT
        else:
            times = count_matches(text_words, keyword)
            if times >= TEXT_MANY[0]:
                best = TEXT_MANY[1]
            elif times >= TEXT_FEW[0]:
                best = TEXT_FEW[1]

        total += importance * best
        best_possible += importance * TITLE_WEIGHT
    return total / best_possible


def url_score(keywords, url):
    """Return how many topic keywords appear in a link's address.

    Used to follow the most promising links first: /python-web-scraping-guide/
    beats /jobs/ or /login.
    """
    url_words = address_words(url)
    return sum(1 for keyword in keywords if count_matches(url_words, keyword))


if __name__ == "__main__":
    # Demonstrate scoring a few made-up pages for one topic.
    keywords = topic_keywords("python web scraping tutorial")
    print("Keywords:", keywords)
    examples = [
        ("Web Scraping with Python: A Complete Tutorial", "https://example.com/python-web-scraping/",
         "Learn to scrape websites with Requests and Beautiful Soup.", ""),
        ("Beautiful Soup Documentation", "https://www.crummy.com/software/BeautifulSoup/bs4/doc/",
         "Beautiful Soup is a Python library for pulling data out of HTML.",
         "python " * 20 + "web scraping " * 3),
        ("Sign-In – Real Python", "https://realpython.com/account/login/?next=/tutorials/web-scraping/",
         "Sign in to your account.", "python tutorials web"),
        ("Job-a-Thon", "https://www.geeksforgeeks.org/jobathon/",
         "Hiring challenge for developers.", "apply now jobs python developers"),
    ]
    for title, url, summary, text in examples:
        print(f"{relevance_score(keywords, title, url, summary, text):.0%}  {title}")
