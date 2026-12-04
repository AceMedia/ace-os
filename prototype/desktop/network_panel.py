"""Pixel network indicator and the desktop connection chooser."""
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import messagebox, ttk

from . import panel_colours, theme as t
from .network_manager import Network, WIFI


def safe_error(exc):
    if isinstance(exc, ValueError):
        return str(exc)
    name = getattr(exc, "get_dbus_name", lambda: "")() or ""
    if "Permission" in name or "Denied" in name or "Authorized" in name:
        return "Permission denied. Use the active local desktop session to change networking."
    if "NoReply" in name or "Timeout" in name:
        return "NetworkManager timed out. Check the adapter and try again."
    if "Secrets" in name:
        return "Wi-Fi authentication failed. Check the password or forget the saved profile."
    if "NotAllowed" in name:
        return "Scanning is unavailable. Check the radio switch and try again."
    if "UnknownObject" in name or "UnknownMethod" in name:
        return "The connection or network disappeared. Refresh and try again."
    return "NetworkManager is unavailable or the connection failed. Check the adapter and try again."


def request(widget, operation, done):
    results = Queue()

    def worker():
        manager = None
        try:
            manager = Network()
            results.put((operation(manager), ""))
        except Exception as exc:
            results.put((None, safe_error(exc)))
        finally:
            if manager is not None:
                manager.close()

    def poll():
        try:
            value, error = results.get_nowait()
        except Empty:
            widget.after(120, poll)
        else:
            done(value, error)

    Thread(target=worker, daemon=True).start()
    widget.after(120, poll)


def wifi_label(state):
    name = state.get("name")
    signal = state.get("signal")
    label = f"Wi-Fi: {name}" if name else "Wi-Fi connected"
    return f"{label} ({signal}%)" if signal is not None else label


def describe(s):
    parts = []
    if s["wired"]:
        parts.append("Ethernet connected" if s["wired_connected"] else "Ethernet cable detected" if s["carrier"] else "Ethernet unplugged")
    if s["wireless_connected"]:
        parts.append(wifi_label(s))
    elif s["wifi"]:
        parts.append("Wi-Fi hardware switch is off" if not s["hardware"] else "Wi-Fi disconnected" if s["enabled"] else "Wi-Fi switched off")
    parts.extend(f"{interface}: {address}" for interface, address in (*s.get("addresses", ()), *s.get("ipv6", ())))
    return " · ".join(parts) or "No network adapter detected"


class Indicator:
    def __init__(self, parent, desktop, preferences):
        self.preferences = preferences
        self.desktop = desktop
        self.image = tk.PhotoImage(master=parent, width=28, height=28)
        self.button = tk.Button(parent, text="Network connections", image=self.image, width=32,
                                command=self.open, takefocus=True, relief="flat", bd=0, highlightthickness=0)
        self.window = None
        self.state = {}
        self.last_connected = None
        self.rendered = None
        self.colours = (t.PANEL, t.INK, t.PANEL, t.MUTED, t.ORANGE)
        self.poll()

    def style(self, surface, ink, hover, muted, accent, _):
        self.colours = surface, ink, hover, panel_colours.readable(surface, "#808080", 2.5), accent
        self.button.configure(bg=surface, activebackground=hover)
        self.draw()

    def draw(self):
        _, _, _, muted, accent = self.colours
        wired = self.state.get("carrier", False)
        connected = self.state.get("wired_connected", False)
        signal = self.state.get("signal")
        bars = min(4, max(1, (signal + 24) // 25)) if self.state.get("wireless_connected") and signal is not None else 0
        key = (wired, connected, bars, muted, accent)
        if key == getattr(self, "rendered", None):
            return
        self.rendered = key
        self.image.blank()
        if wired:
            colour = accent if connected else muted
            scale = 2 if bars else 3
            left, top = (0, 6) if bars else (2, 2)
            for y, row in enumerate(("########", "#......#", "#.#..#.#", "#.#..#.#", "#......#", "##....##", ".##..##.", "..####..")):
                for x, v in enumerate(row):
                    if v == "#":
                        px, py = left + x * scale, top + y * scale
                        self.image.put(colour, to=(px, py, px + scale, py + scale))
        if not wired or bars:
            left, pitch, width, step, bottom = (16, 3, 2, 3, 22) if wired else (2, 6, 4, 5, 25)
            for i in range(4):
                x = left + pitch * i
                self.image.put(accent if i < bars else muted,
                               to=(x, bottom - (i + 1) * step, x + width, bottom))

    def poll(self):
        def update(state, error):
            self.state = state or {}
            self.draw()
            if not error and state is not None:
                connected = bool(state.get("connected"))
                previous = self.last_connected
                self.last_connected = connected
                if previous is False and connected:
                    self.desktop.event_generate("<<AceNetworkReconnected>>", when="tail")
            self.button.after(6000, self.poll)
        request(self.button, lambda nm: nm.status(), update)

    def open(self):
        b = self.button
        surface, ink, hover, muted, accent = self.colours
        menu = tk.Menu(b, tearoff=False, bg=surface, fg=ink, activebackground=hover,
                       activeforeground=ink, disabledforeground=ink, bd=1, relief="solid")
        state = self.state
        if state.get("wired_connected"):
            menu.add_command(label="Ethernet connected", state="disabled")
        if state.get("wireless_connected"):
            menu.add_command(label=wifi_label(state), state="disabled")
        if not state.get("connected"):
            menu.add_command(label="No active connection" if state else "Network status unavailable", state="disabled")
        for interface, address in (*state.get("addresses", ()), *state.get("ipv6", ())):
            menu.add_command(label=f"Copy {interface}: {address}",
                             command=lambda ip=address: self.copy_connection_text(ip, "IP address copied."))
        if state:
            menu.add_command(label="Copy connection details",
                             command=lambda: self.copy_connection_text(describe(state), "Connection details copied."))
        menu.add_separator()
        menu.add_command(label="Network settings…", command=self.settings)
        menu.update_idletasks()
        x, y = b.winfo_rootx(), b.winfo_rooty()
        width, height = menu.winfo_reqwidth(), menu.winfo_reqheight()
        edge = self.preferences.values["taskbar_edge"] if self.preferences else "bottom"
        if edge == "bottom":
            y -= height
        elif edge == "top":
            y += b.winfo_height()
        elif edge == "left":
            x += b.winfo_width()
        else:
            x -= width
        screen_width, screen_height = t.screen_size(b)
        x = max(0, min(x, screen_width - width))
        y = max(0, min(y, screen_height - height))
        b.winfo_toplevel().ace_network_menu = menu
        menu.bind("<Unmap>", lambda _: menu.after_idle(menu.destroy))
        menu.tk_popup(x, y)

    def copy_connection_text(self, text, confirmation):
        self.button.clipboard_clear()
        self.button.clipboard_append(text)
        self.desktop.ace_status.set(confirmation)

    def settings(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return
        view = Connections(self.desktop)
        self.window = view.window


class Connections:
    def __init__(self, parent):
        w = self.window = t.app_window(parent)
        w.title("Network connections")
        screen_width, screen_height = t.screen_size(w)
        w.geometry(f"{min(565, screen_width - 20)}x{min(465, screen_height - 55)}")
        self.frame = body = tk.Frame(w, borderwidth=0, highlightthickness=0)
        body.pack(fill="both", expand=True)
        self.status = tk.StringVar(w, "Reading network status…")
        self.summary = tk.StringVar(w)
        tk.Label(body, textvariable=self.summary, anchor="w", justify="left", wraplength=510).pack(fill="x", padx=10, pady=(8, 6))
        self.book, add_page = t.app_tabs(body)
        self.lists = []
        self.rows = [[], []]
        self.state = {}
        self.busy = False
        self.actions = []
        for title in ("Nearby Wi-Fi", "Saved connections"):
            tab = add_page(title)
            box = tk.Listbox(tab, height=6, exportselection=False, activestyle="dotbox",
                             borderwidth=0, highlightthickness=0)
            scroll = ttk.Scrollbar(tab, command=box.yview)
            box.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            box.pack(fill="both", expand=True)
            box.bind("<Double-1>", lambda _: self.connect())
            box.bind("<Return>", lambda _: self.connect())
            self.lists.append(box)
        self.toolbar = tk.Frame(body)
        self.toolbar.pack(fill="x", padx=8, pady=(6, 0))
        buttons = (("Connect", self.connect), ("Rescan", self.refresh), ("Hidden Wi-Fi", lambda: self.prompt()),
                   ("Ethernet", self.wired), ("Wi-Fi on/off", self.toggle), ("Disconnect", self.disconnect),
                   ("Forget saved", self.forget), ("IPv4 settings", self.ip_settings))
        for i, (label, fn) in enumerate(buttons):
            maker = t.primary_button if i == 0 else t.secondary_button
            b = maker(self.toolbar, text=label, command=lambda action=fn: self.action(action))
            b.grid(row=i//3, column=i%3, sticky="ew", padx=2, pady=2)
            self.toolbar.columnconfigure(i%3, weight=1)
            self.actions.append(b)
        tk.Label(body,textvariable=self.status, anchor="w", justify="left", wraplength=500).pack(fill="x", padx=10, pady=(2, 8))
        self.refresh()

    def action(self, fn):
        if not self.busy:
            fn()

    def work(self, msg, operation, on_success):
        if self.busy:
            return
        self.busy = True
        self.status.set(msg)

        def finish(value, error):
            self.busy = False
            if error:
                self.status.set(error)
            else:
                on_success(value)
        request(self.window, operation, finish)

    def refresh(self, message=""):
        def scan(nm):
            state = nm.status()
            rows = []
            error = ""
            if state["wifi"] and state["enabled"] and state["hardware"]:
                try:
                    rows = nm.scan(state["wifi"])
                except Exception as exc:
                    error = safe_error(exc)
            return state, rows, nm.profiles(), error

        def show(result):
            self.state, nearby, saved, error = result
            self.rows = [nearby, saved]
            self.summary.set(describe(self.state))
            for box in self.lists:
                box.delete(0, "end")
            for ssid, mode, strength, _ in nearby:
                self.lists[0].insert("end", f"{strength:3}%   {ssid.decode(errors='replace')}   ·   {mode}")
            for _, name, kind, _ in saved:
                self.lists[1].insert("end", f"{name}   ·   {'Wi-Fi' if kind == WIFI else 'Ethernet'}")
            self.status.set(error or message or (f"{len(nearby)} nearby networks" if nearby else "No nearby networks. Rescan or enter a hidden network."))
        self.work("Checking adapters and scanning…", scan, show)

    def selected(self):
        index = self.book.index("current")
        selected = self.lists[index].curselection()
        return index, self.rows[index][selected[0]] if selected else None

    def connect(self):
        if self.busy:
            return
        index, item = self.selected()
        if not item:
            self.status.set("Select a network or saved connection.")
            return
        if index:
            profile, _, kind, _ = item
            device = self.state.get("wifi" if kind == WIFI else "wired")
            if not device:
                self.status.set("The adapter for this profile is unavailable.")
                return
            self.work("Connecting…", lambda nm: nm.activate(profile, device), lambda _: self.refresh("Connected."))
        else:
            saved = next((row for row in self.rows[1] if row[2] == WIFI and row[3] == item[0]), None)
            if saved:
                self.work("Connecting with saved settings…", lambda nm: nm.activate(saved[0], self.state["wifi"]),
                          lambda _: self.refresh("Connected."))
            else:
                self.prompt(item)

    def prompt(self, item=None):
        device = self.state.get("wifi")
        if not device or not self.state.get("enabled") or not self.state.get("hardware"):
            self.status.set("Enable the Wi-Fi adapter before connecting.")
            return
        if item and item[1] in ("Legacy", "Enterprise"):
            self.status.set("Choose a configured profile from Saved connections for this authentication method.")
            return
        w = t.app_window(self.window)
        w.title("Join Wi-Fi")
        w.transient(self.window)
        w.grab_set()
        frm = tk.Frame(w, padx=15, pady=12)
        frm.pack(fill="both", expand=True)
        name = tk.StringVar(w, item[0].decode(errors="replace") if item else "")
        mode = tk.StringVar(w, item[1] if item else "WPA2")
        tk.Label(frm, text="Network name").pack(anchor="w")
        en = tk.Entry(frm, textvariable=name, state="readonly" if item else "normal", width=30)
        en.pack(fill="x")
        tk.Label(frm, text="Security").pack(anchor="w", pady=(6,0))
        ttk.Combobox(frm, textvariable=mode, values=["WPA2", "WPA3", "Open", "Enhanced open"], state="disabled" if item else "readonly").pack(fill="x")
        tk.Label(frm, text="Password").pack(anchor="w", pady=(6,0))
        pw = tk.Entry(frm, show="•", exportselection=False)
        pw.pack(fill="x")
        def sec(*_):
            pw.configure(state="normal" if mode.get() not in ("Open", "Enhanced open") else "disabled")
        mode.trace_add("write", sec)
        sec()
        remember = tk.BooleanVar(w, False)
        tk.Checkbutton(frm, text="Remember for my account", variable=remember).pack(anchor="w", pady=6)

        def go(*_):
            ssid = item[0] if item else name.get().encode()
            opts = (device, ssid, mode.get(), pw.get(), item[3] if item else "/", remember.get(), not item)
            w.destroy()
            self.work("Joining Wi-Fi…", lambda nm: nm.join(*opts), lambda _: self.refresh("Connected."))
        t.primary_button(frm, text="Join network", command=go).pack(fill="x")
        w.bind("<Return>", go)
        (pw if item else en).focus_set()

    def wired(self):
        device = self.state.get("wired")
        if not device or not self.state.get("carrier"):
            self.status.set("Connect an Ethernet cable to an available adapter.")
            return
        self.work("Connecting Ethernet…", lambda nm: nm.wired_up(device), lambda _: self.refresh("Ethernet connected."))

    def toggle(self):
        if not self.state.get("hardware") or not self.state.get("wifi"):
            self.status.set("No enabled hardware radio. Check the adapter or physical radio switch.")
            return
        self.work("Changing Wi-Fi radio…", lambda nm: nm.set_radio(not self.state["enabled"]), lambda _: self.refresh())

    def disconnect(self):
        both = self.state.get("wired_connected") and self.state.get("wireless_connected")
        wired = self.state.get("wired_connected")
        if both:
            wired = messagebox.askyesnocancel("Disconnect", "Disconnect Ethernet? Choose No for Wi-Fi.", parent=self.window)
            if wired is None:
                return
        device = self.state.get("wired" if wired else "wifi")
        if device:
            self.work("Disconnecting…", lambda nm: nm.disconnect(device), lambda _: self.refresh("Disconnected."))

    def ip_settings(self):
        index, row = self.selected()
        if not index or not row:
            self.status.set("Select a saved connection to edit its IPv4 settings.")
            return

        def edit(values):
            method, addr, gw, nameservers = values
            if method not in ("auto", "manual"):
                self.status.set("This profile uses specialised IPv4 settings.")
                return
            w = t.app_window(self.window)
            w.title("IPv4 settings")
            w.transient(self.window)
            w.grab_set()
            body = tk.Frame(w, padx=12, pady=12)
            body.pack(fill="both", expand=True)
            tk.Label(body, text=row[1]).pack(anchor="w")
            mode = tk.StringVar(w, "Manual" if method == "manual" else "Automatic (DHCP)")
            ttk.Combobox(body, state="readonly", textvariable=mode, values=["Automatic (DHCP)", "Manual"]).pack(fill="x")
            entries = []
            for label, initial in (("Addresses with prefix", addr), ("Gateway", gw), ("DNS servers", nameservers)):
                tk.Label(body, text=label).pack(anchor="w", pady=(5, 0))
                entry = tk.Entry(body, width=32)
                entry.insert(0, initial)
                entry.pack(fill="x")
                entries.append(entry)
            def format_mode(*_):
                for entry in entries[:2]:
                    entry.configure(state="normal" if mode.get() == "Manual" else "disabled")
            mode.trace_add("write", format_mode)
            format_mode()

            def save():
                args = (row[0], mode.get() == "Manual", *(e.get() for e in entries))
                w.destroy()
                self.work("Saving IPv4 settings…", lambda nm: nm.configure_ipv4(*args),
                          lambda _: self.refresh("IPv4 settings saved. Reconnect to apply them."))
            t.primary_button(body, text="Save settings", command=save).pack(fill="x", pady=(8,0))
        self.work("Reading IPv4 settings…", lambda nm: nm.ipv4(row[0]), edit)

    def forget(self):
        index, row = self.selected()
        if not index or not row:
            self.status.set("Select a saved connection to forget.")
            return
        if messagebox.askyesno("Forget connection", f"Forget {row[1]} on this computer?", parent=self.window):
            self.work("Removing profile…", lambda nm: nm.forget(row[0]), lambda _: self.refresh("Saved profile removed."))
