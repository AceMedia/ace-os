"""Guided installation from the Ace live desktop."""
import json
import os
import platform
import shutil
from pathlib import Path
import queue
import socket
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

from desktop import capabilities, dialog, theme as t
from install_keyboard import ReviewKeyboard
from install_profiles import (APPS, PROFILES, recommendations, AccountValidationError, app_fit, bundle_sizes, compatible, netboot_profile,
                              profile_sizes, selected_bundle_sizes, validate_account)


def physical_confirmation(parent, disk, profile, apps):
    result = None
    window = tk.Toplevel(parent)
    window.title("Review installation and create your account")
    window.transient(parent)
    body = tk.Frame(window, bg=t.PANEL, padx=18, pady=12)
    body.pack(fill="both", expand=True)
    width = min(510, parent.winfo_screenwidth() - 60)

    def line(text, colour=t.INK):
        tk.Label(body, text=text, bg=t.PANEL, fg=colour, anchor="w", justify="left",
                 wraplength=width).pack(fill="x")

    drive_name = disk.get("model") or disk.get("serial") or disk["path"]
    line(f"Erase {drive_name} · {disk['size'] / 1024**3:,.1f} GiB", t.ORANGE)
    line(f"{disk['path']} · {disk['identity']}")
    partitions = disk.get("partitions", [])
    if partitions:
        line(f"Existing partitions ({len(partitions)})")
        review = tk.Frame(body, bg=t.LINE, padx=1, pady=1)
        review.pack(fill="x", pady=(3, 6))
        listing = tk.Text(review, width=40, height=min(3, len(partitions)), wrap="word",
                          bg=t.BG, fg=t.INK, relief="flat", borderwidth=0,
                          highlightthickness=0, padx=8, pady=4, takefocus=True)
        scroll = ttk.Scrollbar(review, orient="vertical", command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        listing.pack(side="left", fill="both", expand=True)
        for part in partitions:
            details = [part["device"], f"{part['size_bytes']/1024**3:,.2f} GiB",
                       part.get("role"), part.get("fstype") or "unknown filesystem", part.get("label")]
            listing.insert("end", "  ·  ".join(detail for detail in details if detail) + "\n")
        listing.configure(state="disabled")
    elif disk.get("has_partitions"):
        line("Existing partitions detected; their details are unavailable.")
    else:
        line("No existing partitions detected.")
    line("Proposed GPT layout: 128 MiB FAT32 EFI System Partition, then ext4 Ace root in the remaining space.")
    if disk["windows_possible"]:
        line("Windows-compatible partitions detected. Windows, recovery partitions and personal files on this drive will be erased.", t.ORANGE)
    else:
        line("All partitions and files on this drive will be erased.", t.ORANGE)
    line(f"Install {PROFILES[profile][0]} with " + (", ".join(APPS[a][0] for a in apps) or "no optional apps") + ".")
    fields = []
    for title, masked in (("Primary username", False), ("Password", True),
                          ("Confirm password", True), ("Type ERASE to confirm this drive", False)):
        line(title)
        field = ttk.Entry(body, show="*" if masked else "", exportselection=False)
        field.pack(fill="x", pady=(1, 5))
        fields.append(field)
    error = tk.StringVar()
    tk.Label(body, textvariable=error, fg=t.ORANGE, bg=t.PANEL, wraplength=width).pack(fill="x")

    def accept():
        nonlocal result
        username, password, confirmation, erase = (field.get() for field in fields)
        field = 0
        try:
            validate_account(username, password)
            if password != confirmation:
                field = 2
                raise ValueError("The two passwords must match.")
            if erase != "ERASE":
                field = 3
                raise ValueError("Type ERASE to confirm the selected drive.")
        except ValueError as exc:
            if isinstance(exc, AccountValidationError):
                field = 0 if exc.field == "username" else 1
            error.set(str(exc))
            fields[field].focus_set()
            fields[field].selection_range(0, "end")
            return
        result = [disk["identity"], username, password]
        window.destroy()

    show_passwords = tk.BooleanVar(window)

    def toggle_passwords():
        mask = "" if show_passwords.get() else "*"
        for field in fields[1:3]:
            field.configure(show=mask)

    ttk.Checkbutton(body, text="Show passwords", variable=show_passwords,
                    command=toggle_passwords).pack(anchor="w", pady=(0, 4))
    keyboard = ReviewKeyboard(window, fields)
    t.secondary_button(body, text="On-screen keyboard", command=keyboard.toggle).pack(anchor="w", pady=(0, 6))
    actions = tk.Frame(body, bg=t.PANEL)
    actions.pack(fill="x")
    t.secondary_button(actions, text="Cancel", command=window.destroy).pack(side="left")
    t.primary_button(actions, text="Erase and install", command=accept).pack(side="right")
    window.bind("<Escape>", lambda _: window.destroy())
    window.update_idletasks()
    window.geometry(f"+{max(0,(parent.winfo_screenwidth()-window.winfo_reqwidth())//2)}"
                    f"+{max(0,(parent.winfo_screenheight()-window.winfo_reqheight())//2)}")
    window.wait_visibility()
    window.grab_set()
    fields[0].focus_set()
    window.wait_window()
    return result


def main():
    root = tk.Tk()
    root.title("Install Ace AIO OS")
    t.apply(root, "dark")
    root.configure(bg=t.BG)
    root.attributes("-fullscreen", True)
    compact = root.winfo_screenheight() <= 650
    root.grid_columnconfigure(0, weight=1)
    root.grid_rowconfigure(2, weight=1)
    wide = root.winfo_screenwidth() >= 1000
    margin = 14 if compact else 26
    header = tk.Frame(root, bg=t.PANEL, padx=margin, pady=8 if compact else 14)
    header.grid(row=0, column=0, sticky="ew")
    grain = tk.Canvas(header, bg=t.PANEL, borderwidth=0, highlightthickness=0)
    grain.place(relwidth=1, relheight=1)

    def header_grain(event):
        grain.delete("grain")
        # Let the amber dots gather towards the right edge, clear of the title.
        span = min(420, event.width // 2)
        for x in range(event.width - span, event.width, 8):
            density = 1 + 5 * (x - event.width + span) // max(span, 1)
            for y in range(0, event.height, 8):
                if (x // 8 * 3 + y // 8 * 5) % 11 < density:
                    grain.create_rectangle(x, y, x + 2, y + 2, fill="#614932", outline="", tags="grain")

    grain.bind("<Configure>", header_grain)
    logo = tk.PhotoImage(file=Path(__file__).parent / "brand/logo.png").subsample(3 if compact else 2)
    tk.Label(header, image=logo, bg=t.PANEL).pack(side="left", padx=(0, margin))
    tk.Label(header, text="Install Ace AIO OS", bg=t.PANEL, fg=t.INK,
             font=(t.BODY, 20 if compact else 27)).pack(side="left")
    tk.Frame(root, height=2, bg=t.ORANGE).grid(row=1, column=0, sticky="ew")
    viewport = tk.Frame(root, bg=t.BG)
    viewport.grid(row=2, column=0, sticky="nsew", padx=(margin, 4))
    canvas = tk.Canvas(viewport, bg=t.BG, highlightthickness=0)
    style = ttk.Style(root)
    style.configure("Installer.Vertical.TScrollbar", arrowsize=24)
    scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview,
                              style="Installer.Vertical.TScrollbar")
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    canvas.configure(yscrollcommand=scrollbar.set, yscrollincrement=16)
    frame = tk.Frame(canvas, bg=t.BG, pady=8, padx=2)
    panel_id = canvas.create_window(0, 0, window=frame, anchor="nw")
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(panel_id, width=event.width))
    frame.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    root.bind("<Button-4>", lambda _: canvas.yview_scroll(-3, "units"))
    root.bind("<Button-5>", lambda _: canvas.yview_scroll(3, "units"))

    def reveal(event):
        widget = event.widget
        if not str(widget).startswith(str(frame) + ".") or not canvas.winfo_ismapped():
            return
        top = widget.winfo_rooty() - frame.winfo_rooty()
        bottom = top + widget.winfo_height()
        first = canvas.canvasy(0)
        height = canvas.winfo_height()
        if top < first or bottom > first + height:
            target = top if top < first else bottom - height + 16
            canvas.yview_moveto(target / max(1, frame.winfo_height()))

    root.bind("<FocusIn>", reveal)
    def section(parent, title):
        card = tk.Frame(parent, bg=t.PANEL, highlightbackground=t.LINE, highlightthickness=1,
                        padx=13, pady=8)
        tk.Label(card, text=title, bg=t.PANEL, fg=t.INK, font=(t.PIXEL, 9)).pack(anchor="w", pady=(0, 5))
        return card

    heading = section(frame, "TARGET DRIVE")
    heading.pack(fill="x", pady=(0, 8))
    tk.Label(heading, text="Select the drive where Ace OS will be installed.", bg=t.PANEL, fg=t.MUTED).pack(anchor="w")
    status_card = tk.Frame(header if wide else root, bg=t.PANEL, padx=0 if wide else margin, pady=4)
    if wide:
        status_card.pack(side="right", anchor="e")
    else:
        status_card.grid(row=3, column=0, sticky="ew")
    selection = tk.StringVar()
    style.configure("Ace.TCombobox", padding=6, arrowsize=14, bordercolor=t.LINE,
                    fieldbackground=t.PANEL, foreground=t.INK, background=t.PANEL)
    style.map("Ace.TCombobox", bordercolor=[("focus", t.ORANGE)],
              fieldbackground=[("readonly", t.PANEL)])
    picker = ttk.Combobox(heading, state="readonly", textvariable=selection, width=44, style="Ace.TCombobox")
    picker.pack(fill="x", pady=(4, 0))
    target_space = tk.StringVar()
    tk.Label(heading, textvariable=target_space, bg=t.PANEL, fg=t.ORANGE, anchor="w",
             justify="left", wraplength=max(220, min(660, root.winfo_screenwidth() - 100))).pack(fill="x")
    state = tk.StringVar(value="Checking available drives…")
    stage_text = tk.StringVar()
    stage_label = tk.Label(status_card, textvariable=stage_text, bg=t.PANEL, fg=t.ORANGE,
                           anchor="w", font=(t.PIXEL, 8))
    message = tk.Label(status_card, textvariable=state, bg=t.PANEL, fg=t.INK, anchor="w",
                       justify="left", wraplength=min(380, root.winfo_screenwidth() // 3), font=(t.BODY, 13))
    message.pack(fill="x", pady=(3, 5))
    style.configure("Ace.Horizontal.TProgressbar", background=t.ORANGE, troughcolor=t.PANEL,
                    bordercolor=t.BG, lightcolor=t.ORANGE, darkcolor=t.ORANGE)
    progress = ttk.Progressbar(status_card, mode="determinate", style="Ace.Horizontal.TProgressbar")
    if not wide:
        status_card.bind("<Configure>", lambda event: message.configure(wraplength=max(150, event.width - 2 * margin)))
    environment = tk.StringVar()
    tk.Label(heading, textvariable=environment, bg=t.PANEL, fg=t.MUTED).pack(anchor="w", pady=(0, 5))
    memory = 0
    try:
        with Path("/proc/meminfo").open() as info:
            memory = int(info.readline().split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    piwheels = capabilities.piwheels_eligible()

    def update_environment():
        routed = False
        try:
            for route in Path("/proc/net/route").read_text().splitlines()[1:]:
                fields = route.split()
                if len(fields) >= 4 and fields[1] == "00000000" and int(fields[3], 16) & 1:
                    routed = True
                    break
        except (OSError, ValueError):
            pass
        link = False
        for device in Path("/sys/class/net").glob("*"):
            if device.name == "lo" or (device / "wireless").exists() or (device / "phy80211").exists():
                continue
            try:
                link |= (device / "carrier").read_text().strip() == "1"
            except OSError:
                pass
        network = ("Network route ready" if routed else
                   "Ethernet connected · waiting for network" if link else "No network route")
        wheels = "piwheels available for Python venvs" if piwheels else "piwheels unavailable for this platform"
        environment.set(f"{network}  ·  {wheels}")
        root.after(3000, update_environment)

    update_environment()
    mini_profile = netboot_profile(default=None)
    profile = tk.StringVar(value=mini_profile or "full")
    recommendation = tk.StringVar()
    def mark(selected):
        image = tk.PhotoImage(width=13, height=13)
        image.put(t.ORANGE if selected else t.MUTED, to=(1, 1, 12, 12))
        image.put(t.BG, to=(3, 3, 10, 10))
        if selected:
            image.put(t.ORANGE, to=(4, 4, 9, 9))
        return image

    unmarked, marked = mark(False), mark(True)
    star = tk.PhotoImage(width=14, height=14)
    for y, line in enumerate(("...#...", "...#...", "#######", ".#####.", "..###..", ".##.##.", ".#...#.")):
        for x, cell in enumerate(line):
            if cell == "#":
                star.put(t.ORANGE, to=(2*x, 2*y, 2*x+2, 2*y+2))

    def tooltip(widget, text):
        timer = None
        popup = None

        def hide(_=None):
            nonlocal timer, popup
            if timer is not None:
                widget.after_cancel(timer)
                timer = None
            if popup is not None:
                popup.destroy()
                popup = None

        def show():
            nonlocal timer, popup
            timer = None
            popup = tk.Toplevel(root, bg=t.PANEL)
            popup.overrideredirect(True)

            tk.Label(popup, text=text() if callable(text) else text, bg=t.PANEL, fg=t.INK, padx=8, pady=5,
                     highlightbackground=t.ORANGE, highlightthickness=1, wraplength=360).pack()
            popup.update_idletasks()
            x = min(widget.winfo_rootx(), root.winfo_screenwidth() - popup.winfo_reqwidth())
            y = widget.winfo_rooty() + widget.winfo_height() + 4
            if y + popup.winfo_reqheight() > root.winfo_screenheight():
                y = widget.winfo_rooty() - popup.winfo_reqheight() - 4
            popup.geometry(f"+{max(0, x)}+{max(0, y)}")

        def schedule(_):
            nonlocal timer
            hide()
            timer = widget.after(420, show)

        widget.bind("<Enter>", schedule, add="+")
        for event in ("<Leave>", "<Unmap>", "<ButtonPress>"):
            widget.bind(event, hide, add="+")

    tooltip(picker, "Choose a drive by model, capacity and device path. Review its identity before erasing it.")
    options = dict(image=unmarked, selectimage=marked, indicatoron=False, compound="left",
                   anchor="w", padx=8, pady=8, bg=t.BG, activebackground=t.LINE,
                   selectcolor=t.LINE, highlightthickness=1, highlightcolor=t.ORANGE, relief="flat", borderwidth=0)
    group = section(frame, "INSTALLATION PROFILE")
    group.pack(anchor="w", fill="x", pady=(0, 12))
    profile_controls = []
    tabs = tk.Frame(group, bg=t.PANEL)
    tabs.pack(fill="x", pady=(0, 7))
    for key, (label, detail) in PROFILES.items():
        control = tk.Radiobutton(tabs, text=label, variable=profile, value=key,
                                 **options)
        control.configure(padx=6, pady=8, selectcolor=t.LINE)
        control.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tooltip(control, detail)
        profile_controls.append(control)
    tk.Label(group, textvariable=recommendation, bg=t.PANEL, fg=t.MUTED, anchor="w").pack(fill="x")
    base_cost = tk.StringVar()
    tk.Label(group, textvariable=base_cost, bg=t.PANEL, fg=t.CYAN, anchor="w").pack(fill="x")
    app_group = section(frame, "OPTIONAL DESKTOP APPS")
    query = tk.StringVar()
    app_filter = tk.StringVar(value="Compatible")
    filter_row = tk.Frame(app_group, bg=t.PANEL)
    filter_row.pack(fill="x", pady=(0, 5))
    tk.Label(filter_row, text="Search apps", bg=t.PANEL, fg=t.INK).pack(side="left", padx=(0, 8))
    search = tk.Entry(filter_row, textvariable=query, width=24)
    search.pack(side="left", fill="x", expand=True, padx=(0, 12))
    tk.Label(filter_row, text="Show", bg=t.PANEL, fg=t.INK).pack(side="left", padx=(0, 8))
    ttk.Combobox(filter_row, textvariable=app_filter, style="Ace.TCombobox", state="readonly",
                 values=("Compatible", "Recommended", "Selected"), width=14).pack(side="left")
    filter_status = tk.StringVar()
    tk.Label(app_group, textvariable=filter_status, bg=t.PANEL, fg=t.MUTED).pack(anchor="w")
    table = tk.Frame(app_group, bg=t.PANEL)
    table.pack(fill="x")
    table.columnconfigure(0, weight=1)
    table.columnconfigure(3, weight=2)
    tk.Label(table, text="Application", bg=t.PANEL, fg=t.CYAN).grid(row=0, column=0, sticky="w")
    tk.Label(table, text="Expected fit", bg=t.PANEL, fg=t.CYAN).grid(row=0, column=2, sticky="w")
    tk.Label(table, text="What that means", bg=t.PANEL, fg=t.CYAN).grid(row=0, column=3, sticky="w")
    selections = {key: tk.BooleanVar() for key in APPS}
    app_controls = {
        key: tk.Checkbutton(table, variable=selections[key], command=lambda: update_profile(), **options)
        for key in APPS
    }

    fits = {key: tk.Label(table, bg=t.PANEL, fg=t.MUTED, anchor="w") for key in APPS}
    reasons = {key: tk.Label(table, bg=t.PANEL, fg=t.MUTED, anchor="w", justify="left") for key in APPS}
    table.bind("<Configure>", lambda event: [label.configure(wraplength=max(165, event.width // 2))
                                              for label in reasons.values()], add="+")
    gaming_note = tk.StringVar()
    gaming = tk.Label(app_group, textvariable=gaming_note, bg=t.PANEL, fg=t.CYAN,
                      anchor="w", justify="left")
    gaming.bind("<Configure>", lambda event: gaming.configure(wraplength=max(1, event.width - 8)))
    recommended_icons = {key: tk.Label(table, image=star, bg=t.PANEL, padx=6) for key in APPS}
    suggested = {}
    for key, control in app_controls.items():
        tooltip(control, APPS[key][2])
        tooltip(recommended_icons[key], lambda key=key: suggested.get(key, ""))
    cpu = platform.machine()
    render_device = any(Path("/dev/dri").glob("renderD*"))
    bundle_root = Path("/run/live/medium/install/apps")
    if not bundle_root.is_dir() and Path("/opt/ace-os/install/apps").is_dir():
        bundle_root = Path("/opt/ace-os/install/apps")
    steam_available = (cpu in {"x86_64", "amd64"}
                       and (bundle_root.parent / "steam-component").is_file()
                       and (shutil.which("steam") is not None or os.access("/usr/games/steam", os.X_OK)))
    bundles = {key: bundle_sizes(bundle_root / key) for key in APPS}
    base_sizes = profile_sizes(bundle_root.parent / "profile-sizes")
    app_cost = tk.StringVar()
    tk.Label(app_group, textvariable=app_cost, bg=t.PANEL, fg=t.CYAN, anchor="w").pack(fill="x")

    def size_summary(keys):
        if not keys:
            return "No optional apps selected"
        packed, installed, unmeasured = selected_bundle_sizes(keys, bundles)
        parts = []
        if packed:
            parts.append(f"{packed / 1024**2:.1f} MiB on media · ~{installed / 1024**2:.1f} MiB installed")
        if unmeasured:
            parts.append("Extra sizes vary for " + ", ".join(APPS[key][0] for key in unmeasured))
        return " · ".join(parts)

    def storage_summary(mode, apps):
        base = base_sizes.get(mode)
        if base is None:
            return "Base system size unavailable on this image"
        _, installed, unmeasured = selected_bundle_sizes(apps, bundles)
        extra = " + unmeasured extras" if unmeasured else ""
        return f"Estimated system files · {(base + installed) / 1024**2:,.0f} MiB{extra}"

    def update_profile(*_):
        mode = profile.get()
        available = compatible(mode)
        view = app_filter.get()
        terms = query.get().casefold().split()
        visible = 0
        bundled = {key for key in available if (bundle_root / key / "Packages").is_file()}
        downloads = {"blender", "freecad", "kdenlive", "audacity", "vlc", "mpv"}
        selectable = bundled | (set(available) & downloads)
        if "steam" in available and steam_available:
            selectable.add("steam")
            if selections["steam"].get():
                selectable.add("ge-proton")
        for key in selections:
            if key not in selectable:
                selections[key].set(False)
        chosen_apps = [key for key in available if selections[key].get()]
        suggested.clear()
        suggested.update(recommendations(mode, chosen_apps, selectable))
        note = "Selected in Ace Mini. " if mode == mini_profile else ""
        recommendation.set(note + PROFILES[mode][1])
        gaming_note.set("Steam includes Valve Proton setup for Windows games. Linux-native games can run directly. "
                        "GE-Proton is an optional download." if "steam" in chosen_apps else "")
        if gaming_note.get():
            gaming.pack(fill="x", before=table)
        else:
            gaming.pack_forget()
        for row, (key, control) in enumerate(app_controls.items(), 1):
            control.grid_remove()
            fits[key].grid_remove()
            reasons[key].grid_remove()
            recommended_icons[key].grid_remove()
            if key not in available:
                selections[key].set(False)
                continue
            name, _, detail = APPS[key]
            unavailable = key not in selectable
            missing_bundle = key not in {"steam", "ge-proton"} and key not in bundled
            online = missing_bundle and key in downloads
            haystack = f"{name} {detail}".casefold()
            if ((view == "Recommended" and key not in suggested)
                    or (view == "Selected" and not selections[key].get())
                    or not all(term in haystack for term in terms)):
                continue
            visible += 1
            if key in suggested:
                recommended_icons[key].grid(row=row, column=1, sticky="w", padx=(0, 6))
            control.configure(state="disabled" if unavailable or busy else "normal")
            control.grid(row=row, column=0, sticky="ew", padx=(0, 9), pady=(0, 2))
            fit, reason = app_fit(key, memory, cpu, render_device, steam_available)
            if online:
                fit, reason = "Internet required", "Downloads verified Debian packages before erasing the drive. Leave unchecked for offline setup."
            elif missing_bundle:
                fit, reason = "Not on this image", "Use Ace Store on the installed desktop."
            elif key == "ge-proton" and steam_available and not selections["steam"].get():
                fit, reason = "Requires Steam", "Select Steam first to enable this optional compatibility tool."
            label = f"{name}  ·  {detail}" if wide and detail != reason else name
            control.configure(text=label, wraplength=root.winfo_screenwidth() // 3 if wide else 0,
                              justify="left")
            fits[key].configure(text=fit)
            fits[key].grid(row=row, column=2, sticky="w", padx=(0, 12))
            reasons[key].configure(text=reason)
            reasons[key].grid(row=row, column=3, sticky="w")
        count = f"{visible} shown" if visible else "No apps match this view"
        filter_status.set(f"{count} · {len(chosen_apps)} selected")
        app_cost.set(size_summary(chosen_apps))
        base_cost.set(storage_summary(mode, chosen_apps))
        if available:
            app_group.pack(anchor="w", fill="x", pady=6)
        else:
            app_group.pack_forget()

    busy = False
    def profile_defaults(*_):
        for key, selected in selections.items():
            selected.set(key == "iga" and profile.get() == "full")
        update_profile()

    search_timer = None

    def render_after_typing():
        nonlocal search_timer
        search_timer = None
        update_profile()

    def queue_search(*_):
        nonlocal search_timer
        if search_timer is not None:
            root.after_cancel(search_timer)
        search_timer = root.after(140, render_after_typing)

    profile.trace_add("write", profile_defaults)
    query.trace_add("write", queue_search)
    app_filter.trace_add("write", update_profile)
    profile_defaults()
    actions = tk.Frame(root, bg=t.PANEL, padx=margin, pady=8)
    actions.grid(row=4, column=0, sticky="ew")
    responses = queue.SimpleQueue()
    choices = {}
    previous_target = None

    def request(action, target="", apps=None, account=None):
        nonlocal busy, previous_target
        busy = True
        previous_target = choices.get(selection.get()) if action == "disks" else None
        choices.clear()
        picker.configure(values=())
        if action == "disks":
            selection.set("")
        stage_text.set("")
        stage_label.pack_forget()
        progress.pack_forget()
        progress.configure(value=0)
        selected_profile = profile.get()
        install.configure(state="disabled")
        refresh.configure(state="disabled")
        desktop.configure(state="disabled")
        shutdown.configure(state="disabled")
        picker.configure(state="disabled")
        for control in (*profile_controls, *app_controls.values()):
            control.configure(state="disabled")

        def worker():
            try:
                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(15)
                    client.connect("/run/ace-installer.sock")
                    if action in {"install", "install-physical"}:
                        # Copying the system can take longer than a fixed read timeout.
                        client.settimeout(None)
                    packet = [action, target, selected_profile, apps or []]
                    if account is not None:
                        packet.append(account)
                    client.sendall((json.dumps(packet) + "\n").encode())
                    if account is not None:
                        account.clear()
                    with client.makefile() as stream:
                        for line in stream:
                            kind, payload = json.loads(line)
                            if kind not in {"stage", "progress", "disks", "done", "error"}:
                                raise ValueError("Unexpected installer response")
                            responses.put((kind, payload))
                            if kind in {"disks", "done", "error"}:
                                return
                    responses.put(("error", "Installer disconnected before finishing."))
            except (OSError, ValueError) as error:
                responses.put(("error", str(error)))

        threading.Thread(target=worker, daemon=True).start()
        root.after(120, receive)

    def receive():
        nonlocal busy
        while not responses.empty():
            kind, payload = responses.get_nowait()
            if kind == "stage":
                number, total, description = payload
                stage_text.set(f"Stage {number} of {total}")
                stage_label.pack(fill="x", before=message)
                # Only preceding stages have finished.
                progress.configure(maximum=total, value=number - 1)
                progress.pack(fill="x", pady=(0, 4))
                state.set(description)
                continue
            if kind == "progress":
                state.set(payload)
                continue
            busy = False
            for control in (*profile_controls, *app_controls.values()):
                control.configure(state="normal")
            update_profile()
            desktop.configure(state="normal")
            refresh.configure(state="normal")
            if kind == "disks":
                choices.clear()
                for disk in payload:
                    name = f'{disk["path"]}  ·  {disk["size"] / 1024**3:,.1f} GiB'
                    model = disk.get("model") or disk.get("serial")
                    if model:
                        name += f"  ·  {model}"
                    if disk.get("windows_possible"):
                        name += "  ·  Windows-compatible partitions"
                    elif disk.get("partitions"):
                        count = len(disk["partitions"])
                        name += f"  ·  {count} {'partition' if count == 1 else 'partitions'}"
                    choices[name] = disk
                picker.configure(values=list(choices), state="readonly" if choices else "disabled")
                same_target = next((label for label, disk in choices.items()
                                    if previous_target and "identity" in disk
                                    and (disk["path"], disk["identity"]) ==
                                    (previous_target["path"], previous_target.get("identity"))), "")
                selection.set(same_target or (next(iter(choices)) if len(choices) == 1
                                              and "identity" not in payload[0] else ""))
                state.set("Choose the target disk. Installation creates EFI and Linux partitions."
                          if choices else "No eligible installation drive found. Close mounted drives, then refresh.")
                refresh_target()
            else:
                selection.set("")
                state.set(payload)
                if kind == "done":
                    stage_text.set("Installation complete")
                    progress.configure(value=progress["maximum"])
                    shutdown.configure(state="normal")
        if busy:
            root.after(120, receive)

    def confirm():
        chosen = choices.get(selection.get())
        if busy or not chosen or not refresh_target():
            return
        path = chosen["path"]
        capacity = chosen["size"] / 1024**3
        apps = [key for key in compatible(profile.get()) if selections[key].get()]
        if "identity" in chosen:
            account = physical_confirmation(root, chosen, profile.get(), apps)
            if account:
                state.set("Starting installation…")
                request("install-physical", path, apps, account)
            return
        details = ", ".join(APPS[key][0] for key in apps) or "None"
        if dialog.confirm(root, "Confirm VM disk installation",
                          f"Partition {path} and install {PROFILES[profile.get()][0]}?\n\n"
                          f"Optional apps: {details}\n{size_summary(apps)}\n\n"
                          f"{storage_summary(profile.get(), apps)}\nTarget capacity: {capacity:g} GiB.\n"
                          "Estimates exclude filesystem overhead and future downloads.", "Install"):
            state.set("Starting installation…")
            request("install", path, apps)

    def refresh_disks():
        if not busy:
            state.set("Checking available drives…")
            request("disks")

    def leave():
        if not busy:
            subprocess.Popen(["/usr/bin/python3", "/opt/ace-os/setup.py"])
            root.destroy()

    install = t.primary_button(actions, text="Install", command=confirm, state="disabled",
                               padx=18, pady=10, font=(t.PIXEL, 10))
    install.pack(side="right")
    tooltip(install, "Review the target, profile and selected apps before installing.")
    refresh = t.secondary_button(actions, text="Refresh", command=refresh_disks,
                        padx=8, pady=8, font=(t.BODY, 12))
    refresh.pack(side="left", padx=(0, 6))
    desktop = t.secondary_button(actions, text="Open live desktop", command=leave,
                        padx=8, pady=8, font=(t.BODY, 12))
    desktop.pack(side="left")
    def poweroff():
        try:
            subprocess.run(["systemctl", "poweroff"], capture_output=True, text=True,
                           check=True, timeout=8)
        except (OSError, subprocess.SubprocessError) as error:
            state.set(f"Could not shut down the VM. {error}")

    shutdown = t.secondary_button(actions, text="Shut down",
                         command=poweroff, state="disabled", padx=8, pady=8, font=(t.BODY, 12))
    shutdown.pack(side="left", padx=(8, 0))
    root.protocol("WM_DELETE_WINDOW", leave)
    def refresh_target(*_):
        disk = choices.get(selection.get())
        mode = profile.get()
        available = bool(disk and not busy)
        message = ""
        if available and "identity" in disk and mode in base_sizes:
            selected = [key for key in compatible(mode) if selections[key].get()]
            _, bundled, unknown = selected_bundle_sizes(selected, bundles)
            minimum = base_sizes[mode] + bundled + 1024**3
            capacity = disk["size"]
            if capacity < minimum:
                available = False
                message = (f"This selection needs at least {minimum / 1024**3:.1f} GiB. "
                           f"The drive has {capacity / 1024**3:.1f} GiB. "
                           "Choose a larger drive or a smaller profile.")
            elif unknown:
                message = "Space for extra downloads will be checked before partitioning."
        target_space.set(message)
        install.configure(state="normal" if available else "disabled")
        return available

    selection.trace_add("write", refresh_target)
    profile.trace_add("write", refresh_target)
    for choice in selections.values():
        choice.trace_add("write", refresh_target)
    refresh_disks()
    root.mainloop()


if __name__ == "__main__":
    main()
