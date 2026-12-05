"""Rabbit Hole: search a topic, crawl the results, and browse what it finds.

Run this file to open the app. The crawl runs in a background thread so the
window stays responsive. tkinter widgets may only be touched from the main
thread, so the crawl thread puts its news on a queue and the window checks
that queue every 100 ms.
"""

import csv
import os
import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk
from urllib.parse import urlsplit

from RabbitHoleCrawler import crawl

APP_NAME = "Rabbit Hole"
TYPE_FILTERS = ("All", "Page", "PDF", "Video")

# Choices for "Per site": the most results to keep from any one website.
PER_SITE_CHOICES = [str(n) for n in range(1, 11)] + ["No limit"]

# Relevance filter: name shown in the menu -> lowest score kept for pages found by
# following links (search results are always kept).
# Tuned on a real crawl: tutorials on the topic scored 50-100%; app-store pages,
# YouTube channels, job boards and unrelated docs scored 0-33%.
RELEVANCE_LEVELS = {"Off": 0.0, "Loose": 0.25, "Normal": 0.4, "Strict": 0.6}

# Results table columns: (id, heading, width, stretches when the window grows).
COLUMNS = (
    ("type", "Type", 70, False),
    ("lang", "Lang", 55, False),
    ("score", "Score", 65, False),
    ("title", "Title", 470, True),
    ("site", "Site", 200, False),
    ("depth", "Depth", 60, False),
)

# Language picker: name shown in the menu -> two-letter code (None = any language).
LANGUAGES = {
    "Any": None, "English": "en", "Spanish": "es", "French": "fr", "German": "de",
    "Italian": "it", "Portuguese": "pt", "Dutch": "nl", "Polish": "pl",
    "Russian": "ru", "Japanese": "ja", "Korean": "ko", "Chinese": "zh",
}
POLL_MS = 100           # how often the window checks for news from the crawl thread
ICON_FILE = "rabbit_hole.ico"

# Red and black color scheme.
BG_COLOR = "#121212"        # window background (near-black)
PANEL_COLOR = "#1E1E1E"     # table, text boxes and fields
BORDER_COLOR = "#333333"
TEXT_COLOR = "#EDEDED"      # main text (off-white)
MUTED_COLOR = "#8C8C8C"     # "(from search)" rows, disabled text
ACCENT_COLOR = "#C62828"    # buttons, selection, headings
ACCENT_HOVER = "#E53935"
ACCENT_PRESSED = "#8E1B1B"
LINK_COLOR = "#FF5C5C"      # clickable URL (lighter red so it reads on black)
SEARCH_ROW_COLOR = MUTED_COLOR
FONT = ("Segoe UI", 10)

# Text for the Instructions window: (heading, body) pairs.
HELP_SECTIONS = [
    ("Searching",
     "Type a topic in the Topic box and press Search (or Enter). Rabbit Hole asks a search "
     "engine for pages about your topic, visits each one, then follows the links it finds "
     "on them. Results appear in the table as they're found, and the status bar at the "
     "bottom shows how far along the crawl is."),
    ("Depth and Max results",
     "Depth is how far to follow links past the search results:\n"
     "  0 = only the search results\n"
     "  1 = the search results plus the links on them (the default)\n"
     "  2 = one more level of links (slower, and the results wander further from your topic)\n\n"
     "Max results is when to stop: the crawl ends once this many resources are collected. "
     "Rabbit Hole waits 1 second between pages so it doesn't overload any website, so "
     "30 results takes about half a minute."),
    ("Language",
     "Pick a language before you search to get resources in that language. Rabbit Hole "
     "asks the search engines for results from that language's region, then checks each "
     "page's language and skips pages in other languages (and the links on them). The "
     "status bar says how many were skipped when the crawl ends.\n\n"
     "The Lang column shows each page's language code (EN, ES, FR...). \"?\" means the "
     "page doesn't say what language it's in; those pages are kept, so give them a quick "
     "look. Typing your topic in that language helps a lot: \"tutorial de python\" finds "
     "more Spanish pages than \"python tutorial\"."),
    ("Per site",
     "The most results to keep from any one website (3 by default). Without a limit, one "
     "big site can fill the whole list, because most links on a page point to the same "
     "site. Once a website has this many results, Rabbit Hole skips the rest of its pages "
     "without downloading them, which also makes the crawl faster.\n\n"
     "Subdomains count as the same website: docs.python.org and www.python.org are both "
     "python.org. That includes YouTube, so for a video search (\"learn python youtube\") "
     "raise Per site or choose \"No limit\".\n\n"
     "Choose 1 for the widest variety of websites, or \"No limit\" to dig deep into a "
     "single site. The status bar shows how many websites the results came from."),
    ("Relevance and the Score column",
     "Every result gets a Score from 0% to 100% for how well it matches your topic. Topic "
     "words in the title count the most, then words in the web address and summary. Words "
     "in the rest of the page only count if they appear several times (menus and footers "
     "mention lots of words once). Related word forms count too: \"scraping\" also matches "
     "\"scraper\" and \"scrape\". Small words like \"the\" and \"for\", and \"pdf\" or "
     "\"youtube\", are ignored, and general words like \"tutorial\" or \"guide\" count half "
     "as much as the subject.\n\n"
     "The Relevance setting decides how high a score a page found by following links "
     "needs to be kept:\n"
     "  Off = keep everything\n"
     "  Loose = 25% or more\n"
     "  Normal = 40% or more (the default)\n"
     "  Strict = 60% or more (fewer, more focused results)\n\n"
     "Search results are always kept, because the search engine already picked them. "
     "Rabbit Hole also follows the most promising links first (the ones with topic words "
     "in their address), so menus, sign-in and \"Jobs\" pages don't take a website's "
     "Per site slots. The status bar says how many off-topic pages were skipped."),
    ("Stop",
     "Press Stop to end a crawl early. Everything found so far stays in the table."),
    ("Resource types and the Show filter",
     "Each result has a Type:\n"
     "  Page = a normal web page (articles, tutorials, documentation)\n"
     "  PDF = a PDF document. It isn't downloaded; the summary shows its size when the "
     "website reports it.\n"
     "  Video = a YouTube, Vimeo or Dailymotion page, or a video file\n\n"
     "Use Show to list only one type. \"6 shown of 30\" means the filter is hiding the rest."),
    ("Reading a result",
     "Click a row to see its details underneath: the title, its web address, a short "
     "summary, and every link found on that page. Drag the bar between the table and the "
     "details to give either one more room.\n\n"
     "Double-click a row, or click the red web address, to open it in your browser. "
     "Double-click any link in the list to open that link.\n\n"
     "Click a column heading to sort by it (an arrow shows which one). Click it again to "
     "reverse the order. Sorting by Score puts the best matches on top."),
    ("\"(from search)\" results",
     "Some websites block crawlers, or ask them not to visit (in their robots.txt file). "
     "Rabbit Hole respects that and still lists the page, using the title and summary the "
     "search engine provided. These rows are gray, marked \"(from search)\", and have no links."),
    ("Exporting",
     "Export... saves the results that are currently shown (after the Show filter), in "
     "the table's current order:\n"
     "  CSV = opens in Excel or Google Sheets (includes Language and Score)\n"
     "  Markdown (.md) = a list of clickable links, good for notes"),
    ("Tips",
     "If a search finds nothing, wait a minute and try again. Search engines sometimes "
     "limit automated searches when several are run close together.\n\n"
     "Specific topics work best: \"python web scraping tutorial\" finds better resources "
     "than \"python\".\n\n"
     "Add \"pdf\" or \"youtube\" to your topic to find more of those types."),
]


def resource_path(name):
    """Return the full path to a file shipped with the app.

    When running as a PyInstaller .exe, bundled files are unpacked into a
    temporary folder stored in sys._MEIPASS; otherwise they sit next to this file.
    """
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def apply_theme(root):
    """Style every widget in the red and black color scheme.

    ttk widgets are styled through ttk.Style. The "clam" theme is used because,
    unlike the native Windows theme, it lets us change button and field colors.
    Classic tk widgets (Text, Listbox, the combobox's drop-down list) don't use
    ttk styles, so their colors are set with option_add before they're created.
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

    for field in ("TEntry", "TSpinbox", "TCombobox"):
        style.configure(field, fieldbackground=PANEL_COLOR, foreground=TEXT_COLOR,
                        insertcolor=TEXT_COLOR, arrowcolor=TEXT_COLOR, background=PANEL_COLOR,
                        bordercolor=BORDER_COLOR, lightcolor=PANEL_COLOR, darkcolor=PANEL_COLOR)
        style.map(field,
                  fieldbackground=[("readonly", PANEL_COLOR), ("disabled", BG_COLOR)],
                  bordercolor=[("focus", ACCENT_COLOR)],
                  lightcolor=[("focus", ACCENT_COLOR)],
                  selectbackground=[("readonly", PANEL_COLOR)],
                  selectforeground=[("readonly", TEXT_COLOR)])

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

    style.configure("Sash", sashthickness=6, gripcount=0, background=BORDER_COLOR)
    style.configure("Title.TLabel", font=("Segoe UI", 12, "bold"), foreground=TEXT_COLOR)
    style.configure("Link.TLabel", foreground=LINK_COLOR)
    style.configure("Status.TLabel", background="#000000", foreground=MUTED_COLOR)


class RabbitHoleApp:
    """The main window: search bar, results table, details pane and status bar."""

    def __init__(self, root):
        self.root = root
        self.results = []                 # every result from the current crawl
        self.topic = ""                   # topic of the current crawl (used for export)
        self.max_pages = 0
        self.messages = queue.Queue()     # crawl thread -> window
        self.stop_event = threading.Event()
        self.worker = None
        self.help_window = None           # the Instructions window, while it's open
        self.last_status = ""             # the crawl's most recent status message
        self.sort_column = None           # column id the table is sorted by (None = found order)
        self.sort_descending = False

        root.title(APP_NAME)
        root.geometry("1050x700")
        root.minsize(800, 520)
        try:
            root.iconbitmap(resource_path(ICON_FILE))
        except tk.TclError:
            pass  # no icon file: keep the default icon rather than crash
        apply_theme(root)   # before any widgets are created

        # Build the status bar first so it keeps its space when the window shrinks.
        self.build_status_bar()
        self.build_search_bar()
        self.build_filter_bar()
        self.paned = ttk.PanedWindow(root, orient="vertical")
        self.paned.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.build_results_table()
        self.build_details()

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(POLL_MS, self.poll_messages)
        self.topic_entry.focus_set()

    # ----- Building the window -------------------------------------------------

    def build_status_bar(self):
        self.status_var = tk.StringVar(value="Type a topic and press Search.")
        ttk.Label(self.root, textvariable=self.status_var, style="Status.TLabel",
                  anchor="w", padding=(10, 4)).pack(side="bottom", fill="x")

    def build_search_bar(self):
        # Row 1: topic and buttons. The buttons are packed first (on the right) so
        # they always get their space; the topic box stretches to fill the rest.
        bar = ttk.Frame(self.root, padding=(10, 10, 10, 6))
        bar.pack(fill="x")

        self.stop_button = ttk.Button(bar, text="Stop", command=self.stop_crawl)
        self.stop_button.pack(side="right", padx=(6, 0))
        self.stop_button.state(["disabled"])
        self.search_button = ttk.Button(bar, text="Search", command=self.start_crawl)
        self.search_button.pack(side="right")

        ttk.Label(bar, text="Topic:").pack(side="left")
        self.topic_var = tk.StringVar()
        self.topic_entry = ttk.Entry(bar, textvariable=self.topic_var, width=20)
        self.topic_entry.pack(side="left", fill="x", expand=True, padx=(4, 12))
        self.topic_entry.bind("<Return>", self.start_crawl)

        # Row 2: crawl settings (used by the next search).
        bar = ttk.Frame(self.root, padding=(10, 0, 10, 6))
        bar.pack(fill="x")

        # Read-only spinboxes: the arrows are the only way to change them,
        # so they always hold a valid value.
        ttk.Label(bar, text="Depth:").pack(side="left")
        self.depth_var = tk.StringVar(value="1")
        ttk.Spinbox(bar, from_=0, to=2, textvariable=self.depth_var, width=3,
                    state="readonly").pack(side="left", padx=(4, 12))

        ttk.Label(bar, text="Max results:").pack(side="left")
        self.pages_var = tk.StringVar(value="30")
        ttk.Spinbox(bar, from_=10, to=100, increment=10, textvariable=self.pages_var,
                    width=4, state="readonly").pack(side="left", padx=(4, 12))

        ttk.Label(bar, text="Per site:").pack(side="left")
        self.per_site_var = tk.StringVar(value="3")
        ttk.Spinbox(bar, values=PER_SITE_CHOICES, textvariable=self.per_site_var,
                    width=8, state="readonly", wrap=False).pack(side="left", padx=(4, 12))

        ttk.Label(bar, text="Language:").pack(side="left")
        self.language_var = tk.StringVar(value="Any")
        ttk.Combobox(bar, textvariable=self.language_var, values=list(LANGUAGES),
                     state="readonly", width=11).pack(side="left", padx=(4, 12))

        ttk.Label(bar, text="Relevance:").pack(side="left")
        self.relevance_var = tk.StringVar(value="Normal")
        ttk.Combobox(bar, textvariable=self.relevance_var, values=list(RELEVANCE_LEVELS),
                     state="readonly", width=8).pack(side="left", padx=(4, 0))

    def build_filter_bar(self):
        bar = ttk.Frame(self.root, padding=(10, 0, 10, 6))
        bar.pack(fill="x")

        ttk.Label(bar, text="Show:").pack(side="left")
        self.filter_var = tk.StringVar(value="All")
        type_box = ttk.Combobox(bar, textvariable=self.filter_var, values=TYPE_FILTERS,
                                state="readonly", width=8)
        type_box.pack(side="left", padx=(4, 12))
        type_box.bind("<<ComboboxSelected>>", lambda event: self.refresh_table())

        self.count_var = tk.StringVar()
        ttk.Label(bar, textvariable=self.count_var).pack(side="left")

        self.export_button = ttk.Button(bar, text="Export...", command=self.export)
        self.export_button.pack(side="right")
        self.export_button.state(["disabled"])
        ttk.Button(bar, text="Instructions", command=self.open_instructions).pack(side="right", padx=(0, 6))

    def build_results_table(self):
        frame = ttk.Frame(self.paned)
        self.paned.add(frame, weight=3)

        self.table = ttk.Treeview(frame, columns=[column[0] for column in COLUMNS],
                                  show="headings", selectmode="browse")
        for name, heading, width, stretch in COLUMNS:
            # Clicking a heading sorts by that column (the default argument
            # name=name gives each lambda its own column).
            self.table.heading(name, text=heading, anchor="w",
                               command=lambda name=name: self.sort_by(name))
            self.table.column(name, width=width, stretch=stretch, anchor="w")
        self.table.tag_configure("search", foreground=SEARCH_ROW_COLOR)

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)

        self.table.bind("<<TreeviewSelect>>", self.show_details)
        self.table.bind("<Double-1>", self.open_selected)

    def build_details(self):
        frame = ttk.Frame(self.paned, padding=(0, 8, 0, 0))
        self.paned.add(frame, weight=2)

        self.detail_title = ttk.Label(frame, style="Title.TLabel", justify="left")
        self.detail_title.pack(fill="x")

        self.detail_url = ttk.Label(frame, style="Link.TLabel", cursor="hand2")
        self.detail_url.pack(fill="x", pady=(2, 4))
        self.detail_url.bind("<Button-1>", lambda event: self.open_url(self.detail_url.cget("text")))

        # Keep long titles wrapped to the width of the pane.
        frame.bind("<Configure>", lambda event: self.detail_title.configure(wraplength=event.width - 10))

        self.summary_text = tk.Text(frame, height=4, wrap="word", relief="flat", font=FONT,
                                    background=PANEL_COLOR, foreground=TEXT_COLOR,
                                    padx=8, pady=6, highlightthickness=0)
        self.summary_text.pack(fill="x")
        self.summary_text.configure(state="disabled")

        self.links_label = ttk.Label(frame)
        self.links_label.pack(fill="x", pady=(6, 2))

        links_frame = ttk.Frame(frame)
        links_frame.pack(fill="both", expand=True)
        self.links_list = tk.Listbox(links_frame, height=6, activestyle="none", font=FONT,
                                     background=PANEL_COLOR, foreground=LINK_COLOR,
                                     selectbackground=ACCENT_COLOR, selectforeground="white",
                                     relief="flat", highlightthickness=0, borderwidth=0)
        links_scroll = ttk.Scrollbar(links_frame, orient="vertical", command=self.links_list.yview)
        self.links_list.configure(yscrollcommand=links_scroll.set)
        links_scroll.pack(side="right", fill="y")
        self.links_list.pack(side="left", fill="both", expand=True)
        self.links_list.bind("<Double-1>", self.open_link)

        self.clear_details()

    # ----- Running a crawl -----------------------------------------------------

    def start_crawl(self, event=None):
        if self.worker is not None and self.worker.is_alive():
            return  # a crawl is already running

        topic = self.topic_var.get().strip()
        if not topic:
            messagebox.showinfo(APP_NAME, "Type a topic to search for.", parent=self.root)
            return

        self.topic = topic
        self.max_pages = int(self.pages_var.get())
        depth = int(self.depth_var.get())
        language = LANGUAGES[self.language_var.get()]
        per_site = self.per_site_var.get()
        max_per_site = None if per_site == "No limit" else int(per_site)
        min_relevance = RELEVANCE_LEVELS[self.relevance_var.get()]

        self.results.clear()
        self.refresh_table()
        self.stop_event.clear()
        self.set_running(True)
        self.status_var.set(f"Searching for '{topic}'...")
        self.last_status = ""

        # daemon=True: the thread won't keep the program alive after the window closes.
        self.worker = threading.Thread(
            target=self.run_crawl,
            args=(topic, depth, self.max_pages, language, max_per_site, min_relevance),
            daemon=True)
        self.worker.start()

    def run_crawl(self, topic, depth, max_pages, language, max_per_site, min_relevance):
        """Runs in the background thread. Never touch widgets here: use the queue."""
        try:
            crawl(topic, max_depth=depth, max_pages=max_pages, language=language,
                  max_per_site=max_per_site, min_relevance=min_relevance,
                  on_result=lambda result: self.messages.put(("result", result)),
                  on_status=lambda message: self.messages.put(("status", message)),
                  stop_event=self.stop_event)
        except Exception as e:
            self.messages.put(("error", str(e)))
        finally:
            self.messages.put(("done", None))

    def poll_messages(self):
        """Runs on the main thread every POLL_MS: handle everything the crawl sent."""
        try:
            while True:
                kind, data = self.messages.get_nowait()
                if kind == "result":
                    self.add_result(data)
                elif kind == "status":
                    self.status_var.set(data)
                    self.last_status = data   # the crawl's final message is shown when it ends
                elif kind == "error":
                    messagebox.showerror(APP_NAME, f"The crawl stopped with an error:\n\n{data}",
                                         parent=self.root)
                elif kind == "done":
                    self.finish_crawl()
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self.poll_messages)

    def stop_crawl(self):
        self.stop_event.set()
        self.stop_button.state(["disabled"])
        self.status_var.set("Stopping...")

    def finish_crawl(self):
        self.set_running(False)
        found = len(self.results)
        # The crawl's own last message says how many were collected and skipped.
        if self.last_status:
            self.status_var.set(self.last_status)
        else:
            self.status_var.set(f"Done. {found} resources collected.")
        if not self.stop_event.is_set():
            if found == 0:
                messagebox.showwarning(
                    APP_NAME,
                    "Nothing was found.\n\nThe search may have returned no results. Search "
                    "engines sometimes limit automated searches, so wait a minute and try "
                    "again, or try a different topic.",
                    parent=self.root)

    def set_running(self, running):
        """Enable or disable controls while a crawl is running."""
        if running:
            self.search_button.state(["disabled"])
            self.topic_entry.state(["disabled"])
            self.export_button.state(["disabled"])
            self.stop_button.state(["!disabled"])
        else:
            self.search_button.state(["!disabled"])
            self.topic_entry.state(["!disabled"])
            self.stop_button.state(["disabled"])
            if self.results:
                self.export_button.state(["!disabled"])

    # ----- Results table -------------------------------------------------------

    def add_result(self, result):
        self.results.append(result)
        if self.matches_filter(result):
            if self.sort_column is None:
                self.insert_row(len(self.results) - 1, result)
            else:
                self.refresh_table()   # sorted: rebuild so the new row lands in its place
        self.update_count()
        self.status_var.set(f"Crawling... {len(self.results)} of {self.max_pages} collected")

    def matches_filter(self, result):
        choice = self.filter_var.get()
        return choice == "All" or result["type"] == choice

    def insert_row(self, index, result):
        title = result["title"]
        tags = ()
        if result["source"] == "search":
            title += "  (from search)"
            tags = ("search",)
        site = urlsplit(result["url"]).netloc.removeprefix("www.")
        # The row's id is the result's position in self.results, so we can look it up later.
        language = result["language"].upper() or "?"   # "?" = the page doesn't say
        score = f"{round(result['relevance'] * 100)}%"
        self.table.insert("", "end", iid=str(index), tags=tags,
                          values=(result["type"], language, score, title, site, result["depth"]))

    def refresh_table(self):
        """Rebuild the table from self.results, applying the type filter and sort order.

        The selected row stays selected if it's still shown.
        """
        selection = self.table.selection()
        self.table.delete(*self.table.get_children())

        rows = [(index, result) for index, result in enumerate(self.results)
                if self.matches_filter(result)]
        if self.sort_column is not None:
            rows.sort(key=lambda row: self.sort_key(row[1]), reverse=self.sort_descending)
        for index, result in rows:
            self.insert_row(index, result)

        self.update_count()
        if selection and self.table.exists(selection[0]):
            self.table.selection_set(selection[0])
        else:
            self.clear_details()

    def sort_key(self, result):
        """The value to sort a result by, for the current sort column."""
        keys = {
            "type": result["type"],
            "lang": result["language"],
            "score": result["relevance"],
            "title": result["title"].lower(),
            "site": urlsplit(result["url"]).netloc.removeprefix("www."),
            "depth": result["depth"],
        }
        return keys[self.sort_column]

    def sort_by(self, column):
        """Sort the table by a column; clicking the same heading again reverses the order."""
        if self.sort_column == column:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column = column
            # Best scores first; everything else A to Z / smallest first.
            self.sort_descending = column == "score"

        # Show an arrow on the sorted column's heading.
        for name, heading, _width, _stretch in COLUMNS:
            if name == column:
                heading += " ▼" if self.sort_descending else " ▲"
            self.table.heading(name, text=heading)
        self.refresh_table()

    def update_count(self):
        total = len(self.results)
        shown = len(self.table.get_children())
        self.count_var.set(f"{shown} shown of {total}" if total else "")

    def selected_result(self):
        selection = self.table.selection()
        if not selection:
            return None
        return self.results[int(selection[0])]

    # ----- Details pane --------------------------------------------------------

    def clear_details(self):
        self.detail_title.configure(text="Select a result to see its details.")
        self.detail_url.configure(text="")
        self.set_summary("")
        self.links_list.delete(0, "end")
        self.links_label.configure(text="Links on this page:")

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
        self.set_summary(result["summary"])

        self.links_list.delete(0, "end")
        for link in result["links"]:
            self.links_list.insert("end", link)
        count = len(result["links"])
        if count:
            self.links_label.configure(text=f"Links on this page ({count}), double-click to open:")
        else:
            self.links_label.configure(text="Links on this page: none collected")

    # ----- Opening links -------------------------------------------------------

    def open_url(self, url):
        if url.startswith("http"):
            webbrowser.open(url)

    def open_selected(self, event=None):
        result = self.selected_result()
        if result is not None:
            self.open_url(result["url"])

    def open_link(self, event=None):
        selection = self.links_list.curselection()
        if selection:
            self.open_url(self.links_list.get(selection[0]))

    # ----- Export --------------------------------------------------------------

    def export(self):
        """Save the results currently shown in the table as CSV or Markdown."""
        rows = [self.results[int(row_id)] for row_id in self.table.get_children()]
        if not rows:
            messagebox.showinfo(APP_NAME, "There are no results to export.", parent=self.root)
            return

        # Windows file names can't contain \ / : * ? " < > |
        safe_topic = re.sub(r'[\\/:*?"<>|]', "", self.topic).strip() or "results"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export results",
            initialfile=f"Rabbit Hole - {safe_topic}.csv",
            defaultextension=".csv",
            filetypes=[("CSV spreadsheet", "*.csv"), ("Markdown", "*.md")],
        )
        if not path:
            return  # the user pressed Cancel

        try:
            if path.lower().endswith(".md"):
                self.write_markdown(path, rows)
            else:
                self.write_csv(path, rows)
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't save the file:\n\n{e}", parent=self.root)
            return
        self.status_var.set(f"Exported {len(rows)} results to {path}")

    def write_csv(self, path, rows):
        # utf-8-sig adds a marker so Excel shows characters like — and ™ correctly.
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["Type", "Language", "Relevance", "Title", "URL", "Summary",
                             "Depth", "Source"])
            for result in rows:
                writer.writerow([result["type"], result["language"],
                                 f"{round(result['relevance'] * 100)}%", result["title"],
                                 result["url"], result["summary"], result["depth"],
                                 result["source"]])

    def write_markdown(self, path, rows):
        lines = [f"# Rabbit Hole: {self.topic}", ""]
        for result in rows:
            # Escape square brackets so titles don't break the [text](url) link syntax.
            title = result["title"].replace("[", "\\[").replace("]", "\\]")
            lines.append(f"- **{result['type']}**: [{title}](<{result['url']}>)")
            if result["summary"] and result["summary"] != "No summary":
                lines.append(f"  {result['summary']}")
        with open(path, "w", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")

    # ----- Instructions --------------------------------------------------------

    def open_instructions(self):
        """Show the Instructions window (or bring it to the front if it's already open)."""
        if self.help_window is not None and self.help_window.winfo_exists():
            self.help_window.lift()
            self.help_window.focus_set()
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

        text.insert("end", f"How to use {APP_NAME}\n", "title")
        for heading, body in HELP_SECTIONS:
            text.insert("end", heading + "\n", "heading")
            text.insert("end", body + "\n")
        text.configure(state="disabled")   # read-only

        window.bind("<Escape>", lambda event: window.destroy())
        window.focus_set()

    # ----- Closing -------------------------------------------------------------

    def on_close(self):
        self.stop_event.set()   # tell a running crawl to stop
        self.root.destroy()


def main():
    root = tk.Tk()
    RabbitHoleApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
