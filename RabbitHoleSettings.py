"""Save and load Rabbit Hole's settings (API keys) in the user's Windows profile.

The file lives in %APPDATA%\\Rabbit Hole\\settings.json, NOT in the project folder,
so API keys can never be committed to GitHub by accident. The .exe uses the same file.
"""

import json
import os

SETTINGS_FOLDER = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Rabbit Hole")
SETTINGS_FILE = os.path.join(SETTINGS_FOLDER, "settings.json")

# Every setting with its default value.
DEFAULTS = {
    "brave_api_key": "",
    "youtube_api_key": "",
}


def load_settings():
    """Return the saved settings, with defaults for anything missing.

    A missing or damaged file just gives the defaults, so the app always starts.
    """
    settings = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as file:
            saved = json.load(file)
        if isinstance(saved, dict):
            settings.update({key: saved[key] for key in DEFAULTS if key in saved})
    except (OSError, ValueError):
        pass
    return settings


def save_settings(settings):
    """Write the settings to the settings file (creating the folder if needed)."""
    os.makedirs(SETTINGS_FOLDER, exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
        json.dump({key: settings.get(key, default) for key, default in DEFAULTS.items()},
                  file, indent=2)


if __name__ == "__main__":
    print("Settings file:", SETTINGS_FILE)
    current = load_settings()
    print({key: ("(set)" if value else "(empty)") for key, value in current.items()})
