"""Rabbit Hole: search the web, videos, news, images and books for any topic.

Run this file to open the app. Each tab searches the first time you open it for
a topic, so one search doesn't fire off five requests at once (search engines
limit how many requests they accept in a short time). "Load more" gets the next
page for the tab you're on. Optional API keys (Settings) make results fuller and
more dependable; they're stored by RabbitHoleSettings.py outside the project.
"Deep dive" opens a web page or news result and lists the related pages it links
to (RabbitHoleDeepDive.py), in its own window.

Searches and preview pictures are downloaded in background threads so the window
stays responsive. tkinter widgets may only be touched from the main thread, so
the threads put their news on a queue and the window checks it every 100 ms.
"""

import csv
import io
import os
import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import requests
from PIL import Image, ImageTk

from RabbitHoleDeepDive import deep_dive
from RabbitHoleSearch import (HEADERS, SEARCHES, SearchError, clean_domain, test_brave_key,
                              test_youtube_key)
from RabbitHoleSettings import SETTINGS_FILE, load_settings, save_settings

# Where to get each API key (opened from the Settings window).
BRAVE_KEY_URL = "https://api-dashboard.search.brave.com/"
YOUTUBE_KEY_URL = "https://console.cloud.google.com/apis/library/youtube.googleapis.com"

APP_NAME = "Rabbit Hole"
ICON_FILE = "rabbit_hole.ico"
POLL_MS = 100           # how often the window checks for news from background threads

# Search settings.
LANGUAGES = {
    "Any": None, "English": "en", "Spanish": "es", "French": "fr", "German": "de",
    "Italian": "it", "Portuguese": "pt", "Dutch": "nl", "Polish": "pl",
    "Russian": "ru", "Japanese": "ja", "Korean": "ko", "Chinese": "zh",
}
RESULT_COUNTS = ("10", "20", "30", "50")
MAX_EXTRA_PAGES = 2     # extra pages Load more fetches by itself when a page adds almost nothing
TIME_LIMITS = {"Any time": None, "Past day": "d", "Past week": "w",
               "Past month": "m", "Past year": "y"}
# "Search in" choices for the Web tab: menu name -> kind of place.
PLACES = {"Everywhere": None, "Forums and Q&A": "forums", "Wikipedia": "wikipedia",
          "Custom site...": "site"}
# Tabs whose results are web pages, so Deep dive can follow their links.
DIVE_TABS = ("Web", "News")

# Each tab's table columns: (key, heading, width, stretches when the window grows).
# The key is a result field ("title", "source", "date") or a key in result["details"].
TAB_COLUMNS = {
    "Web": (("title", "Title", 600, True), ("source", "Site", 240, False)),
    "Videos": (("title", "Title", 430, True), ("source", "Channel", 180, False),
               ("Length", "Length", 70, False), ("Views", "Views", 100, False),
               ("date", "Published", 100, False)),
    "News": (("title", "Title", 520, True), ("source", "Source", 220, False),
             ("date", "Date", 100, False)),
    "Images": (("title", "Title", 520, True), ("source", "Site", 220, False),
               ("Size", "Size", 110, False)),
    "Books": (("title", "Title", 430, True), ("source", "Author", 200, False),
              ("date", "Year", 60, False), ("E-book", "E-book", 200, False)),
}

PREVIEW_SIZE = (280, 200)          # largest preview picture (width, height)
IMAGE_PREVIEW_SIZE = (360, 260)    # images get a bigger preview

# Red and black color scheme.
BG_COLOR = "#121212"        # window background (near-black)
PANEL_COLOR = "#1E1E1E"     # tables, text boxes and fields
BORDER_COLOR = "#333333"
TEXT_COLOR = "#EDEDED"      # main text (off-white)
MUTED_COLOR = "#8C8C8C"     # secondary text
ACCENT_COLOR = "#C62828"    # buttons, selection, headings
ACCENT_HOVER = "#E53935"
ACCENT_PRESSED = "#8E1B1B"
LINK_COLOR = "#FF5C5C"      # clickable links (lighter red so they read on black)
FONT = ("Segoe UI", 10)

# Text for the Instructions window: (heading, body) pairs.
# The Settings window's "How do I get these keys?" link jumps to this section.
KEYS_HELP_HEADING = "Getting the API keys (step by step)"
HELP_SECTIONS = [
    ("Searching",
     "Type a topic and press Search (or Enter). Results are split into tabs: Web, Videos, "
     "News, Images and Books. The tab you're on searches right away; each other tab "
     "searches the first time you open it. That way one search doesn't send five requests "
     "at once, which keeps the search engines from limiting you. Each tab shows how many "
     "results it found, like \"Videos (20)\", and the status bar says where they came from.\n\n"
     "Load more: gets the next page of results for the tab you're on and adds them to the "
     "list (results already shown aren't repeated). It's grayed out when there are no more."),
    ("Search in (Web tab)",
     "The \"in\" menu next to the topic chooses where the Web tab searches:\n"
     "  Everywhere = the whole web (the default)\n"
     "  Forums and Q&A = only Reddit, Stack Overflow and the other Stack Exchange sites "
     "(Super User, Server Fault, Ask Ubuntu...) and Quora: good for real people's answers "
     "and discussions\n"
     "  Wikipedia = Wikipedia articles, using Wikipedia's own search (in the chosen "
     "Language's Wikipedia), with a short intro and a picture\n"
     "  Custom site... = type any website, like realpython.com or docs.python.org\n\n"
     "It only changes the Web tab; Videos, News, Images and Books search as usual. Pick a "
     "place, then press Search. Forums and custom sites work best with a Brave API key "
     "(Settings), because the free engines often ignore the \"only these sites\" request "
     "when they're busy."),
    ("Search settings",
     "Language: prefer results in that language (the search engines use that language's "
     "region; books are filtered by language).\n\n"
     "Results: how many results each tab asks for (10, 20, 30 or 50). Sometimes fewer "
     "come back.\n\n"
     "Time: only results from the past day, week, month or year. It applies to Web, News, "
     "Images and Videos (videos support up to \"Past month\"). Books ignore it.\n\n"
     "Change a setting, then press Search again to use it."),
    ("API keys (Settings)",
     "Rabbit Hole works without any setup, using free search engines. But those engines "
     "limit how many searches you can make, so results can be short or missing when you "
     "search a lot. Free API keys make results fuller and more dependable:\n\n"
     "Brave Search API key: used for Web, News and Images (and Videos if there's no YouTube "
     "key). Brave gives $5 of free credit every month, which is about 1,000 searches.\n"
     "YouTube Data API key: used for Videos, with real lengths, views and dates. Free, "
     "about 100 video searches a day.\n\n"
     "Click Settings, paste the keys in, press Test keys to check them, then Save. The next "
     "section explains how to get each key. Keys are stored on this PC only (in your Windows "
     "profile, not the project folder). If a key stops working (wrong key, or the free "
     "amount is used up), Rabbit Hole falls back to the free engines and the status bar "
     "says why."),
    (KEYS_HELP_HEADING,
     "You only need to do this once. Each key takes about 5 minutes. You can add just one "
     "of them; Rabbit Hole uses whichever keys it has.\n\n"
     "BRAVE SEARCH API KEY (Web, News, Images, and Videos without a YouTube key)\n"
     "  1. Open Settings and click \"Get a Brave Search API key\" (or go to "
     "api-dashboard.search.brave.com).\n"
     "  2. Click Sign up. Enter your email and a password, then click the link in the "
     "confirmation email Brave sends you.\n"
     "  3. Log in and open Plans (or Subscriptions). Choose the Search plan and click "
     "Subscribe.\n"
     "  4. Enter a credit card. Brave requires one even for the free credit, to stop "
     "abuse. Every month includes $5 of free credit (about 1,000 searches), and Brave says "
     "the card isn't charged while you stay within it. To be safe, leave automatic "
     "top-ups (auto-reload) off.\n"
     "  5. Open API Keys and click Add API key (any name, like \"Rabbit Hole\").\n"
     "  6. Copy the key, paste it into the Brave box in Settings, and press Test keys.\n\n"
     "YOUTUBE DATA API KEY (Videos)\n"
     "  1. Open Settings and click \"Get a YouTube Data API key\" (or go to "
     "console.cloud.google.com). Sign in with any Google account. No card is needed.\n"
     "  2. Create a project: click the project picker at the top of the page, then New "
     "project. Name it \"Rabbit Hole\" and click Create. Make sure it's selected in the "
     "picker afterwards.\n"
     "  3. Go to APIs & Services > Library, search for \"YouTube Data API v3\", open it "
     "and click Enable.\n"
     "  4. Go to APIs & Services > Credentials, click Create credentials, then API key. "
     "If Google asks what data you'll use, choose Public data. Don't set up OAuth or the "
     "\"Google Auth Platform\": Rabbit Hole doesn't need it.\n"
     "  5. Recommended: click the new key, under API restrictions choose Restrict key, "
     "tick YouTube Data API v3, and Save. Then the key only works for YouTube searches.\n"
     "  6. Copy the key, paste it into the YouTube box in Settings, and press Test keys.\n\n"
     "When both show a ✔, press Save, then Search again.\n\n"
     "Keep your keys private: don't post them online or share them. Anyone with your "
     "Brave key can use your credit. If a key leaks, delete it on the same website and "
     "make a new one."),
    ("The tabs",
     "Web: web pages, with the site each one is on.\n"
     "Videos: mostly YouTube, with the channel, length, views and publish date. Without "
     "keys, when free video search is busy, Rabbit Hole finds YouTube videos through the "
     "web search engines instead. Those show the title, channel and thumbnail, but no "
     "length, views or date.\n"
     "News: news articles, with the news outlet and date.\n"
     "Images: pictures, with the site they're on and their size.\n"
     "Books: from Open Library, with authors, first publish year, pages and whether "
     "there's a free or borrowable e-book. If Open Library is down, Rabbit Hole tries "
     "Google Books, then the Internet Archive (the details say which one was used)."),
    ("Looking at a result",
     "Click a result to see it below the table: a preview picture (video thumbnail, image "
     "or book cover), the title, its web address, extra details and a summary. Drag the "
     "bar between the table and the details to give either one more room.\n\n"
     "Double-click a result, or click the red web address, to open it in your browser. "
     "For images, \"Open full-size image\" opens just the picture.\n\n"
     "Click a column heading to sort by it (an arrow shows which one). Click it again to "
     "reverse the order."),
    ("Deep dive (Web and News tabs)",
     "Found a good page? Select it and press Deep dive (or right-click it). Rabbit Hole "
     "opens that page, checks the links on it, and shows the linked pages that match your "
     "topic in a new window, best matches first. Relevance is how well a page matches your "
     "topic words: 100% means every word is in its title.\n\n"
     "It checks up to 40 links and keeps up to 15 pages (at most 4 from any one website), "
     "skipping sign-in, sharing and legal pages. It waits a moment between visits to the "
     "same website and obeys each site's robots.txt (the file where sites say what "
     "automated visitors may open), so a dive takes about half a minute. Press Stop to "
     "end it early; what it found so far stays.\n\n"
     "Some sites block automated visitors, so a dive can come back empty. In the Deep dive "
     "window, click a page to see its summary, double-click it to open it, or press "
     "Export... to save the list."),
    ("Exporting",
     "Export... saves the results of the tab you're on, in the table's current order:\n"
     "  CSV = opens in Excel or Google Sheets\n"
     "  Markdown (.md) = a list of clickable links, good for notes"),
    ("If a search finds nothing",
     "The free search engines limit how many searches can be made in a short time. If a "
     "tab says nothing was found or the engines aren't answering, wait a few minutes and "
     "press Search again, or add API keys in Settings. Specific topics work best: \"python "
     "web scraping tutorial\" finds better results than \"python\"."),
]


def resource_path(name):
    """Return the full path to a file shipped with the app.

    When running as a PyInstaller .exe, bundled files are unpacked into a
    temporary folder stored in sys._MEIPASS; otherwise they sit next to this file.
    """
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def field(result, key):
    """Return a result's value for a table column: a top-level field or a detail."""
    if key in result:
        return result[key]
    return result["details"].get(key, "")


def sort_value(text):
    """How to sort a column value: numbers and times ("1,234", "12:09") by size, text A to Z."""
    plain = text.replace(",", "").strip()
    if re.fullmatch(r"\d+(:\d+)*", plain):
        total = 0
        for part in plain.split(":"):      # "1:02:03" -> 3723 seconds
            total = total * 60 + int(part)
        return (0, total, "")
    return (1, 0, plain.lower())           # text sorts after numbers


def apply_theme(root):
    """Style every widget in the red and black color scheme.

    ttk widgets are styled through ttk.Style. The "clam" theme is used because,
    unlike the native Windows theme, it lets us change button and field colors.
    Classic tk widgets (Text, the combobox's drop-down list) don't use ttk
    styles, so their colors are set directly or with option_add.
    """
    root.configure(bg=BG_COLOR)
    root.option_add("*TCombobox*Listbox.background", PANEL_COLOR)
    root.option_add("*TCombobox*Listbox.foreground", TEXT_COLOR)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_COLOR)
    root.option_add("*TCombobox*Listbox.selectForeground", "white")

    style = ttk.Style(root)
    style.theme_use("clam")

    # "." is the root style: every ttk widget starts from these settings.
    style.configure(".", background=BG_COLOR, foreground=TEXT_COLOR, font=FONT,
                    bordercolor=BORDER_COLOR, darkcolor=BG_COLOR, lightcolor=BG_COLOR,
                    troughcolor=BG_COLOR, focuscolor=ACCENT_COLOR,
                    selectbackground=ACCENT_COLOR, selectforeground="white")
    style.map(".", foreground=[("disabled", MUTED_COLOR)])

    style.configure("TButton", background=ACCENT_COLOR, foreground="white",
                    bordercolor=ACCENT_PRESSED, padding=(12, 4), font=("Segoe UI", 10, "bold"))
    style.map("TButton",
              background=[("disabled", "#3A3A3A"), ("pressed", ACCENT_PRESSED), ("active", ACCENT_HOVER)],
              foreground=[("disabled", MUTED_COLOR)])

    for widget in ("TEntry", "TCombobox"):
        style.configure(widget, fieldbackground=PANEL_COLOR, foreground=TEXT_COLOR,
                        insertcolor=TEXT_COLOR, arrowcolor=TEXT_COLOR, background=PANEL_COLOR,
                        bordercolor=BORDER_COLOR, lightcolor=PANEL_COLOR, darkcolor=PANEL_COLOR)
        style.map(widget,
                  fieldbackground=[("readonly", PANEL_COLOR), ("disabled", BG_COLOR)],
                  bordercolor=[("focus", ACCENT_COLOR)],
                  lightcolor=[("focus", ACCENT_COLOR)],
                  selectbackground=[("readonly", PANEL_COLOR)],
                  selectforeground=[("readonly", TEXT_COLOR)])

    # Tabs: dark when not selected, red when selected.
    style.configure("TNotebook", background=BG_COLOR, borderwidth=0, tabmargins=(0, 4, 0, 0))
    style.configure("TNotebook.Tab", background=PANEL_COLOR, foreground=TEXT_COLOR,
                    bordercolor=BORDER_COLOR, padding=(16, 6), font=("Segoe UI", 10, "bold"))
    style.map("TNotebook.Tab",
              background=[("selected", ACCENT_COLOR), ("active", "#2A2A2A")],
              foreground=[("selected", "white")],
              lightcolor=[("selected", ACCENT_COLOR)])

    style.configure("Treeview", background=PANEL_COLOR, fieldbackground=PANEL_COLOR,
                    foreground=TEXT_COLOR, bordercolor=BORDER_COLOR, rowheight=24)
    style.map("Treeview", background=[("selected", ACCENT_COLOR)],
              foreground=[("selected", "white")])
    style.configure("Treeview.Heading", background="#000000", foreground=ACCENT_HOVER,
                    bordercolor=BORDER_COLOR, font=("Segoe UI", 10, "bold"), relief="flat")
    style.map("Treeview.Heading", background=[("active", "#000000")])

    style.configure("Vertical.TScrollbar", background="#2A2A2A", troughcolor=BG_COLOR,
                    bordercolor=BG_COLOR, arrowcolor=TEXT_COLOR)
    style.map("Vertical.TScrollbar", background=[("active", ACCENT_COLOR)])

    style.configure("TCheckbutton", background=BG_COLOR, foreground=TEXT_COLOR,
                    indicatorbackground=PANEL_COLOR, indicatorforeground="white",
                    focuscolor=BG_COLOR)
    style.map("TCheckbutton", background=[("active", BG_COLOR)],
              indicatorbackground=[("selected", ACCENT_COLOR)])

    style.configure("Sash", sashthickness=6, gripcount=0, background=BORDER_COLOR)
    style.configure("Title.TLabel", font=("Segoe UI", 12, "bold"), foreground=TEXT_COLOR)
    style.configure("Link.TLabel", foreground=LINK_COLOR)
    style.configure("Muted.TLabel", foreground=MUTED_COLOR)
    style.configure("Message.TLabel", foreground=MUTED_COLOR, font=("Segoe UI", 11),
                    background=PANEL_COLOR, padding=(16, 14))
    style.configure("Preview.TLabel", background=PANEL_COLOR, foreground=MUTED_COLOR,
                    anchor="center")
    style.configure("Status.TLabel", background="#000000", foreground=MUTED_COLOR)


class SearchTab:
    """One tab: its table, its results, and which search it has shown."""

    def __init__(self, name, frame, table, message):
        self.name = name
        self.frame = frame
        self.table = table
        self.message = message        # label shown instead of results ("Searching...")
        self.results = []
        self.searched = None          # the search settings these results are for
        self.next_cursor = None       # how to get the next page ("Load more"), or None
        self.extra_pages = 0          # pages fetched automatically for the last Load more
        self.source = ""              # where the results came from, for the status bar
        self.sort_column = None       # column key the table is sorted by (None = search order)
        self.sort_descending = False


class RabbitHoleApp:
    """The main window: search bar, result tabs, details pane and status bar."""

    def __init__(self, root):
        self.root = root
        self.tabs = {}                    # tab name -> SearchTab
        self.search = None                # current search settings (topic, language, count, time)
        self.pending = []                 # (tab name, load more?) waiting for their search to run
        self.worker = None                # the background search thread
        self.running = None               # name of the tab whose search is running (or None)
        self.messages = queue.Queue()     # background threads -> window
        self.previews = {}                # picture URL -> PhotoImage (None = couldn't load)
        self.loading_previews = set()
        self.preview_photo = None         # keeps the shown picture from being garbage-collected
        self.help_window = None           # the Instructions window, while it's open
        self.help_text = None             # its text box (to scroll to a section)
        self.settings_window = None       # the Settings window, while it's open
        self.keys = load_settings()       # saved API keys ("" when not set)

        root.title(APP_NAME)
        root.geometry("1100x740")
        root.minsize(820, 580)
        try:
            root.iconbitmap(resource_path(ICON_FILE))
        except tk.TclError:
            pass  # no icon file: keep the default icon rather than crash
        apply_theme(root)   # before any widgets are created

        # Build the status bar first so it keeps its space when the window shrinks.
        self.build_status_bar()
        self.build_search_bar()
        self.paned = ttk.PanedWindow(root, orient="vertical")
        self.paned.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.build_tabs()
        self.build_details()

        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.after(POLL_MS, self.poll_messages)
        self.topic_entry.focus_set()

    # ----- Building the window -------------------------------------------------

    def build_status_bar(self):
        self.status_var = tk.StringVar(value="Type a topic and press Search.")
        ttk.Label(self.root, textvariable=self.status_var, style="Status.TLabel",
                  anchor="w", padding=(10, 4)).pack(side="bottom", fill="x")

    def build_search_bar(self):
        # Row 1: topic, Search, Instructions and Settings. The buttons are packed first
        # (on the right) so they always get their space; the topic box fills the rest.
        bar = ttk.Frame(self.root, padding=(10, 10, 10, 6))
        bar.pack(fill="x")
        ttk.Button(bar, text="Settings", command=self.open_settings).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Instructions", command=self.open_instructions).pack(side="right", padx=(6, 0))
        self.search_button = ttk.Button(bar, text="Search", command=self.start_search)
        self.search_button.pack(side="right")

        # "in [Everywhere]": where the Web tab searches. The website box only shows
        # when "Custom site..." is picked.
        place_frame = ttk.Frame(bar)
        place_frame.pack(side="right", padx=(0, 12))
        ttk.Label(place_frame, text="in").pack(side="left", padx=(0, 4))
        self.place_var = tk.StringVar(value="Everywhere")
        place_box = ttk.Combobox(place_frame, textvariable=self.place_var, values=list(PLACES),
                                 state="readonly", width=17)
        place_box.pack(side="left")
        place_box.bind("<<ComboboxSelected>>", self.on_place_changed)
        self.site_var = tk.StringVar()
        self.site_entry = ttk.Entry(place_frame, textvariable=self.site_var, width=18)
        self.site_entry.bind("<Return>", self.start_search)

        ttk.Label(bar, text="Topic:").pack(side="left")
        self.topic_var = tk.StringVar()
        self.topic_entry = ttk.Entry(bar, textvariable=self.topic_var, width=20)
        self.topic_entry.pack(side="left", fill="x", expand=True, padx=(4, 12))
        self.topic_entry.bind("<Return>", self.start_search)

        # Row 2: search settings on the left, Deep dive, Load more and Export on the right.
        bar = ttk.Frame(self.root, padding=(10, 0, 10, 4))
        bar.pack(fill="x")
        self.export_button = ttk.Button(bar, text="Export...", command=self.export)
        self.export_button.pack(side="right")
        self.more_button = ttk.Button(bar, text="Load more", command=self.load_more)
        self.more_button.pack(side="right", padx=(0, 6))
        self.more_button.state(["disabled"])
        self.dive_button = ttk.Button(bar, text="Deep dive", command=self.open_deep_dive)
        self.dive_button.pack(side="right", padx=(0, 6))
        self.dive_button.state(["disabled"])

        self.language_var = self.add_choice(bar, "Language:", list(LANGUAGES), "Any", 11)
        self.count_var = self.add_choice(bar, "Results:", RESULT_COUNTS, "20", 5)
        self.time_var = self.add_choice(bar, "Time:", list(TIME_LIMITS), "Any time", 11)

    def on_place_changed(self, event=None):
        """Show the website box only for "Custom site..."."""
        if PLACES[self.place_var.get()] == "site":
            self.site_entry.pack(side="left", padx=(6, 0))
            self.site_entry.focus_set()
        else:
            self.site_entry.pack_forget()

    def add_choice(self, bar, label, values, default, width):
        """Add a label and a read-only drop-down list to a bar; return its variable."""
        ttk.Label(bar, text=label).pack(side="left")
        variable = tk.StringVar(value=default)
        ttk.Combobox(bar, textvariable=variable, values=values, state="readonly",
                     width=width).pack(side="left", padx=(4, 14))
        return variable

    def build_tabs(self):
        self.notebook = ttk.Notebook(self.paned)
        self.paned.add(self.notebook, weight=3)

        for name, columns in TAB_COLUMNS.items():
            frame = ttk.Frame(self.notebook)
            self.notebook.add(frame, text=name)

            # Shown instead of the table while searching, or when there's nothing to show.
            message = ttk.Label(frame, style="Message.TLabel", anchor="w", justify="left")
            frame.bind("<Configure>", lambda event, label=message:
                       label.configure(wraplength=event.width - 40))

            table = ttk.Treeview(frame, columns=[column[0] for column in columns],
                                 show="headings", selectmode="browse")
            for key, heading, width, stretch in columns:
                # The default argument tab=name gives each lambda its own tab and column.
                table.heading(key, text=heading, anchor="w",
                              command=lambda tab=name, key=key: self.sort_by(tab, key))
                table.column(key, width=width, stretch=stretch, anchor="w")
            scrollbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
            table.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y")
            table.pack(side="left", fill="both", expand=True)
            table.bind("<<TreeviewSelect>>", self.show_details)
            table.bind("<Double-1>", self.open_selected)
            table.bind("<Button-3>", self.on_right_click)   # Button-3 = right mouse button

            self.tabs[name] = SearchTab(name, frame, table, message)
            self.show_message(name, "Type a topic and press Search.")

        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed)

    def build_details(self):
        frame = ttk.Frame(self.paned, padding=(0, 10, 0, 0))
        self.paned.add(frame, weight=2)

        # Preview picture on the left (a Label can show an image).
        self.preview = ttk.Label(frame, style="Preview.TLabel", width=34)
        self.preview.pack(side="left", fill="y", padx=(0, 14))

        info = ttk.Frame(frame)
        info.pack(side="left", fill="both", expand=True)
        self.detail_title = ttk.Label(info, style="Title.TLabel", justify="left")
        self.detail_title.pack(fill="x")
        self.detail_url = ttk.Label(info, style="Link.TLabel", cursor="hand2")
        self.detail_url.pack(fill="x", pady=(2, 0))
        self.detail_url.bind("<Button-1>", lambda event: self.open_url(self.detail_url.cget("text")))
        self.detail_image_link = ttk.Label(info, style="Link.TLabel", cursor="hand2",
                                           text="Open full-size image")
        self.detail_image_link.bind("<Button-1>", self.open_full_image)
        self.detail_meta = ttk.Label(info, style="Muted.TLabel", justify="left")
        self.detail_meta.pack(fill="x", pady=(4, 6))

        # Keep long titles and details wrapped to the width of the pane.
        info.bind("<Configure>", lambda event: (
            self.detail_title.configure(wraplength=event.width - 10),
            self.detail_meta.configure(wraplength=event.width - 10)))

        self.summary_text = tk.Text(info, height=5, wrap="word", relief="flat", font=FONT,
                                    background=PANEL_COLOR, foreground=TEXT_COLOR,
                                    padx=8, pady=6, highlightthickness=0)
        self.summary_text.pack(fill="both", expand=True)
        self.summary_text.configure(state="disabled")

        self.clear_details()

    # ----- Searching -----------------------------------------------------------

    def current_tab(self):
        return self.notebook.tab(self.notebook.select(), "text").split(" (")[0]

    def start_search(self, event=None):
        topic = self.topic_var.get().strip()
        if not topic:
            messagebox.showinfo(APP_NAME, "Type a topic to search for.", parent=self.root)
            return

        # Where the Web tab searches: (kind, website), like ("site", "realpython.com").
        place_kind = PLACES[self.place_var.get()]
        domain = ""
        if place_kind == "site":
            domain = clean_domain(self.site_var.get())
            if not domain:
                messagebox.showinfo(APP_NAME, "Type the website to search in, like realpython.com.",
                                    parent=self.root)
                self.site_entry.focus_set()
                return
            self.site_var.set(domain)   # show the cleaned-up address

        # The search settings, kept together. Results are only shown if they match.
        self.search = (topic, LANGUAGES[self.language_var.get()], int(self.count_var.get()),
                       TIME_LIMITS[self.time_var.get()], (place_kind, domain))
        self.pending.clear()
        for name, tab in self.tabs.items():
            tab.results = []
            tab.searched = None
            tab.next_cursor = None
            tab.source = ""
            tab.table.delete(*tab.table.get_children())
            self.notebook.tab(tab.frame, text=name)
            self.show_message(name, "Open this tab to search it.")
        self.clear_details()
        self.request_search(self.current_tab())

    def on_tab_changed(self, event=None):
        self.clear_details()
        self.show_details()   # the new tab may still have a result selected
        name = self.current_tab()
        if self.search is not None and self.tabs[name].searched != self.search:
            self.request_search(name)
        self.update_status()

    def is_busy(self, name):
        """True while a tab has a search waiting or running."""
        return self.running == name or any(waiting == name for waiting, _more in self.pending)

    def request_search(self, name, more=False):
        """Queue a search for a tab (it runs when no other search is running).

        more=True asks for the next page of results ("Load more") instead of the first.
        """
        if self.is_busy(name):
            return
        self.pending.append((name, more))
        if not more:
            self.show_message(name, f"Searching {name.lower()} for \"{self.search[0]}\"...")
        self.update_status()
        self.run_next_search()

    def load_more(self):
        name = self.current_tab()
        tab = self.tabs[name]
        if tab.next_cursor is not None:
            tab.extra_pages = 0   # see show_results: pages fetched automatically for this press
            self.request_search(name, more=True)

    def run_next_search(self):
        """Start the next waiting search, unless one is already running."""
        if self.running is not None or not self.pending:
            return
        name, more = self.pending.pop(0)
        cursor = self.tabs[name].next_cursor if more else None
        self.running = name
        # daemon=True: the thread won't keep the program alive after the window closes.
        # The thread gets a copy of the keys, so changing Settings mid-search is safe.
        self.worker = threading.Thread(target=self.run_search, daemon=True,
                                       args=(name, self.search, cursor, dict(self.keys)))
        self.worker.start()
        self.update_status()

    def run_search(self, name, search, cursor, keys):
        """Runs in a background thread. Never touch widgets here: use the queue."""
        topic, language, count, timelimit, place = search
        # "Search in" only applies to the Web tab.
        extra = {"place": place if place[0] else None} if name == "Web" else {}
        try:
            results, next_cursor, source = SEARCHES[name](
                topic, language=language, max_results=count, timelimit=timelimit,
                cursor=cursor, keys=keys, **extra)
            self.messages.put(("results", name, search, {
                "results": results, "next": next_cursor, "source": source,
                "more": cursor is not None}))
        except SearchError as e:
            self.messages.put(("error", name, search, {"text": str(e), "more": cursor is not None}))
        except Exception as e:
            self.messages.put(("error", name, search, {"text": f"Something went wrong: {e}",
                                                       "more": cursor is not None}))
        finally:
            self.messages.put(("done", None, None, None))

    def poll_messages(self):
        """Runs on the main thread every POLL_MS: handle what the background threads sent."""
        try:
            while True:
                kind, name, search, data = self.messages.get_nowait()
                if kind == "done":
                    self.running = None
                    self.run_next_search()
                    self.update_status()
                elif kind == "preview":
                    self.preview_loaded(name, data)
                elif kind == "keytest":
                    self.show_key_test(data)
                elif search != self.search:
                    continue   # results for an older search: ignore them
                elif kind == "results":
                    self.show_results(name, data)
                elif kind == "error":
                    if data["more"]:
                        # Loading more failed: keep what's shown and say why.
                        messagebox.showwarning(APP_NAME, data["text"], parent=self.root)
                    else:
                        self.tabs[name].searched = None   # opening the tab again retries
                        self.show_message(name, data["text"])
                    self.update_status()
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self.poll_messages)

    def show_results(self, name, data):
        tab = self.tabs[name]
        added = 0
        if data["more"]:
            # Add the new page, skipping anything already shown.
            seen = {result["url"] for result in tab.results}
            new = [result for result in data["results"] if result["url"] not in seen]
            tab.results += new
            added = len(new)
        else:
            tab.results = data["results"]
            tab.source = data["source"]
        tab.searched = self.search
        tab.next_cursor = data["next"]

        # The free engines' next page often repeats the last one. If a Load more brought
        # back almost nothing new, quietly fetch up to 2 more pages.
        if (data["more"] and added < 5 and tab.next_cursor is not None
                and tab.extra_pages < MAX_EXTRA_PAGES):
            tab.extra_pages += 1
            self.pending.append((name, True))   # runs as soon as this search finishes
        self.notebook.tab(tab.frame, text=f"{name} ({len(tab.results)})")
        if tab.results:
            self.hide_message(name)
            self.refresh_table(name)
        else:
            self.show_message(name, "Nothing found. Try different words, a different "
                                    "language, or a longer time range.")
        self.update_status()

    def update_status(self):
        """Update the status bar and the Load more button for the tab you're on."""
        name = self.current_tab()
        tab = self.tabs[name]
        busy = self.is_busy(name)
        if self.search is None:
            text = "Type a topic and press Search."
        elif busy and tab.searched == self.search:
            text = f"Loading more {name.lower()} results..."
        elif busy:
            text = f"Searching {name.lower()} for \"{self.search[0]}\"..."
        elif tab.searched == self.search:
            # For the Web tab, also say where it searched ("in Forums and Q&A").
            place_kind, domain = self.search[4]
            where = ""
            if name == "Web" and place_kind:
                where = " in " + (domain if place_kind == "site" else
                                  next(label for label, kind in PLACES.items() if kind == place_kind))
            if where == " in Wikipedia" and tab.source == "Wikipedia":
                where, source = "", "Wikipedia"   # avoid "in Wikipedia from Wikipedia"
            else:
                source = tab.source
            text = (f"{name}: {len(tab.results)} results for \"{self.search[0]}\"{where} "
                    f"from {source}.")
            if tab.next_cursor is not None:
                text += " Press Load more for more."
        else:
            text = f"{name}: no results. Press Search to try again."
        self.status_var.set(text)

        if tab.next_cursor is not None and not busy and tab.searched == self.search:
            self.more_button.state(["!disabled"])
        else:
            self.more_button.state(["disabled"])

    # ----- Tables --------------------------------------------------------------

    def show_message(self, name, text):
        """Hide a tab's table and show a message in its place."""
        tab = self.tabs[name]
        tab.message.configure(text=text)
        tab.message.pack(side="top", fill="x", before=tab.table)

    def hide_message(self, name):
        self.tabs[name].message.pack_forget()

    def refresh_table(self, name):
        """Fill a tab's table from its results, in the current sort order."""
        tab = self.tabs[name]
        tab.table.delete(*tab.table.get_children())
        rows = list(enumerate(tab.results))
        if tab.sort_column is not None:
            rows.sort(key=lambda row: sort_value(field(row[1], tab.sort_column)),
                      reverse=tab.sort_descending)
        keys = [column[0] for column in TAB_COLUMNS[name]]
        for index, result in rows:
            # The row's id is the result's position in tab.results, to look it up later.
            tab.table.insert("", "end", iid=str(index),
                             values=[field(result, key) for key in keys])

    def sort_by(self, name, key):
        """Sort a tab by a column; clicking the same heading again reverses the order."""
        tab = self.tabs[name]
        if tab.sort_column == key:
            tab.sort_descending = not tab.sort_descending
        else:
            tab.sort_column = key
            # Numbers people want biggest first; text A to Z.
            tab.sort_descending = key in ("Views", "date")

        # Show an arrow on the sorted column's heading.
        for column_key, heading, _width, _stretch in TAB_COLUMNS[name]:
            if column_key == key:
                heading += " ▼" if tab.sort_descending else " ▲"
            tab.table.heading(column_key, text=heading)
        self.refresh_table(name)

    def selected_result(self):
        tab = self.tabs[self.current_tab()]
        selection = tab.table.selection()
        if not selection:
            return None
        return tab.results[int(selection[0])]

    # ----- Details pane --------------------------------------------------------

    def clear_details(self):
        self.detail_title.configure(text="Select a result to see it here.")
        self.detail_url.configure(text="")
        self.detail_meta.configure(text="")
        self.detail_image_link.pack_forget()
        self.set_summary("")
        self.preview_photo = None
        self.preview.configure(image="", text="")
        self.update_dive_button()

    def set_summary(self, text):
        # A disabled Text widget can't be edited, so enable it just long enough to change it.
        self.summary_text.configure(state="normal")
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("1.0", text)
        self.summary_text.configure(state="disabled")

    def show_details(self, event=None):
        result = self.selected_result()
        if result is None:
            return
        self.detail_title.configure(text=result["title"])
        self.detail_url.configure(text=result["url"])

        # One line of facts: "Channel · 2026-09-05 · Length: 12:09 · Views: 1,234".
        facts = [result["source"], result["date"]]
        facts += [f"{key}: {value}" for key, value in result["details"].items()
                  if value and key != "Image"]
        self.detail_meta.configure(text="  ·  ".join(fact for fact in facts if fact))

        if result["kind"] == "Image" and result["details"].get("Image"):
            self.detail_image_link.pack(fill="x", after=self.detail_url)
        else:
            self.detail_image_link.pack_forget()

        self.set_summary(result["summary"] or "No summary.")
        self.show_preview(result["thumbnail"])
        self.update_dive_button()

    # ----- Preview pictures ----------------------------------------------------

    def show_preview(self, url):
        self.preview_photo = None
        if not url:
            self.preview.configure(image="", text="No preview")
        elif url in self.previews:
            self.display_preview(url)
        else:
            self.preview.configure(image="", text="Loading preview...")
            if url not in self.loading_previews:
                self.loading_previews.add(url)
                threading.Thread(target=self.download_preview, args=(url,), daemon=True).start()

    def download_preview(self, url):
        """Runs in a background thread: download a picture and send its bytes to the window."""
        try:
            response = requests.get(url, headers=HEADERS, timeout=10)
            response.raise_for_status()
            data = response.content
        except requests.RequestException:
            data = None
        self.messages.put(("preview", url, None, data))

    def preview_loaded(self, url, data):
        """Main thread: turn downloaded bytes into a picture, then show it if still selected."""
        self.loading_previews.discard(url)
        photo = None
        if data:
            try:
                picture = Image.open(io.BytesIO(data))
                picture.thumbnail(IMAGE_PREVIEW_SIZE)   # shrink, keeping its shape
                photo = picture
            except Exception:
                photo = None   # not a picture Pillow can read
        self.previews[url] = photo
        selected = self.selected_result()
        if selected is not None and selected["thumbnail"] == url:
            self.display_preview(url)

    def display_preview(self, url):
        picture = self.previews.get(url)
        if picture is None:
            self.preview.configure(image="", text="No preview")
            return
        result = self.selected_result()
        size = IMAGE_PREVIEW_SIZE if result and result["kind"] == "Image" else PREVIEW_SIZE
        shown = picture.copy()
        shown.thumbnail(size)
        # Tk forgets a picture as soon as Python does, so keep a reference to it.
        self.preview_photo = ImageTk.PhotoImage(shown)
        self.preview.configure(image=self.preview_photo, text="")

    # ----- Opening links -------------------------------------------------------

    def open_url(self, url):
        if url.startswith("http"):
            webbrowser.open(url)

    def open_selected(self, event=None):
        result = self.selected_result()
        if result is not None:
            self.open_url(result["url"])

    def open_full_image(self, event=None):
        result = self.selected_result()
        if result is not None:
            self.open_url(result["details"].get("Image", ""))

    # ----- Deep dive -----------------------------------------------------------

    def update_dive_button(self):
        """Deep dive works on a selected web page or news article."""
        if self.current_tab() in DIVE_TABS and self.selected_result() is not None:
            self.dive_button.state(["!disabled"])
        else:
            self.dive_button.state(["disabled"])

    def on_right_click(self, event):
        """Right-clicking a row selects it and starts a deep dive from it."""
        table = event.widget
        row = table.identify_row(event.y)   # the row under the mouse ("" if none)
        if row and self.current_tab() in DIVE_TABS:
            table.selection_set(row)
            self.open_deep_dive()

    def open_deep_dive(self):
        result = self.selected_result()
        if result is not None and self.current_tab() in DIVE_TABS:
            DeepDiveWindow(self, result, self.search[0])

    # ----- Export --------------------------------------------------------------

    def export(self):
        """Save the current tab's results as CSV or Markdown."""
        name = self.current_tab()
        tab = self.tabs[name]
        rows = [tab.results[int(row_id)] for row_id in tab.table.get_children()]
        if not rows:
            messagebox.showinfo(APP_NAME, f"There are no {name.lower()} results to export.",
                                parent=self.root)
            return
        path = self.save_results(rows, name, self.search[0], self.root)
        if path:
            self.status_var.set(f"Exported {len(rows)} {name.lower()} results to {path}")

    def save_results(self, rows, name, topic, parent):
        """Ask where to save, then write the rows as CSV or Markdown.

        Used by Export... here and in the Deep dive window. Returns the saved
        file's path, or None if the user cancelled or saving failed.
        """
        # Windows file names can't contain \ / : * ? " < > |
        safe_topic = re.sub(r'[\\/:*?"<>|]', "", topic).strip() or "results"
        path = filedialog.asksaveasfilename(
            parent=parent,
            title=f"Export {name.lower()} results",
            initialfile=f"Rabbit Hole - {safe_topic} - {name}.csv",
            defaultextension=".csv",
            filetypes=[("CSV spreadsheet", "*.csv"), ("Markdown", "*.md")],
        )
        if not path:
            return None  # the user pressed Cancel

        try:
            if path.lower().endswith(".md"):
                self.write_markdown(path, name, topic, rows)
            else:
                self.write_csv(path, rows)
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't save the file:\n\n{e}", parent=parent)
            return None
        return path

    def write_csv(self, path, rows):
        # One column per detail that any row has (Length, Views, Pages...).
        detail_keys = list(dict.fromkeys(key for result in rows for key in result["details"]))
        # utf-8-sig adds a marker so Excel shows characters like — and ™ correctly.
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["Type", "Title", "URL", "Source", "Date", "Summary"] + detail_keys)
            for result in rows:
                writer.writerow([result["kind"], result["title"], result["url"], result["source"],
                                 result["date"], result["summary"]]
                                + [result["details"].get(key, "") for key in detail_keys])

    def write_markdown(self, path, name, topic, rows):
        lines = [f"# Rabbit Hole: {topic} ({name})", ""]
        for result in rows:
            # Escape square brackets so titles don't break the [text](url) link syntax.
            title = result["title"].replace("[", "\\[").replace("]", "\\]")
            relevance = result["details"].get("Relevance", "")   # deep dive results
            if relevance:
                relevance += " relevant"
            facts = "  ·  ".join(fact for fact in (result["source"], result["date"], relevance)
                                 if fact)
            lines.append(f"- [{title}](<{result['url']}>)" + (f"  ·  {facts}" if facts else ""))
            if result["summary"]:
                lines.append(f"  {result['summary']}")
        with open(path, "w", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")

    # ----- Instructions --------------------------------------------------------

    def open_instructions(self, section=None):
        """Show the Instructions window (or bring it to the front if it's already open).

        section: a heading from HELP_SECTIONS to scroll to, like KEYS_HELP_HEADING.
        """
        if self.help_window is not None and self.help_window.winfo_exists():
            self.help_window.lift()
            self.help_window.focus_set()
            self.scroll_instructions(section)
            return

        window = tk.Toplevel(self.root)
        self.help_window = window
        window.title(f"{APP_NAME} - Instructions")
        window.configure(bg=BG_COLOR)
        window.geometry(f"620x560+{self.root.winfo_rootx() + 60}+{self.root.winfo_rooty() + 40}")
        window.minsize(420, 300)
        try:
            window.iconbitmap(resource_path(ICON_FILE))
        except tk.TclError:
            pass

        ttk.Button(window, text="Close", command=window.destroy).pack(side="bottom", pady=(0, 12))

        frame = ttk.Frame(window, padding=(12, 12, 12, 8))
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, wrap="word", relief="flat", font=FONT, background=PANEL_COLOR,
                       foreground=TEXT_COLOR, padx=16, pady=12, highlightthickness=0,
                       spacing1=2, spacing3=2, cursor="arrow")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)

        # Tags style parts of the text, like CSS classes.
        text.tag_configure("title", font=("Segoe UI", 15, "bold"), foreground=ACCENT_HOVER,
                           spacing3=8)
        text.tag_configure("heading", font=("Segoe UI", 11, "bold"), foreground=ACCENT_HOVER,
                           spacing1=12, spacing3=4)
        # Numbered steps get a hanging indent: wrapped lines line up after the number.
        text.tag_configure("step", lmargin1=8, lmargin2=26)
        text.tag_configure("subheading", font=("Segoe UI", 10, "bold"), spacing1=4)

        text.insert("end", f"How to use {APP_NAME}\n", "title")
        for heading, body in HELP_SECTIONS:
            # A mark is a named position in the text; it lets us scroll to this heading later.
            text.mark_set(heading, "end-1c")
            text.mark_gravity(heading, "left")   # stay before text inserted after it
            text.insert("end", heading + "\n", "heading")
            for line in body.split("\n"):
                if re.match(r"\s+\d+\.", line):            # "  1. Open Settings..."
                    text.insert("end", line.strip() + "\n", "step")
                elif re.match(r"[A-Z][A-Z ]{7,}", line):   # "BRAVE SEARCH API KEY (...)"
                    text.insert("end", line + "\n", "subheading")
                else:
                    text.insert("end", line + "\n")
        text.configure(state="disabled")   # read-only
        self.help_text = text

        window.bind("<Escape>", lambda event: window.destroy())
        window.focus_set()
        self.scroll_instructions(section)

    def scroll_instructions(self, section):
        """Scroll the Instructions window so a section's heading is at the top."""
        if section is not None:
            self.help_window.update_idletasks()   # lay the text out first so the scroll lands right
            self.help_text.yview(section)

    # ----- Settings (API keys) -------------------------------------------------

    def open_settings(self):
        """Show the Settings window, where the API keys are entered, tested and saved."""
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self.settings_window.lift()
            self.settings_window.focus_set()
            return

        window = tk.Toplevel(self.root)
        self.settings_window = window
        window.title(f"{APP_NAME} - Settings")
        window.configure(bg=BG_COLOR)
        window.geometry(f"640x500+{self.root.winfo_rootx() + 80}+{self.root.winfo_rooty() + 60}")
        window.resizable(False, False)
        window.transient(self.root)   # stays on top of the main window
        try:
            window.iconbitmap(resource_path(ICON_FILE))
        except tk.TclError:
            pass

        frame = ttk.Frame(window, padding=(20, 16))
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="API keys (optional)", style="Title.TLabel").pack(anchor="w")
        ttk.Label(frame, style="Muted.TLabel", wraplength=590, justify="left", text=(
            "Without keys, Rabbit Hole uses free search engines, which limit how many searches "
            "you can make. With keys, results are more complete and dependable. Both keys "
            "are free (Brave asks for a credit card to confirm who you are, but includes "
            "$5 of free searches every month).")).pack(anchor="w", pady=(4, 2))
        how_to = ttk.Label(frame, text="How do I get these keys? (step-by-step instructions)",
                           style="Link.TLabel", cursor="hand2")
        how_to.pack(anchor="w", pady=(0, 12))
        how_to.bind("<Button-1>", lambda event: self.open_instructions(KEYS_HELP_HEADING))

        self.brave_var = tk.StringVar(value=self.keys.get("brave_api_key", ""))
        self.youtube_var = tk.StringVar(value=self.keys.get("youtube_api_key", ""))
        key_entries = [
            self.add_key_field(frame, "Brave Search API key (Web, News, Images and Videos)",
                               self.brave_var, "Get a Brave Search API key", BRAVE_KEY_URL),
            self.add_key_field(frame, "YouTube Data API key (Videos)",
                               self.youtube_var, "Get a YouTube Data API key", YOUTUBE_KEY_URL),
        ]

        # Keys show as dots unless "Show keys" is ticked.
        show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text="Show keys", variable=show_var, command=lambda: [
            entry.configure(show="" if show_var.get() else "•") for entry in key_entries
        ]).pack(anchor="w", pady=(2, 8))

        self.key_test_var = tk.StringVar()
        ttk.Label(frame, textvariable=self.key_test_var, wraplength=590,
                  justify="left").pack(anchor="w", fill="x")
        ttk.Label(frame, style="Muted.TLabel", wraplength=590, justify="left",
                  text=f"Keys are saved on this PC only, in {SETTINGS_FILE} "
                       "(not in the project folder, so they never go to GitHub)."
                  ).pack(anchor="w", pady=(8, 0))

        buttons = ttk.Frame(frame)
        buttons.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=window.destroy).pack(side="right")
        ttk.Button(buttons, text="Save", command=self.save_keys).pack(side="right", padx=(0, 6))
        self.test_button = ttk.Button(buttons, text="Test keys", command=self.test_keys)
        self.test_button.pack(side="left")

        window.bind("<Escape>", lambda event: window.destroy())
        key_entries[0].focus_set()

    def add_key_field(self, parent, label, variable, link_text, link_url):
        """Add a labeled key box with a "get a key" link under it; return the box."""
        ttk.Label(parent, text=label).pack(anchor="w")
        entry = ttk.Entry(parent, textvariable=variable, show="•", width=70)
        entry.pack(anchor="w", fill="x", pady=(2, 2))
        link = ttk.Label(parent, text=link_text + " (free)", style="Link.TLabel", cursor="hand2")
        link.pack(anchor="w", pady=(0, 10))
        link.bind("<Button-1>", lambda event: webbrowser.open(link_url))
        return entry

    def test_keys(self):
        """Check the keys typed in the Settings window (in a background thread)."""
        brave, youtube = self.brave_var.get().strip(), self.youtube_var.get().strip()
        if not brave and not youtube:
            self.key_test_var.set("Type a key first.")
            return
        self.key_test_var.set("Testing...")
        self.test_button.state(["disabled"])

        def run():
            lines = []
            if brave:
                lines.append(test_brave_key(brave))
            if youtube:
                lines.append(test_youtube_key(youtube))
            self.messages.put(("keytest", None, None, lines))

        threading.Thread(target=run, daemon=True).start()

    def show_key_test(self, lines):
        """Main thread: show the key test results (✔ works, ✘ doesn't)."""
        if self.settings_window is None or not self.settings_window.winfo_exists():
            return
        self.test_button.state(["!disabled"])
        self.key_test_var.set("\n".join(("✔ " if works else "✘ ") + text for works, text in lines))

    def save_keys(self):
        """Save the keys; the next search uses them."""
        self.keys = {"brave_api_key": self.brave_var.get().strip(),
                     "youtube_api_key": self.youtube_var.get().strip()}
        try:
            save_settings(self.keys)
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't save the settings:\n\n{e}",
                                 parent=self.settings_window)
            return
        self.settings_window.destroy()
        self.status_var.set("Settings saved. Press Search to use them.")


class DeepDiveWindow:
    """A window that lists the related pages one result links to.

    Each window runs its own background thread (RabbitHoleDeepDive.deep_dive)
    and has its own queue, so several dives can run at once and closing one
    window stops only its dive.
    """

    COLUMNS = (("Relevance", "Relevance", 90, False), ("title", "Title", 520, True),
               ("source", "Site", 200, False))

    def __init__(self, app, start, topic):
        self.app = app
        self.start = start             # the result the dive starts from
        self.topic = topic
        self.results = []              # related pages, in the order they were found
        self.messages = queue.Queue()  # dive thread -> window
        self.stop_event = threading.Event()
        self.finished = False

        window = tk.Toplevel(app.root)
        self.window = window
        window.title(f"{APP_NAME} - Deep dive")
        window.configure(bg=BG_COLOR)
        window.geometry(f"900x620+{app.root.winfo_rootx() + 50}+{app.root.winfo_rooty() + 50}")
        window.minsize(620, 420)
        try:
            window.iconbitmap(resource_path(ICON_FILE))
        except tk.TclError:
            pass
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Escape>", lambda event: self.close())

        self.build()
        # daemon=True: the thread won't keep the program alive after the app closes.
        threading.Thread(target=self.run, daemon=True).start()
        window.after(POLL_MS, self.poll)

    def build(self):
        window = self.window

        # Header: which page the dive started from.
        header = ttk.Frame(window, padding=(14, 12, 14, 4))
        header.pack(fill="x")
        ttk.Label(header, text=f"Pages linked from this result that match \"{self.topic}\":",
                  style="Muted.TLabel").pack(anchor="w")
        start_title = ttk.Label(header, text=self.start["title"], style="Title.TLabel",
                                justify="left")
        start_title.pack(anchor="w", fill="x")
        start_link = ttk.Label(header, text=self.start["url"], style="Link.TLabel", cursor="hand2")
        start_link.pack(anchor="w", fill="x")
        start_link.bind("<Button-1>", lambda event: self.app.open_url(self.start["url"]))
        header.bind("<Configure>", lambda event: start_title.configure(wraplength=event.width - 10))

        # Bottom: status line and buttons (packed before the middle so they keep their space).
        buttons = ttk.Frame(window, padding=(14, 6, 14, 12))
        buttons.pack(side="bottom", fill="x")
        ttk.Button(buttons, text="Close", command=self.close).pack(side="right")
        self.export_button = ttk.Button(buttons, text="Export...", command=self.export)
        self.export_button.pack(side="right", padx=(0, 6))
        self.stop_button = ttk.Button(buttons, text="Stop", command=self.stop)
        self.stop_button.pack(side="left")
        self.status_var = tk.StringVar(value="Starting...")
        ttk.Label(buttons, textvariable=self.status_var, style="Muted.TLabel").pack(
            side="left", padx=(12, 0))

        # Middle: the table on top, the selected page's details below.
        paned = ttk.PanedWindow(window, orient="vertical")
        paned.pack(fill="both", expand=True, padx=14)

        frame = ttk.Frame(paned)
        paned.add(frame, weight=3)
        self.table = ttk.Treeview(frame, columns=[column[0] for column in self.COLUMNS],
                                  show="headings", selectmode="browse")
        for key, heading, width, stretch in self.COLUMNS:
            self.table.heading(key, text=heading, anchor="w")
            self.table.column(key, width=width, stretch=stretch, anchor="w")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.show_details)
        self.table.bind("<Double-1>", self.open_selected)

        details = ttk.Frame(paned, padding=(0, 8, 0, 0))
        paned.add(details, weight=1)
        self.detail_link = ttk.Label(details, style="Link.TLabel", cursor="hand2")
        self.detail_link.pack(anchor="w", fill="x")
        self.detail_link.bind("<Button-1>", self.open_selected)
        self.summary_text = tk.Text(details, height=4, wrap="word", relief="flat", font=FONT,
                                    background=PANEL_COLOR, foreground=TEXT_COLOR,
                                    padx=8, pady=6, highlightthickness=0)
        self.summary_text.pack(fill="both", expand=True, pady=(4, 0))
        self.set_summary("Click a page to see its summary. Double-click to open it.")

    # ----- The dive (background thread) ----------------------------------------

    def run(self):
        """Runs in a background thread. Never touch widgets here: use the queue."""
        try:
            message = deep_dive(
                self.start["url"], self.topic,
                on_result=lambda result: self.messages.put(("result", result)),
                on_status=lambda text: self.messages.put(("status", text)),
                stop_event=self.stop_event)
        except Exception as e:
            message = f"Something went wrong: {e}"
        self.messages.put(("done", message))

    def poll(self):
        """Main thread: show what the dive thread sent, every POLL_MS."""
        if not self.window.winfo_exists():
            return   # the window was closed: stop checking
        try:
            while True:
                kind, data = self.messages.get_nowait()
                if kind == "result":
                    self.add_result(data)
                elif kind == "status":
                    self.status_var.set(data)
                elif kind == "done":
                    self.finished = True
                    self.status_var.set(data)
                    self.stop_button.state(["disabled"])
        except queue.Empty:
            pass
        if not self.finished:
            self.window.after(POLL_MS, self.poll)

    # ----- The table -----------------------------------------------------------

    def add_result(self, result):
        """Add a related page, keeping the table sorted best match first."""
        self.results.append(result)
        index = str(len(self.results) - 1)   # the row id is the result's position in self.results
        # Find the first row with a lower relevance and insert before it.
        position = "end"
        for row, row_id in enumerate(self.table.get_children()):
            if self.results[int(row_id)]["relevance"] < result["relevance"]:
                position = row
                break
        self.table.insert("", position, iid=index,
                          values=[field(result, key) for key, *_rest in self.COLUMNS])

    def selected(self):
        selection = self.table.selection()
        return self.results[int(selection[0])] if selection else None

    def set_summary(self, text):
        self.summary_text.configure(state="normal")
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("1.0", text)
        self.summary_text.configure(state="disabled")

    def show_details(self, event=None):
        result = self.selected()
        if result is not None:
            self.detail_link.configure(text=result["url"])
            self.set_summary(result["summary"] or "No summary.")

    def open_selected(self, event=None):
        result = self.selected()
        if result is not None:
            self.app.open_url(result["url"])

    # ----- Buttons -------------------------------------------------------------

    def stop(self):
        self.stop_event.set()
        self.stop_button.state(["disabled"])
        self.status_var.set("Stopping...")

    def export(self):
        rows = [self.results[int(row_id)] for row_id in self.table.get_children()]
        if not rows:
            messagebox.showinfo(APP_NAME, "There are no related pages to export yet.",
                                parent=self.window)
            return
        path = self.app.save_results(rows, "Deep dive", self.topic, self.window)
        if path:
            self.status_var.set(f"Exported {len(rows)} pages to {path}")

    def close(self):
        self.stop_event.set()   # ends the dive thread at its next step
        self.window.destroy()


def main():
    root = tk.Tk()
    RabbitHoleApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
