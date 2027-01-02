"""The category system — the single source of truth for how activity is labeled.

Every rollup and coaching run records ``TAXONOMY_VERSION`` alongside its category
minutes. When this file changes in a way that shifts labels, bump the version so
cross-day comparisons can detect (and refuse to trust) stale categorizations
computed under an older taxonomy.
"""

from __future__ import annotations

# Bump whenever the category set or the categorize() rules change materially.
TAXONOMY_VERSION = 4

# The canonical category set. Order is display priority (roughly value-descending).
CATEGORIES: tuple[str, ...] = (
    "Coding",
    "AI",
    "Comms",
    "Design",
    "Docs",
    "Browsing",
    "Other",
)

# App-name substring → category. First match wins; browsers are handled separately.
_APP_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Coding", ("code", "ghostt", "ghostty", "term", "vim", "nvim", "jetbrains", "pycharm", "intellij", "node", "cursor")),
    ("Comms", ("slack", "discord", "mail", "thunderbird", "signal", "telegram", "zoom", "beeper", "whatsapp")),
    ("Docs", ("obsidian", "notion", "libre", "writer", "zathura", "okular", "office")),
    ("Design", ("figma", "blender", "gimp", "inkscape", "krita")),
)

_BROWSER_KEYS: tuple[str, ...] = ("chrome", "chromium", "firefox", "brave", "vivaldi", "safari", "arc", "opera")

# Browser window-title substring → category. Checked in order; first match wins.
_TITLE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Comms", ("meet -", "google meet", "zoom", "teams meeting", "slack call")),
    ("AI", ("claude", "chatgpt", "gemini", "copilot")),
    ("Coding", ("github", "gitlab", "pull request", "localhost:", "vercel", "netlify")),
    ("Design", ("figma", "webflow", "canva", "framer", "excalidraw")),
    ("Docs", ("notion", "confluence", "docs.google", "google docs", "wikipedia")),
    ("Comms", ("gmail", "outlook", "linear", "jira", "asana")),
)


def categorize(app: str, title: str = "") -> str:
    """Map an (app, window-title) pair to one of CATEGORIES.

    Non-browser apps categorize by app name alone. Browsers sub-categorize by
    window title (a Meet tab is Comms, a Claude tab is AI, a GitHub tab is Coding),
    falling back to "Browsing" when no title rule matches.
    """
    a = app.lower()
    t = title.lower()

    for name, keys in _APP_RULES:
        if any(k in a for k in keys):
            return name

    is_browser = any(k in a for k in _BROWSER_KEYS)
    if is_browser:
        if t:
            for name, keys in _TITLE_RULES:
                if any(k in t for k in keys):
                    return name
        return "Browsing"

    return "Other"
