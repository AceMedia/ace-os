"""Guided first installation for the disposable Ace virtual target."""
import json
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
from install_profiles import (APPS, PROFILES, RECOMMENDED, app_fit, bundle_sizes, compatible,
                              profile_sizes, selected_bundle_sizes)


def main():
    root = tk.Tk()
    root.title("Install Ace AIO OS")
    t.apply(root, "dark")
    root.configure(bg=t.BG)
    root.attributes("-fullscreen", True)
    compact = root.winfo_screenheight() <= 650
    dither = tk.Canvas(root, height=20, bg=t.BG, highlightthickness=0)
    dither.pack(side="top", fill="x")
    frame = tk.Frame(root, bg=t.BG, padx=22 if compact else 34, pady=8 if compact else 16)
    frame.pack(fill="both", expand=True)

    def draw_dither(event):
        dither.delete("all")
        accents = (t.ORANGE, t.LIME, t.CYAN, t.VIOLET)
        for x in range(0, event.width, 6):
            colour = accents[min(3, x * 4 // max(1, event.width))]
            for y in range(0, 20, 4):
                if (x // 6 * 11 + y * 7) % 17 < 16 - y * 3 // 4:
                    dither.create_rectangle(x, y, x + 3, y + 2, fill=colour, outline="")

    dither.bind("<Configure>", draw_dither)
    header = tk.Frame(frame, bg=t.BG)
    header.pack(fill="x")
    heading = tk.Frame(header, bg=t.BG)
    heading.pack(side="left", anchor="n", fill="x", expand=True)
    status_card = tk.Frame(header, bg=t.BG, padx=12, pady=8)
    status_card.pack(side="right", fill="both", expand=True, padx=(15, 0), pady=(0, 8))
    tk.Label(status_card, text="INSTALL STATUS", bg=t.BG, fg=t.CYAN,
             font=(t.PIXEL, 9)).pack(anchor="w", pady=(0, 8))
    logo = tk.PhotoImage(file=Path(__file__).parent / "brand/logo.png").subsample(2)
    tk.Label(heading, image=logo, bg=t.BG).pack(anchor="w", pady=(0, 8))
    tk.Label(heading, text="ACE AIO OS / INSTALL", bg=t.BG, fg=t.ORANGE,
             font=(t.PIXEL, 11)).pack(anchor="w")
    tk.Label(heading, text="Install to a drive", bg=t.BG, fg=t.INK,
             font=(t.BODY, 26)).pack(anchor="w", pady=(7, 8))
    tk.Label(heading, text="This build installs to a designated empty VM disk.", bg=t.BG, fg=t.MUTED,
             font=(t.BODY, 13)).pack(anchor="w", pady=(0, 14))
    selection = tk.StringVar()
    style = ttk.Style(root)
    style.configure("Ace.TCombobox", padding=6, arrowsize=14, bordercolor=t.LINE,
                    fieldbackground=t.PANEL, foreground=t.INK, background=t.PANEL)
    style.map("Ace.TCombobox", bordercolor=[("focus", t.ORANGE)],
              fieldbackground=[("readonly", t.PANEL)])
    picker = ttk.Combobox(heading, state="readonly", textvariable=selection, width=44, style="Ace.TCombobox")
    picker.pack(anchor="w", pady=(0, 8))
    state = tk.StringVar(value="Looking for the Ace VM target…")
    message = tk.Label(status_card, textvariable=state, bg=t.BG, fg=t.CYAN, anchor="w",
                       justify="left", font=(t.BODY, 13))
    message.pack(fill="x", pady=(3, 5))
    style.configure("Ace.Horizontal.TProgressbar", background=t.ORANGE, troughcolor=t.PANEL,
                    bordercolor=t.BG, lightcolor=t.ORANGE, darkcolor=t.ORANGE)
    progress = ttk.Progressbar(status_card, mode="indeterminate", style="Ace.Horizontal.TProgressbar")
    status_card.bind("<Configure>", lambda event: message.configure(wraplength=max(150, event.width - 26)))
    environment = tk.StringVar()
    tk.Label(status_card, textvariable=environment, bg=t.BG, fg=t.MUTED).pack(anchor="w", pady=(0, 5))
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
    profile = tk.StringVar(value="full")
    recommendation = tk.StringVar()
    def section(parent, title):
        card = tk.Frame(parent, bg=t.PANEL, highlightbackground=t.LINE, highlightthickness=1,
                        padx=12, pady=7)
        tk.Label(card, text=title, bg=t.PANEL, fg=t.INK, font=(t.PIXEL, 9)).pack(anchor="w", pady=(0, 5))
        return card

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

            tk.Label(popup, text=text, bg=t.PANEL, fg=t.INK, padx=8, pady=5,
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

    tooltip(picker, "Only an empty, explicitly marked QEMU test disk can appear here.")
    options = dict(image=unmarked, selectimage=marked, indicatoron=False, compound="left",
                   anchor="w", padx=12, pady=2 if compact else 6, bg=t.BG, activebackground=t.LINE,
                   selectcolor=t.LINE, highlightthickness=0, relief="flat", borderwidth=0)
    group = section(frame, "INSTALLATION PROFILE")
    group.pack(anchor="w", fill="x", pady=(0, 12))
    profile_controls = []
    tabs = tk.Frame(group, bg=t.PANEL)
    tabs.pack(fill="x", pady=(0, 7))
    for key, (label, detail) in PROFILES.items():
        control = tk.Radiobutton(tabs, text=label, variable=profile, value=key,
                                 **options)
        control.configure(padx=15, pady=4 if compact else 10, selectcolor=t.LINE)
        control.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tooltip(control, detail)
        profile_controls.append(control)
    tk.Label(group, textvariable=recommendation, bg=t.PANEL, fg=t.MUTED, anchor="w").pack(fill="x")
    base_cost = tk.StringVar()
    tk.Label(group, textvariable=base_cost, bg=t.PANEL, fg=t.CYAN, anchor="w").pack(fill="x")
    app_group = section(group, "OPTIONAL DESKTOP APPS")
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
    viewport = tk.Frame(app_group, bg=t.PANEL)
    viewport.pack(fill="x")
    canvas = tk.Canvas(viewport, bg=t.PANEL, height=135 if compact else 235, highlightthickness=0)
    scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="x", expand=True)
    canvas.configure(yscrollcommand=scrollbar.set)
    table = tk.Frame(canvas, bg=t.PANEL)
    table_id = canvas.create_window(0, 0, window=table, anchor="nw")
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(table_id, width=event.width))

    def size_table(event):
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.configure(height=min(event.height, 135 if compact else 235))

    table.bind("<Configure>", size_table)
    table.columnconfigure(0, weight=1)
    table.columnconfigure(3, weight=2)
    tk.Label(table, text="Application", bg=t.PANEL, fg=t.CYAN).grid(row=0, column=0, sticky="w")
    tk.Label(table, text="Expected fit", bg=t.PANEL, fg=t.CYAN).grid(row=0, column=2, sticky="w")
    tk.Label(table, text="What that means", bg=t.PANEL, fg=t.CYAN).grid(row=0, column=3, sticky="w")
    selections = {key: tk.BooleanVar() for key in APPS}
    app_controls = {
        key: tk.Checkbutton(table, variable=selections[key], command=lambda: update_profile(reset_scroll=False), **options)
        for key in APPS
    }

    fits = {key: tk.Label(table, bg=t.PANEL, fg=t.MUTED, anchor="w") for key in APPS}
    reasons = {key: tk.Label(table, bg=t.PANEL, fg=t.MUTED, anchor="w", justify="left") for key in APPS}
    table.bind("<Configure>", lambda event: [label.configure(wraplength=max(165, event.width // 2))
                                              for label in reasons.values()], add="+")
    recommended_icons = {key: tk.Label(table, image=star, bg=t.PANEL, padx=6) for key in APPS}
    for key, control in app_controls.items():
        tooltip(control, APPS[key][2])
        tooltip(recommended_icons[key], "Recommended for this installation profile.")
    cpu = platform.machine()
    steam_available = (cpu in {"x86_64", "amd64"}
                       and Path("/run/live/medium/install/steam-component").is_file()
                       and shutil.which("steam") is not None)
    render_device = any(Path("/dev/dri").glob("renderD*"))
    bundle_root = Path("/run/live/medium/install/apps")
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

    def update_profile(*_, reset_scroll=True):
        mode = profile.get()
        available = compatible(mode)
        view = app_filter.get()
        terms = query.get().casefold().split()
        visible = 0
        recommendation.set(PROFILES[mode][1])
        if reset_scroll:
            canvas.yview_moveto(0)
        for row, (key, control) in enumerate(app_controls.items(), 1):
            control.grid_remove()
            fits[key].grid_remove()
            reasons[key].grid_remove()
            recommended_icons[key].grid_remove()
            if key not in available:
                selections[key].set(False)
                continue
            name, _, detail = APPS[key]
            unavailable = key == "steam" and not steam_available
            unavailable |= key == "ge-proton" and not selections["steam"].get()
            missing_bundle = key not in {"steam", "ge-proton"} and not (bundle_root / key / "Packages").is_file()
            unavailable |= missing_bundle
            if unavailable:
                selections[key].set(False)
            haystack = f"{name} {detail}".casefold()
            if ((view == "Recommended" and key not in RECOMMENDED[mode])
                    or (view == "Selected" and not selections[key].get())
                    or not all(term in haystack for term in terms)):
                continue
            visible += 1
            control.configure(text=f"{name}  ·  {detail}")
            if key in RECOMMENDED[mode]:
                recommended_icons[key].grid(row=row, column=1, sticky="w", padx=(0, 6))
            control.configure(state="disabled" if unavailable or busy else "normal")
            control.grid(row=row, column=0, sticky="ew", padx=(0, 9), pady=(0, 2))
            fit, reason = app_fit(key, memory, cpu, render_device, steam_available)
            if missing_bundle:
                fit, reason = "Not on this image", "Use Ace Store on the installed desktop."
            elif key == "ge-proton" and steam_available and not selections["steam"].get():
                fit, reason = "Requires Steam", "Select Steam first to enable this optional compatibility tool."
            fits[key].configure(text=fit)
            fits[key].grid(row=row, column=2, sticky="w", padx=(0, 12))
            reasons[key].configure(text=reason)
            reasons[key].grid(row=row, column=3, sticky="w")
        chosen_apps = [key for key in available if selections[key].get()]
        count = f"{visible} shown" if visible else "No apps match this view"
        filter_status.set(f"{count} · {len(chosen_apps)} selected")
        app_cost.set(size_summary(chosen_apps))
        base_cost.set(storage_summary(mode, chosen_apps))
        if available:
            app_group.pack(anchor="w", fill="x", pady=6)
        else:
            app_group.pack_forget()

    busy = False
    profile.trace_add("write", update_profile)
    query.trace_add("write", update_profile)
    app_filter.trace_add("write", update_profile)
    update_profile()
    actions = tk.Frame(frame, bg=t.BG)
    actions.pack(side="bottom", fill="x", pady=(8, 0))
    responses = queue.SimpleQueue()
    choices = {}

    def request(action, target="", apps=None):
        nonlocal busy
        busy = True
        if action == "install":
            progress.pack(fill="x", pady=(4, 8))
            progress.start(20)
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
                    client.settimeout(420)
                    client.connect("/run/ace-installer.sock")
                    client.sendall((json.dumps([action, target, selected_profile, apps or []]) + "\n").encode())
                    with client.makefile() as stream:
                        for line in stream:
                            response = json.loads(line)
                            responses.put(response)
                            kind = response[0]
                            if kind in {"disks", "done", "error"}:
                                return
                    responses.put(("error", "Installer disconnected before finishing."))
            except (OSError, ValueError) as error:
                responses.put(("error", str(error)))

        threading.Thread(target=worker, daemon=True).start()

    def receive():
        nonlocal busy
        while not responses.empty():
            kind, payload = responses.get_nowait()
            if kind == "progress":
                state.set(payload)
                continue
            busy = False
            progress.stop()
            progress.pack_forget()
            for control in (*profile_controls, *app_controls.values()):
                control.configure(state="normal")
            update_profile()
            desktop.configure(state="normal")
            refresh.configure(state="normal")
            if kind == "disks":
                choices.clear()
                for disk in payload:
                    name = f'{disk["path"]}  ·  {disk["size"] / 1024**3:g} GiB  ·  {disk["serial"]}'
                    choices[name] = disk
                picker.configure(values=list(choices), state="readonly")
                selection.set(next(iter(choices)) if len(choices) == 1 else "")
                state.set("Choose the target disk. Installation creates EFI and Linux partitions."
                          if choices else "No eligible empty Ace VM disk was found.")
                if choices:
                    install.configure(state="normal")
                    install.focus_set()
            else:
                state.set(payload)
                if kind == "done":
                    shutdown.configure(state="normal")
        root.after(120, receive)

    def confirm():
        chosen = choices.get(selection.get())
        if busy or not chosen:
            return
        path = chosen["path"]
        capacity = chosen["size"] / 1024**3
        apps = [key for key in compatible(profile.get()) if selections[key].get()]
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
            state.set("Looking for the Ace VM target…")
            request("disks")

    def leave():
        if not busy:
            subprocess.Popen(["/usr/bin/python3", "/opt/ace-os/setup.py"])
            root.destroy()

    install = t.primary_button(actions, text="Install", command=confirm,
                        padx=28, pady=10, font=(t.PIXEL, 11),
                        highlightbackground=t.PANEL, highlightthickness=2)
    install.pack(side="right")
    tooltip(install, "Review the target, profile and selected apps before installing.")
    refresh = tk.Button(actions, text="Refresh", bg=t.PANEL, fg=t.INK, command=refresh_disks,
                        padx=12, pady=4, font=(t.BODY, 14))
    refresh.pack(side="left", padx=8)
    desktop = tk.Button(actions, text="Open live desktop", bg=t.PANEL, fg=t.INK, command=leave,
                        padx=12, pady=4, font=(t.BODY, 14))
    desktop.pack(side="left")
    def poweroff():
        try:
            subprocess.run(["systemctl", "poweroff"], capture_output=True, text=True,
                           check=True, timeout=8)
        except (OSError, subprocess.SubprocessError) as error:
            state.set(f"Could not shut down the VM. {error}")

    shutdown = tk.Button(actions, text="Shut down", bg=t.PANEL, fg=t.INK,
                         command=poweroff, state="disabled", padx=12, pady=4, font=(t.BODY, 14))
    shutdown.pack(side="left", padx=(8, 0))
    root.protocol("WM_DELETE_WINDOW", leave)
    refresh_disks()
    receive()
    root.mainloop()


if __name__ == "__main__":
    main()
