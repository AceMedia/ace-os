"""Featured apps and search of the configured APT catalogue."""
import re
import subprocess

PACKAGE_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]{1,127}", re.ASCII)


def search_apt(text, limit=80):
    terms = text.strip().split()[:8]
    if not terms:
        return []
    result = subprocess.run(
        ["apt-cache", "search", "--", *(re.escape(term) for term in terms)],
        capture_output=True, text=True, check=True, timeout=15,
    )
    matches = []
    for line in result.stdout.splitlines():
        key, separator, description = line.partition(" - ")
        if separator and PACKAGE_NAME.fullmatch(key):
            matches.append((key, description))
    query = " ".join(terms).casefold()
    matches.sort(key=lambda item: (item[0] != query, not item[0].startswith(query), item[0]))
    return matches[:limit]

APPS = {
    "ace-os-media": ("Ace Media Player", "Local music, videos and dither visualisers", "ace-media"),
    "steam-installer": ("Steam", "Install Steam to manage games and Valve Proton. GE-Proton is an optional extra.", "steam"),
    "galculator": ("Calculator Plus", "Scientific calculator", "galculator"),
    "mousepad": ("Mousepad", "Tabbed plain-text editor", "mousepad"),
    "ristretto": ("Ristretto", "Image viewer", "ristretto"),
    "file-roller": ("Archive Manager", "Browse and extract archives", "file-roller"),
    "firefox-esr": ("Firefox ESR", "Web browser", "firefox-esr"),
    "blender": ("Blender", "3D modelling and animation", "blender"),
    "freecad": ("FreeCAD", "Parametric 3D CAD", "freecad"),
    "kdenlive": ("Kdenlive", "Multitrack video editor", "kdenlive"),
    "audacity": ("Audacity", "Audio recording and editing", "audacity"),
    "vlc": ("VLC", "Video, audio and network streams", "vlc"),
    "supertuxkart": ("SuperTuxKart", "Arcade kart racing", "supertuxkart"),
    "wesnoth": ("Battle for Wesnoth", "Turn-based fantasy strategy", "wesnoth"),
    "mpv": ("mpv", "Lightweight media player", "mpv"),
}

GAMES = ("steam-installer", "supertuxkart", "wesnoth")

MODULES = {
    "ace-os-media": "Ace Media Player",
    "ace-iga": "IGA browser",
    "ace-ge-proton": "GE-Proton setup",
    "ace-nexus": "Nexus Launcher",
}
