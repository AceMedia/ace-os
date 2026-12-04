"""Shared installer profiles and the offline desktop application allowlist."""

from pathlib import Path

from desktop.catalogue import APPS as STORE_APPS

PROFILES = {
    "console": ("Command line", "Recommended for headless machines and terminal use."),
    "light": ("Ace Lite", "Recommended for low-memory computers."),
    "full": ("Ace Full", "Recommended for PCs and tablets."),
}

APPS = {
    "galculator": ("Calculator Plus", ("light", "full"), "A small desktop calculator."),
    "mousepad": ("Mousepad", ("light", "full"), "A lightweight editor for notes and code."),
    "ristretto": ("Ristretto", ("full",), "An image viewer for the full desktop."),
    "iga": ("IGA", ("full",), "Ace browser adapted from the uConsole Ops App."),
    "steam": ("Steam", ("full",), "Steam client with Valve Proton setup for Windows games."),
    "ge-proton": ("GE-Proton", ("full",), "Community compatibility tool for selected Steam games. Downloads on first use."),
    "nexus": ("Nexus Launcher", ("full",), "Optional Xbox PC launcher. Downloads on first use."),
    "firefox-esr": ("Firefox ESR", ("full",), "A browser for the full desktop."),
    **{key: (STORE_APPS[key][0], ("full",), STORE_APPS[key][1])
       for key in ("blender", "freecad", "kdenlive", "audacity")},
    **{key: (STORE_APPS[key][0], ("light", "full"), STORE_APPS[key][1])
       for key in ("vlc", "mpv")},
}

RECOMMENDED = {"console": (), "light": ("mousepad", "mpv"), "full": ("mousepad", "vlc")}


COMPANIONS = {
    "steam": {"ge-proton": "Optional fallback for games that need GE-Proton. Try Valve Proton first."},
    "kdenlive": {"audacity": "Edit and clean up audio for your video projects."},
    "audacity": {"kdenlive": "Pair with a video editor if your project includes video."},
    "blender": {"kdenlive": "Edit and assemble rendered clips in a video timeline."},
    "freecad": {"blender": "Prepare visualisations and renders of exported models."},
}


def recommendations(profile, selected, available):
    """Return opt-in suggestions with a reason for each app."""
    eligible = set(compatible(profile))
    available = set(available) & eligible
    selected = set(selected) & eligible
    result = {app: "Recommended for this installation profile."
              for app in RECOMMENDED[profile] if app in available}
    browsers = ("iga", "firefox-esr")
    if not selected.intersection(browsers):
        browser = next((app for app in browsers if app in available), None)
        if browser:
            result[browser] = "Recommended browser for this installation profile."
    for app in sorted(selected):
        for companion, reason in COMPANIONS.get(app, {}).items():
            if companion in available:
                result[companion] = reason
    return result


class AccountValidationError(ValueError):
    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


def validate_account(username, password):
    import re
    if (not isinstance(username, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", username)
            or username in {"ace", "root", "nobody"}):
        raise AccountValidationError("username", "Choose a new username beginning with a lowercase letter, up to 31 characters. The live account ace and system accounts are reserved.")
    if (not isinstance(password, str) or not 8 <= len(password) <= 256
            or any(char in password for char in "\r\n\x00:")):
        raise AccountValidationError("password", "Use a password of 8 to 256 characters without a colon or line break.")


def netboot_profile(path=Path("/run/live/medium/ace-install-profile"), *, default="full"):
    try:
        selection = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return default
    return selection if selection in PROFILES else default


def compatible(profile):
    return tuple(app for app, (_, profiles, _) in APPS.items() if profile in profiles)


def valid_selection(profile, apps):
    return (isinstance(profile, str) and profile in PROFILES and isinstance(apps, list)
            and all(isinstance(app, str) and app in compatible(profile) for app in apps)
            and len(set(apps)) == len(apps)
            and ("ge-proton" not in apps or "steam" in apps))

def app_fit(app, memory_mib, cpu, render_device, steam_available):
    if app in {"steam", "ge-proton"}:
        if not steam_available or cpu not in {"x86_64", "amd64"}:
            return "Unavailable", "This image or processor has no supported Steam client."
        if memory_mib and memory_mib < 4096:
            return "Limited RAM", f"{memory_mib:,} MiB detected. Game requirements vary."
        if not render_device:
            return "Graphics limited", "No render device detected. Vulkan and Proton need a separate check."
        return "Game dependent", "Render device detected. Verify Vulkan and each title in Steam."
    if app == "nexus":
        return "Game dependent", "Requires a Microsoft sign-in, Nexus runtime and an eligible Xbox PC title."
    if app in {"blender", "freecad", "kdenlive"}:
        if memory_mib and memory_mib < 8192:
            return "Limited RAM", f"{memory_mib:,} MiB detected. Large scenes or projects may be slow."
        if not render_device:
            return "Graphics limited", "No render device detected. Expect slower previews and rendering."
        return "Project dependent", "Best suited to a full desktop with capable graphics and enough memory."
    if app in {"iga", "firefox-esr"}:
        if memory_mib and memory_mib < 3072:
            return "Limited RAM", f"{memory_mib:,} MiB detected. Heavy pages and many tabs may be slow."
        return "Web workload varies", "Memory demand depends on the pages and tabs you open."
    return "Lightweight", APPS[app][2]


def profile_sizes(path):
    try:
        values = {}
        for line in path.read_text().splitlines():
            key, size = line.split()
            if key not in PROFILES or key in values or not size.isascii() or not size.isdecimal():
                return {}
            amount = int(size)
            if amount <= 0:
                return {}
            values[key] = amount
        return values if values.keys() == PROFILES.keys() else {}
    except (OSError, ValueError):
        return {}


def bundle_sizes(directory):
    """Index the compressed and installed bytes of each package in an offline bundle."""
    try:
        index = (directory / "Packages").read_text()
    except OSError:
        return None
    packages = {}
    for stanza in index.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in stanza.splitlines() if ": " in line and not line.startswith(" "))
        identity = tuple(fields.get(key) for key in ("Package", "Version", "Architecture"))
        if not all(identity):
            continue
        try:
            sizes = int(fields["Size"]), int(fields["Installed-Size"]) * 1024
        except (KeyError, ValueError):
            return None
        packages[identity] = sizes
    return packages or None


def selected_bundle_sizes(selected, bundles):
    packages = {}
    unmeasured = []
    for app in selected:
        bundle = bundles.get(app)
        if bundle is None:
            unmeasured.append(app)
        else:
            packages.update(bundle)
    return (sum(packed for packed, _ in packages.values()),
            sum(installed for _, installed in packages.values()), unmeasured)
