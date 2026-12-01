"""Shared installer profiles and the offline desktop application allowlist."""

PROFILES = {
    "console": ("Command line", "Recommended for headless machines and terminal use."),
    "light": ("Desktop / Lightweight", "Recommended for low-memory computers."),
    "full": ("Desktop / Full", "Recommended for PCs and tablets."),
}

APPS = {
    "galculator": ("Calculator Plus", ("light", "full"), "A small desktop calculator."),
    "mousepad": ("Mousepad", ("light", "full"), "A lightweight editor for notes and code."),
    "ristretto": ("Ristretto", ("full",), "An image viewer for the full desktop."),
    "iga": ("IGA", ("full",), "Ace browser adapted from the uConsole Ops App."),
    "steam": ("Steam", ("full",), "Steam with first-launch Valve Proton setup."),
    "ge-proton": ("GE-Proton", ("full",), "Optional Steam compatibility tool. Downloads on first use."),
    "nexus": ("Nexus Launcher", ("full",), "Optional Xbox PC launcher. Downloads on first use."),
    "firefox-esr": ("Firefox ESR", ("full",), "A browser for the full desktop."),
}

RECOMMENDED = {"console": (), "light": ("mousepad",), "full": ("mousepad", "firefox-esr")}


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
    if app in {"iga", "firefox-esr"}:
        if memory_mib and memory_mib < 3072:
            return "Limited RAM", f"{memory_mib:,} MiB detected. Heavy pages and many tabs may be slow."
        return "Web workload varies", "Memory demand depends on the pages and tabs you open."
    return "Lightweight", APPS[app][2]
