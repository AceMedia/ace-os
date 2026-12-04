"""Ace Store frontend."""
from base64 import b64encode
import json
from pathlib import Path
import queue
import shutil
import socket
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, ttk
import webbrowser
from . import capabilities, dialog, files, theme as t, xdg_apps
from .catalogue import APPS, GAMES, search_apt
from .store_metadata import App, BROWSE, CatalogueMissing, DownloadPlan, app_details, browse_apps, download_plan, installed_apps, size_label


def request(action, key):
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(660)
            connection.connect("/run/ace-store.sock")
            connection.sendall((json.dumps([action, key]) + "\n").encode())
            with connection.makefile() as stream:
                return json.load(stream)
    except (OSError, ValueError) as error:
        return False, str(error)


def steam_install_constraint():
    try:
        arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True, timeout=5).strip()
        if arch != "amd64":
            return "This Steam package requires an AMD64 desktop."
        foreign = subprocess.check_output(["dpkg", "--print-foreign-architectures"],
                                          text=True, timeout=5).split()
    except (OSError, subprocess.SubprocessError):
        return "Could not check this desktop for Steam requirements."
    if "i386" not in foreign:
        return "Steam installation needs i386 packages. The Full installer can prepare this."
    return ""


def open_store(parent):
    existing = getattr(parent, "_ace_store", None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        existing.focus_set()
        return
    window = t.app_window(parent)
    parent._ace_store = window
    window.title("Ace Store")
    window.geometry(f"{min(780, window.winfo_screenwidth()-24)}x{min(535, window.winfo_screenheight()-48)}")
    frame = tk.Frame(window, bg=t.BG, borderwidth=0, highlightthickness=0)
    frame.pack(fill="both", expand=True)
    header = tk.Frame(frame, bg=t.PANEL, padx=16, pady=10)
    header.pack(fill="x")
    tk.Label(header, text="Discover apps and games", font=(t.BODY, 17),
             bg=t.PANEL, fg=t.MUTED).pack(anchor="w", pady=(3, 0))
    tk.Frame(frame, bg=t.CYAN, height=1).pack(fill="x")
    featured = tk.Frame(frame, bg=t.PANEL, padx=16, pady=10)
    featured.pack(fill="x")
    tk.Label(featured, text="BUILT FOR ACE", bg=t.PANEL, fg=t.CYAN,
             font=(t.PIXEL, 11)).pack(side="left", padx=(0, 12))
    t.secondary_button(featured, text="Ace Files", command=lambda: files.open_files(parent)).pack(side="left")
    t.secondary_button(featured, text="Python & device support",
              command=lambda: capabilities.open_status(parent)).pack(side="left", padx=8)

    filters = tk.Frame(frame, bg=t.BG, pady=7)
    filters.pack(fill="x")
    query = tk.StringVar()
    category = tk.StringVar(value="All apps")
    filters.columnconfigure(1, weight=1)
    search_label = tk.Label(filters, text="Search apps", bg=t.BG, fg=t.INK)
    search_label.grid(row=0, column=0, padx=(8, 6))
    search = ttk.Entry(filters, textvariable=query)
    search.grid(row=0, column=1, sticky="ew")
    category_picker = ttk.Combobox(filters, textvariable=category,
                                   values=("All apps", "Installed apps", *BROWSE),
                                   state="readonly", width=15)
    package_service = Path("/run/ace-store.sock").is_socket()
    status = tk.StringVar(value="" if package_service else
                          "Start the persistent desktop or installed VM to manage apps.")
    fields = {}
    card_apps = {}
    responses = queue.Queue()
    active = None
    poll_timer = None

    def package_states():
        result = subprocess.run(["dpkg-query", "-W", "-f=${Package} ${db:Status-Status}\n"],
                                capture_output=True, text=True, check=True, timeout=15)
        return {line.split()[0] for line in result.stdout.splitlines() if line.endswith(" installed")}

    def launch_command(key):
        if key == "steam-installer" and Path("/opt/ace-os/ace-gaming.py").is_file() and shutil.which("steam"):
            return ["/usr/bin/python3", "/opt/ace-os/ace-gaming.py", "steam"]
        if key in APPS:
            return [APPS[key][2]] if shutil.which(APPS[key][2]) else []
        result = subprocess.run(["dpkg-query", "-L", key], capture_output=True, text=True, check=False)
        owned = set(result.stdout.splitlines())
        return next((list(args) for _, _, args in xdg_apps.applications() if args[-1] in owned), [])

    installed_packages = set()
    inventory_ready = False
    steam_constraint = ""

    def refresh():
        catalogue_button.configure(state="normal" if package_service and active is None else "disabled")
        for key, (button, remove_button) in fields.items():
            installed = key in installed_packages
            managed = package_service and (not key.startswith("ace-") or key == "ace-os-media")
            unavailable = key == "steam-installer" and not installed and steam_constraint
            button.configure(text="Open" if installed else "Preview",
                             state="normal" if inventory_ready and active is None and (installed or managed) and not unavailable
                             else "disabled")
            remove_button.configure(state="normal" if installed and managed and active is None else "disabled")
            _, _, metadata = card_metadata[key]
            app = card_apps.get(key, App())
            repository = "Signed Ace channel" if key == "ace-os-media" else app.source or "APT source unavailable"
            state = ("Installed" if installed else "Not installed") if inventory_ready else "Checking installed apps"
            label = f"{state} · {repository} · {size_label(app.size)}"
            if unavailable:
                label = f"{label} · {steam_constraint}"
            metadata.configure(text=label)

    def action(key, removing=False):
        nonlocal active
        name = APPS.get(key, (key,))[0]
        if key in installed_packages and not removing:
            try:
                args = launch_command(key)
                if not args:
                    status.set(f"{name} is installed. It has no desktop launcher.")
                    return
                if key == "mpv":
                    path = filedialog.askopenfilename(parent=window, title="Open media in mpv")
                    if not path:
                        return
                    args.extend(("--", path))
                subprocess.Popen(args)
            except OSError as error:
                status.set(str(error))
            return
        if active is not None:
            return
        if removing and not dialog.confirm(window, "Remove app", f"Remove {name} from this desktop?", "Remove"):
            return
        active = key
        refresh()
        if removing:
            transact(key, name, "remove-module" if key == "ace-os-media" else "remove")
            return
        status.set(f"Checking the full download for {name}…")

        def worker():
            catalogue_refreshed = False
            try:
                if key == "ace-os-media":
                    ok, details = request("preview-media", key)
                    if not ok:
                        raise ValueError(details)
                    plan = DownloadPlan(**details)
                else:
                    try:
                        plan = download_plan(key)
                    except CatalogueMissing:
                        ok, message = request("refresh-catalogue", "")
                        if not ok:
                            raise ValueError(message)
                        catalogue_refreshed = True
                        plan = download_plan(key)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                responses.put(("done", (str(error), None)))
                return
            responses.put(("plan", (key, name, plan, catalogue_refreshed)))

        threading.Thread(target=worker, daemon=True).start()
        schedule_poll()

    def transact(key, name, verb):
        status.set(f"{'Removing' if verb.startswith('remove') else 'Installing'} {name}…")

        def worker():
            _, message = request(verb, key)
            try:
                packages = package_states()
            except (OSError, subprocess.SubprocessError):
                packages = None
            responses.put(("done", (message, packages)))

        threading.Thread(target=worker, daemon=True).start()
        schedule_poll()

    def open_vivaldi():
        if not webbrowser.open("https://vivaldi.com/download/"):
            status.set("Open vivaldi.com/download in a browser to get the official Linux installer.")

    def refresh_catalogue():
        nonlocal active
        if active is not None:
            return
        active = ""
        status.set("Refreshing the signed APT catalogue…")
        refresh()

        def worker():
            responses.put(("catalogue-refreshed", request("refresh-catalogue", "")))

        threading.Thread(target=worker, daemon=True).start()
        schedule_poll()

    catalogue_actions = tk.Frame(frame, bg=t.BG, padx=8)
    catalogue_actions.pack(fill="x", pady=(0, 6))
    catalogue_button = t.secondary_button(catalogue_actions, text="Refresh catalogue", command=refresh_catalogue)
    catalogue_button.grid(row=0, column=0, sticky="w", padx=(0, 8))
    vivaldi = t.secondary_button(catalogue_actions, text="Vivaldi download", command=open_vivaldi)
    vivaldi.grid(row=0, column=1, sticky="w")

    def arrange_catalogue(event):
        together = event.width >= catalogue_button.winfo_reqwidth() + vivaldi.winfo_reqwidth() + 24
        vivaldi.grid_configure(row=0 if together else 1, column=1 if together else 0,
                               pady=(0 if together else 4, 0))

    catalogue_actions.bind("<Configure>", arrange_catalogue)
    viewport = tk.Frame(frame, bg=t.BG)
    viewport.pack(fill="both", expand=True)
    canvas = tk.Canvas(viewport, bg=t.BG, highlightthickness=0)
    scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    canvas.configure(yscrollcommand=scrollbar.set)
    rows = tk.Frame(canvas, bg=t.BG)
    rows_id = canvas.create_window(0, 0, window=rows, anchor="nw")
    rows.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(rows_id, width=event.width))

    def wheel(event):
        if event.num in (4, 5):
            direction = -1 if event.num == 4 else 1
        else:
            direction = -1 if event.delta > 0 else 1
        canvas.yview_scroll(direction, "units")
        return "break"

    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        window.bind(sequence, wheel, add="+")
    window.bind("<Control-f>", lambda _: search.focus_set())

    def clear_search(event=None):
        query.set("")
        search.focus_set()
        return "break"

    search.bind("<Escape>", clear_search)

    def reset_filters():
        category.set("All apps")
        clear_search()

    reset_button = t.secondary_button(filters, text="Reset", command=reset_filters)
    category_picker.grid(row=0, column=2, padx=8, sticky="ew")
    reset_button.grid(row=0, column=3, padx=(0, 8), sticky="e")

    def arrange_filters(event):
        fixed = sum(widget.winfo_reqwidth() for widget in (search_label, category_picker, reset_button))
        together = event.width >= fixed + 160
        search.grid_configure(columnspan=1 if together else 3, padx=(0, 0 if together else 8))
        category_picker.grid_configure(row=0 if together else 1, column=2 if together else 0,
                                       columnspan=1 if together else 3, pady=(0 if together else 4, 0))
        reset_button.grid_configure(row=0 if together else 1, pady=(0 if together else 4, 0))

    filters.bind("<Configure>", arrange_filters)

    cards = {}
    card_metadata = {}
    fallback = tk.PhotoImage(master=window, width=48, height=48)
    fallback.put(t.LINE, to=(5, 5, 43, 43))
    fallback.put(t.PANEL, to=(8, 8, 40, 40))
    fallback.put(t.CYAN, to=(13, 14, 35, 16))
    fallback.put(t.CYAN, to=(13, 16, 15, 33))
    fallback.put(t.CYAN, to=(33, 16, 35, 33))
    fallback.put(t.CYAN, to=(13, 33, 35, 35))
    fallback.put(t.ORANGE, to=(21, 14, 27, 22))

    empty = tk.Label(rows, text="No apps match your search.", bg=t.BG, fg=t.MUTED, pady=16)


    def add_card(key, name, description):
        row = tk.Frame(rows, bg=t.PANEL, padx=12, pady=8)
        cards[key] = row
        button = t.primary_button(row, width=8,
                           command=lambda item=key: action(item))
        remove_button = t.secondary_button(row, text="Remove",
                                  command=lambda item=key: action(item, removing=True))
        remove_button.pack(side="right", padx=(7, 0))
        button.pack(side="right")
        icon = tk.Label(row, image=fallback, bg=t.PANEL, borderwidth=0)
        icon.pack(side="left", padx=(0, 10))
        details = tk.Frame(row, bg=t.PANEL)
        details.pack(side="left", fill="x", expand=True, padx=(0, 8))
        title = tk.Label(details, text=name, bg=t.PANEL, fg=t.INK, font=(t.BODY, 16),
                         anchor="w", justify="left")
        title.pack(fill="x")
        summary = tk.Label(details, text=description, bg=t.PANEL, fg=t.MUTED,
                           font=(t.BODY, 12), anchor="w", justify="left")
        summary.pack(fill="x")
        size = tk.Label(details, text="APT", bg=t.PANEL, fg=t.CYAN,
                        font=(t.BODY, 10), anchor="w", justify="left")
        size.pack(fill="x")
        card_metadata[key] = (icon, title, size)


        def wrap(event):
            for label in (title, summary, size):
                label.configure(wraplength=max(1, event.width))

        details.bind("<Configure>", wrap)
        fields[key] = (button, remove_button)

    def show_details(key, app):
        icon, title, _ = card_metadata[key]
        card_apps[key] = app
        if app.name and key not in APPS:
            title.configure(text=app.name)
        if app.icon and not getattr(icon, "store_artwork", None):
            try:
                picture = tk.PhotoImage(master=window, data=b64encode(app.icon))
            except tk.TclError:
                return
            icon.configure(image=picture)
            icon.store_artwork = picture

    for key, (name, description, _) in APPS.items():
        add_card(key, name, description)
    tk.Label(frame, textvariable=status, wraplength=590, justify="left", bg=t.BG,
             fg=t.CYAN, font=(t.BODY, 12)).pack(side="bottom", fill="x", before=viewport)

    catalogue_results = queue.Queue()
    catalogue_thread = None
    pending = None
    generation = 0
    curated_count = 0

    def filter_apps(*_):
        nonlocal pending, generation, curated_count
        generation += 1
        if pending is not None:
            window.after_cancel(pending)
            pending = None
        terms = query.get().casefold().split()
        empty.pack_forget()
        curated_count = 0
        for key in tuple(cards):
            row = cards[key]
            row.pack_forget()
            if key not in APPS:
                row.destroy()
                del cards[key], fields[key], card_metadata[key]
                card_apps.pop(key, None)
                continue
            name, description, _ = APPS[key]
            haystack = f"{key} {name} {description}".casefold()
            featured_here = (category.get() == "All apps" or (category.get() == "Games" and key in GAMES)
                             or (category.get() == "Installed apps" and key in installed_packages))
            if featured_here and all(term in haystack for term in terms):
                row.pack(fill="x", pady=3)
                curated_count += 1
        if terms or category.get() in BROWSE or category.get() == "Installed apps":
            empty.configure(text="Searching the APT catalogue…")
            empty.pack()
        elif not curated_count:
            empty.configure(text="No apps match your search.")
            empty.pack()
        pending = window.after(280, lookup, generation, query.get()[:120], category.get())
        canvas.yview_moveto(0)

    def lookup(token, text, section):
        nonlocal pending, catalogue_thread
        pending = None
        if catalogue_thread is not None and catalogue_thread.is_alive():
            pending = window.after(150, lookup, token, text, section)
            return

        keys = installed_packages.copy()

        def worker():
            try:
                if section == "Installed apps":
                    results = installed_apps(keys, text)
                else:
                    results = browse_apps(section, text) if section in BROWSE else search_apt(text)
                details = app_details(set(APPS) | {key for key, _ in results})
                catalogue_results.put((token, results, details, ""))
            except (OSError, subprocess.SubprocessError):
                catalogue_results.put((token, [], {}, "Could not read the local APT catalogue."))

        catalogue_thread = threading.Thread(target=worker, daemon=True)
        catalogue_thread.start()
        schedule_poll()

    def inventory():
        try:
            response = package_states(), steam_install_constraint(), ""
        except (OSError, subprocess.SubprocessError):
            response = set(), "", "Could not read the local package inventory."
        responses.put(("inventory", response))

    inventory_worker = threading.Thread(target=inventory, daemon=True)
    query.trace_add("write", filter_apps)
    category.trace_add("write", filter_apps)
    filter_apps()

    def schedule_poll():
        nonlocal poll_timer
        if poll_timer is None:
            poll_timer = window.after(150, poll)

    def poll():
        nonlocal active, installed_packages, poll_timer, inventory_ready, steam_constraint
        poll_timer = None
        if not responses.empty():
            kind, payload = responses.get()
            if kind == "inventory":
                installed_packages, steam_constraint, error = payload
                inventory_ready = not error
                if error:
                    status.set(error)
                if category.get() == "Installed apps":
                    filter_apps()
                refresh()
            elif kind == "catalogue-refreshed":
                ok, message = payload
                active = None
                status.set(message)
                if ok:
                    filter_apps()
                refresh()
            elif kind == "plan":
                key, name, plan, catalogue_refreshed = payload
                if catalogue_refreshed:
                    filter_apps()
                total = size_label(plan.size).removesuffix(" package")
                files = "file" if plan.downloads == 1 else "files"
                installs = "install" if plan.installs == 1 else "installs"
                upgrades = "upgrade" if plan.upgrades == 1 else "upgrades"
                message = (f"{total} total download across {plan.downloads} {files}, including dependencies. "
                           f"APT plans {plan.installs} new {installs} and {plan.upgrades} {upgrades}. "
                           "APT checks the download again when installation starts.")
                if key == "steam-installer":
                    message += (" This installs the Steam launcher. Sign into Steam to download games and choose "
                                "Valve Proton under a game’s Properties → Compatibility.")
                status.set(message)
                if dialog.confirm(window, f"Install {name}?", message, "Install"):
                    transact(key, name, "install-media" if key == "ace-os-media" else "install")
                else:
                    status.set("Installation cancelled.")
                    active = None
                    refresh()
            else:
                message, packages = payload
                status.set(message)
                active = None
                if packages is not None:
                    installed_packages = packages
                    if category.get() == "Installed apps":
                        filter_apps()
                refresh()
        while not catalogue_results.empty():
            token, results, details, error = catalogue_results.get()
            if token != generation:
                continue
            empty.pack_forget()
            displayed = 0
            for key, description in results:
                if key in cards:
                    if cards[key].winfo_manager():
                        continue
                else:
                    add_card(key, key, description)
                cards[key].pack(fill="x", pady=3)
                displayed += 1
            for key in cards:
                show_details(key, details.get(key, App()))
            if error or not (curated_count or displayed):
                empty.configure(text=error or "No apps match your search.")
                empty.pack()
            refresh()
        if (active is not None or inventory_worker.is_alive() or not responses.empty()
                or (catalogue_thread is not None and catalogue_thread.is_alive()) or not catalogue_results.empty()):
            schedule_poll()

    def close(event):
        if event.widget is window:
            for timer in (pending, poll_timer):
                if timer is not None:
                    window.after_cancel(timer)

    window.bind("<Destroy>", close, add="+")
    refresh()
    inventory_worker.start()
    schedule_poll()
