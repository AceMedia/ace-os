# SPDX-License-Identifier: GPL-3.0-or-later
"""Ace Boot Studio, a desktop front end for composing and writing Ace boot media."""

import argparse
import queue
import re
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from boot_studio_media import ENTRIES, PRESETS, compose

TARGETS = {
    "auto": (
        "Auto-detect x64 UEFI",
        "Use the shared x64 release. Ace probes graphics, input and networking at boot.",
        "chip",
    ),
    "surface-x64": (
        "Microsoft Surface",
        "Intel Surface tablets with a Type Cover. The shared x64 release includes Surface support.",
        "surface",
    ),
    "pc-intel": (
        "Intel PC",
        "Prefer Intel graphics when the machine has a matching GPU.",
        "chip",
    ),
    "pc-amd": ("AMD PC", "Prefer the detected AMD graphics device.", "chip"),
    "pc-nvidia": (
        "NVIDIA PC",
        "Prefer a matching NVIDIA device on a desktop or laptop.",
        "chip",
    ),
    "steam-deck": (
        "Steam Deck",
        "x64 handheld profile with an AMD graphics preference.",
        "handheld",
    ),
    "raspberry-pi": (
        "Raspberry Pi",
        "Use a matching Raspberry Pi release and board boot files.",
        "board",
    ),
    "uconsole-cm4": (
        "uConsole CM4",
        "Choose a native release for the CM4 and uConsole carrier.",
        "uconsole",
    ),
    "uconsole-cm5": (
        "uConsole CM5",
        "Experimental Console image with the CM5 carrier drivers.",
        "uconsole",
    ),
    "intel-mac": (
        "Intel Mac",
        "x64 UEFI boot. Model and firmware compatibility vary.",
        "laptop",
    ),
    "apple-silicon": (
        "Apple silicon Mac",
        "ARM64 release for a Mac prepared with an Asahi UEFI environment.",
        "laptop",
    ),
}
BOARD_TARGETS = {"raspberry-pi", "uconsole-cm4", "uconsole-cm5", "apple-silicon"}
FLAVOURS = {
    "mini": (
        "Ace Mini",
        "Start the network installer. Download Ace OS over Wi-Fi or Ethernet on x64 UEFI.",
        "radio",
    ),
    "full": (
        "Ace Full",
        "Complete desktop with live boot, persistence and drive installation.",
        "desktop",
    ),
    "lite": (
        "Ace Lite",
        "Boot directly into the lightweight desktop.",
        "desktop",
    ),
    "recovery": (
        "Ace Recovery and diagnostics",
        "Read-only recovery and device diagnostics.",
        "recovery",
    ),
    "everything": (
        "Everything",
        "Offer all the available boot modes on one drive.",
        "board",
    ),
    "custom": (
        "Custom selection",
        "Choose exactly which entries appear in the boot menu.",
        "chip",
    ),
}
MODE_NAMES = {
    "console": "Command line",
    "mini": "Ace Mini · network installer",
    "full": "Ace Full · live desktop",
    "light": "Ace Lite · lightweight desktop",
    "persistent": "Persistent desktop",
    "installer": "Install to an internal drive",
    "recovery": "File recovery",
    "diagnostics": "Read-only diagnostics",
}
ICONS = {
    "chip": (
        "001010100",
        "011111110",
        "110000011",
        "010111010",
        "110101011",
        "010111010",
        "110000011",
        "011111110",
        "001010100",
    ),
    "desktop": (
        "111111111",
        "100000001",
        "100000001",
        "100000001",
        "111111111",
        "000010000",
        "001111100",
    ),
    "surface": (
        "011111111110",
        "120000000021",
        "120022200021",
        "120022200021",
        "120000000021",
        "111111111111",
        "001000001000",
        "011111111110",
        "133330033331",
        "111111111111",
    ),
    "uconsole": (
        "001111111100",
        "012222222210",
        "012000000210",
        "012222222210",
        "013110011310",
        "013333333310",
        "013333333310",
        "013303303310",
        "001111111100",
        "010000000010",
    ),
    "laptop": (
        "001111100",
        "001000100",
        "001000100",
        "001000100",
        "011111110",
        "111111111",
    ),
    "handheld": (
        "011111110",
        "111111111",
        "100111001",
        "110111011",
        "100111001",
        "011111110",
    ),
    "board": (
        "011111100",
        "110000111",
        "100110101",
        "100110111",
        "101000101",
        "110111111",
        "011111100",
    ),
    "radio": (
        "011111110",
        "110000011",
        "001111100",
        "010000010",
        "000111000",
        "000010000",
    ),
    "recovery": (
        "000111000",
        "000111000",
        "111111111",
        "111111111",
        "111111111",
        "000111000",
        "000111000",
    ),
}
BG, RAIL, FACE, EDGE = "#191b1c", "#101415", "#222627", "#424a49"
INK, MUTED, ORANGE, MINT = "#f1eee9", "#b0b9b5", "#ffa52d", "#91dece"
RELEASES = "https://github.com/AceMedia/ace-os/releases/tag/network-installer-preview-4"
# The name and byte count select the published digest. compose() checks the
# complete file against it before reading the boot configuration or payload.
KNOWN = {
    "full": (
        ("Ace-installer-preview.iso", 1920925696, "19a62559f91258e257b3ec1101c3376c27d7a1c0cbc35cf648d52f15726963da"),
        ("Ace-installer-preview.iso", 1920729088, "8c493ec2d196ab75585487599c342f0e8569afa913b68cb6799146967453fd55"),
        ("Ace-installer-preview.iso", 1919221760, "f5338a0fae7771fbe1bf223c773605e6370caf578d831af513dd7ab2551cbfe6"),
        ("ace-uefi-usb-0a4b915.iso", 1915027456, "88b871a044431822fd93591079fe20b1da372267b876d6ae277b3de2a6250fd6"),
    ),
    "mini": (
        ("Ace-Network-Installer.img", 47185920, "f01756086d5fefd145c6c5aeba659e261b9e21b5a7558771246841d7f192edc3"),
        ("Ace-Network-Installer.img", 51380224, "8c98a12b6d8583cd83979da7c71a75b99f5e6a105ecdcb8829fef3e3aaf73d69"),
        ("Ace-Surface-Installer.img", 51380224, "075772ea176cb8792c9ed9075eb78a66b6d68c4104f1e1f8cddf8080b22eea99"),
        ("Ace-Surface-WiFi.img", 51380224, "3a99acb2d603c5dee9e7587f608e1ff190e7c551116124bdf14e5626de202628"),
    ),
}


def published_digest(role, filename):
    if not filename:
        return ""
    path = Path(filename)
    try:
        size = path.stat().st_size
        eligible = {digest for _, length, digest in KNOWN[role] if length == size}
        if not eligible:
            return ""
        named = {digest for name, length, digest in KNOWN[role]
                 if length == size and name.casefold() == path.name.casefold()}
        if len(named) == 1:
            return named.pop()
        # A renamed file can use its sidecar to identify a recognised release.
        sidecar = Path(str(path) + ".sha256")
        if sidecar.is_file() and sidecar.stat().st_size < 4096:
            fields = sidecar.read_text().split()
            if fields and fields[0].lower() in eligible:
                return fields[0].lower()
    except (OSError, UnicodeError):
        pass
    return ""


def label(parent, text, size=11, colour=INK, bold=False, bg=BG, **options):
    return tk.Label(
        parent,
        text=text,
        anchor="w",
        justify="left",
        bg=bg,
        fg=colour,
        font=("TkDefaultFont", size, "bold" if bold else "normal"),
        **options,
    )


def button(parent, text, action, primary=False):
    return tk.Button(
        parent,
        text=text,
        command=action,
        bd=0,
        relief="flat",
        cursor="hand2",
        bg=ORANGE if primary else FACE,
        fg=RAIL if primary else INK,
        activebackground=MINT,
        activeforeground=RAIL,
        font=("TkDefaultFont", 10, "bold"),
        padx=15,
        pady=8,
        highlightthickness=1,
        highlightbackground=EDGE,
        highlightcolor=MINT,
    )


def icon(parent, kind, selected):
    bg = "#32312b" if selected else FACE
    panel = tk.Canvas(parent, width=42, height=40, bg=bg, bd=0, highlightthickness=0)
    grid = ICONS.get(kind, ICONS["chip"])
    offset = (40 - len(grid) * 3) // 2
    left = (42 - len(grid[0]) * 3) // 2
    colours = {"1": ORANGE if selected else MINT, "2": "#719e9c", "3": MUTED}
    for y, row in enumerate(grid):
        for x, bit in enumerate(row):
            if bit in colours:
                panel.create_rectangle(
                    left + x * 3,
                    offset + y * 3,
                    left + (x + 1) * 3,
                    offset + y * 3 + 3,
                    fill=colours[bit],
                    outline="",
                )
    return panel


class Studio:
    steps = ("Hardware", "Flavour", "Image sources", "Destination", "Create and verify")

    def __init__(self, root, options):
        self.root = root
        root.title("Ace Boot Studio")
        root.geometry("960x690")
        root.minsize(780, 570)
        root.configure(bg=BG)
        self.target = options.hardware
        self.board_entries = ()
        self.flavour = options.flavour
        self.entries = set(PRESETS["full" if options.flavour == "custom" else options.flavour])
        self.files = {
            "mini": options.mini or "",
            "full": options.full or "",
            "board": "",
        }
        self.hashes = {role: published_digest(role, self.files[role]) for role in KNOWN}
        self.output = ""
        self.write_drive = False
        self.step = 0
        self.busy = False
        self.result = None
        self.events = queue.Queue()
        self.scroll_positions = {}
        assets = Path(__file__).resolve().parent
        logo = assets / "boot-studio.png"
        if not logo.is_file():
            logo = assets.parent / "prototype" / "brand" / "boot-studio.png"
        self.logo = tk.PhotoImage(file=str(logo)) if logo.is_file() else None
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.rail = tk.Frame(root, bg=RAIL, width=186)
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)
        self.body = tk.Frame(root, bg=BG)
        self.body.pack(side="left", fill="both", expand=True)
        self.root.after(90, self.poll)
        self.render()

    def set_step(self, step):
        if self.busy:
            return
        self.step = step
        self.result = None
        self.render()

    def rail_items(self):
        for item in self.rail.winfo_children():
            item.destroy()
        mark = (
            tk.Label(self.rail, image=self.logo, bg=RAIL, bd=0)
            if self.logo
            else label(self.rail, "ACE", 28, ORANGE, True, RAIL)
        )
        mark.pack(anchor="w", padx=18, pady=(18, 26))
        if not self.logo:
            label(self.rail, "Boot Studio", 12, INK, True, RAIL).pack(anchor="w", padx=22)
        for n, name in enumerate(self.steps):
            active = n == self.step
            row = tk.Frame(self.rail, bg=FACE if active else RAIL)
            row.pack(fill="x", pady=2)
            tk.Frame(row, width=3, bg=ORANGE if active else RAIL).pack(
                side="left", fill="y"
            )
            control = tk.Button(
                row,
                text=name,
                anchor="w",
                bd=0,
                relief="flat",
                fg=INK if n <= self.step else MUTED,
                bg=row["bg"],
                activebackground=FACE,
                activeforeground=INK,
                padx=18,
                pady=12,
                font=("TkDefaultFont", 10, "bold" if active else "normal"),
                command=lambda i=n: self.set_step(i),
            )
            control.pack(fill="x")
            if n > self.step or self.busy:
                control.configure(state="disabled", disabledforeground=MUTED)

    def render(self):
        self.rail_items()
        for item in self.body.winfo_children():
            item.destroy()
        self.scroller = None
        titles = (
            "Choose the target computer",
            "Choose a boot flavour",
            "Select release files",
            "Choose where to save the image",
            "Create your boot image",
        )
        descriptions = (
            "Choose the machine you’ll boot. You can build its media from another computer.",
            ("The native board image determines which boot modes are available."
             if self.target in BOARD_TARGETS else
             "Create Ace Mini, Ace Lite, Ace Full or mix compatible modes in one boot menu."),
            "Use the release files and expected SHA-256 for this selection.",
            "Keep a disk image for manual use or open it in the removable-drive writer.",
            "Check the target, boot menu and destination before starting.",
        )
        wrap = tk.Frame(self.body, bg=BG)
        wrap.pack(fill="x", padx=24, pady=(20, 10))
        label(wrap, titles[self.step], 20, INK, True).pack(fill="x")
        label(wrap, descriptions[self.step], 10, MUTED, wraplength=550).pack(
            fill="x", pady=(4, 0)
        )
        bar = tk.Frame(self.body, bg=RAIL)
        bar.pack(side="bottom", fill="x")
        if self.step:
            back = button(bar, "Back", lambda: self.set_step(self.step - 1))
            back.pack(side="left", padx=16, pady=10)
            if self.busy:
                back.configure(state="disabled")
        self.next_btn = button(
            bar, "Create image" if self.step == 4 else "Continue", self.advance, True
        )
        self.next_btn.pack(side="right", padx=16, pady=10)
        content = tk.Frame(self.body, bg=BG)
        content.pack(fill="both", expand=True, padx=24, pady=(0, 12))
        if self.step in (0, 1, 2):
            outer = content
            self.scroller = tk.Canvas(outer, bg=BG, highlightthickness=0)
            vs = ttk.Scrollbar(outer, orient="vertical", command=self.scroller.yview)
            self.scroller.configure(yscrollcommand=vs.set)
            vs.pack(side="right", fill="y")
            self.scroller.pack(fill="both", expand=True)
            content = tk.Frame(self.scroller, bg=BG)
            view = self.scroller.create_window(0, 0, anchor="nw", window=content)
            content.bind(
                "<Configure>",
                lambda _: self.scroller.configure(
                    scrollregion=self.scroller.bbox("all")
                ),
            )
            self.scroller.bind(
                "<Configure>",
                lambda e: self.scroller.itemconfigure(view, width=e.width),
            )
            content.bind(
                "<Map>", lambda _: self.root.after_idle(self.restore_scroll), add="+"
            )
            self.root.bind("<MouseWheel>", self.wheel)
            self.root.bind("<Button-4>", self.wheel)
            self.root.bind("<Button-5>", self.wheel)
        if self.step == 0:
            for key, data in TARGETS.items():
                self.card(content, key, data, key == self.target, self.choose_target)
        elif self.step == 1 and self.target in BOARD_TARGETS:
            label(content, "Use the board release’s boot menu", 12, INK, True).pack(fill="x")
            label(content, "Choose the matching board manifest on the next screen. Its boot modes will appear in the review.",
                  10, MUTED, wraplength=470).pack(fill="x", pady=(4, 0))
        elif self.step == 1:
            for key, data in FLAVOURS.items():
                self.card(content, key, data, key == self.flavour, self.choose_flavour)
            if self.flavour == "custom":
                for key in ENTRIES:
                    value = tk.BooleanVar(value=key in self.entries)
                    item = tk.Checkbutton(
                        content,
                        text=MODE_NAMES[key],
                        variable=value,
                        anchor="w",
                        command=lambda k=key, v=value: self.toggle(k, v.get()),
                        fg=INK,
                        bg=BG,
                        activebackground=BG,
                        activeforeground=INK,
                        selectcolor=FACE,
                    )
                    item.var = value
                    item.pack(fill="x", pady=1)
        elif self.step == 2:
            self.sources(content)
        elif self.step == 3:
            self.destination(content)
        else:
            self.review(content)

    def wheel(self, e):
        if self.scroller and self.scroller.winfo_exists():
            step = -1 if e.num == 4 or getattr(e, "delta", 0) > 0 else 1
            self.scroller.yview_scroll(step * 3, "units")

    def restore_scroll(self):
        if self.scroller and self.scroller.winfo_exists():
            self.scroller.yview_moveto(self.scroll_positions.get(self.step, 0))

    def card(self, parent, key, data, selected, action):
        title, detail, kind = data
        bg = "#32312b" if selected else FACE
        row = tk.Frame(
            parent,
            bg=bg,
            highlightthickness=1,
            highlightbackground=ORANGE if selected else EDGE,
        )
        row.pack(fill="x", pady=3)
        pic = icon(row, kind, selected)
        pic.pack(side="left", padx=(9, 5))
        text = tk.Frame(row, bg=bg)
        text.pack(side="left", fill="both", expand=True, pady=6)
        name = label(text, title, 11, INK, True, bg)
        name.pack(fill="x")
        sub = label(text, detail, 9, MUTED, False, bg, wraplength=450)
        sub.pack(fill="x")
        radio = tk.Button(
            row,
            text="●" if selected else "○",
            font=("TkDefaultFont", 14),
            width=2,
            bg=bg,
            fg=ORANGE if selected else MUTED,
            bd=0,
            relief="flat",
            activebackground=bg,
            activeforeground=ORANGE,
            command=lambda: action(key),
        )
        radio.pack(side="right", padx=6)
        for widget in (row, pic, text, name, sub):
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda _, k=key: action(k))

    def choose_target(self, key):
        self.scroll_positions[0] = self.scroller.yview()[0]
        self.target = key
        self.board_entries = ()
        self.render()

    def choose_flavour(self, key):
        self.scroll_positions[1] = self.scroller.yview()[0]
        self.flavour = key
        if key != "custom":
            self.entries = set(PRESETS[key])
        self.render()

    def toggle(self, key, on):
        if on:
            self.entries.add(key)
        else:
            self.entries.discard(key)

    def selected_modes(self):
        if self.target in BOARD_TARGETS:
            return self.board_entries
        return tuple(key for key in ENTRIES if key in self.entries)

    def roles(self):
        if self.target in BOARD_TARGETS:
            return ["board"]
        return (["full"] if self.entries - {"mini"} else []) + (
            ["mini"] if "mini" in self.entries else []
        )

    def sources(self, parent):
        button(parent, "Open Ace OS releases", lambda: webbrowser.open(RELEASES)).pack(anchor="w")
        for role in self.roles():
            title = {
                "board": "Board-specific Ace release manifest",
                "full": "Full x64 release (.iso)",
                "mini": "Ace Mini network image (.img)",
            }[role]
            label(parent, title, 12, INK, True).pack(fill="x", pady=(10, 3))
            if role == "mini":
                label(parent, f"Target: {TARGETS[self.target][0]}. The shared x64 Mini probes network devices at boot.",
                      10, MUTED, wraplength=530).pack(fill="x")
                button(parent, "Get Ace Mini", lambda: webbrowser.open(
                    f"{RELEASES.replace('/tag/', '/download/')}/Ace-Network-Installer.img"
                )).pack(anchor="w", pady=(2, 4))
            if role == "board":
                label(
                    parent,
                    "Choose a release for this board. Its checksum and boot layout are checked before export.",
                    10,
                    MUTED,
                    wraplength=530,
                ).pack(fill="x")
            value = tk.StringVar(value=self.hashes[role]) if role != "board" else None
            self.file_row(parent, role, value)
            if value is not None:
                label(parent, "Expected SHA-256", 9, MUTED).pack(fill="x", pady=(5, 2))
                value.trace_add(
                    "write",
                    lambda *_, k=role, v=value: self.hashes.update(
                        {k: v.get().strip()}
                    ),
                )
                self.entry(parent, value).pack(fill="x")

    def entry(self, parent, var):
        return tk.Entry(
            parent,
            textvariable=var,
            fg=INK,
            bg=FACE,
            insertbackground=ORANGE,
            relief="flat",
            highlightthickness=1,
            highlightbackground=EDGE,
            highlightcolor=MINT,
        )

    def file_row(self, parent, role, digest):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=3)
        value = tk.StringVar(value=self.files[role])
        def changed(*_):
            self.files[role] = value.get()
            if digest is not None:
                digest.set(published_digest(role, self.files[role]))

        value.trace_add("write", changed)
        self.entry(row, value).pack(side="left", fill="x", expand=True, ipady=6)

        def pick():
            path = filedialog.askopenfilename(
                title="Choose release file", parent=self.root
            )
            if not path:
                return
            value.set(path)

        button(row, "Browse", pick).pack(side="right", padx=(6, 0))

    def destination(self, parent):
        label(parent, "Disk image (.img)", 12, INK, True).pack(fill="x", pady=(12, 4))
        value = tk.StringVar(value=self.output)
        value.trace_add(
            "write", lambda *_: setattr(self, "output", value.get().strip())
        )
        self.entry(parent, value).pack(fill="x", ipady=6)

        def pick():
            path = filedialog.asksaveasfilename(
                parent=self.root,
                defaultextension=".img",
                initialfile=f"Ace-{self.target}-{'native' if self.target in BOARD_TARGETS else self.flavour}.img",
                filetypes=[("Disk image", "*.img")],
            )
            if path:
                value.set(path)

        button(parent, "Choose image location", pick).pack(anchor="w", pady=7)
        open_writer = tk.BooleanVar(value=self.write_drive)
        check = tk.Checkbutton(
            parent,
            text="Open Raspberry Pi Imager after verification",
            variable=open_writer,
            command=lambda: setattr(self, "write_drive", open_writer.get()),
            bg=BG,
            fg=INK,
            selectcolor=FACE,
            activebackground=BG,
            activeforeground=INK,
            anchor="w",
        )
        check.var = open_writer
        check.pack(fill="x", pady=(18, 2))
        label(
            parent,
            "The native writer lets you choose a removable drive, confirm erasure and verify the write.",
            10,
            MUTED,
            wraplength=510,
        ).pack(fill="x")

    def review(self, parent):
        for name, value in (
            ("Hardware", TARGETS[self.target][0]),
            (
                "Boot menu",
                ", ".join(MODE_NAMES[k] for k in self.selected_modes()),
            ),
            ("Image", self.output),
        ):
            label(parent, name, 9, MINT, True).pack(fill="x", pady=(8, 0))
            label(parent, value, 11, INK, wraplength=510).pack(fill="x")
        self.status = label(parent, "", 10, MUTED, wraplength=520)
        self.status.pack(fill="x", pady=(20, 6))
        self.progress = ttk.Progressbar(parent, maximum=100)
        self.progress.pack(fill="x")

    def advance(self):
        if self.busy:
            return
        try:
            if self.result:
                self.set_step(0)
                return
            if self.step == 1 and self.target not in BOARD_TARGETS and not self.entries:
                raise ValueError("Choose at least one boot mode.")
            if self.step == 2:
                for role in self.roles():
                    if not Path(self.files[role]).is_file():
                        raise ValueError(
                            "Choose an existing release file for each source."
                        )
                    if role != "board" and not re.fullmatch(
                        "[0-9a-fA-F]{64}", self.hashes[role]
                    ):
                        raise ValueError("Enter the release’s 64-character SHA-256.")
                if "board" in self.roles():
                    from boot_studio_platform import read_board_manifest

                    board = read_board_manifest(Path(self.files["board"]), self.target)
                    self.board_entries = tuple(board["entries"])
            if self.step == 3:
                dest = Path(self.output)
                if (
                    dest.suffix.lower() != ".img"
                    or not dest.parent.is_dir()
                    or dest.exists()
                ):
                    raise ValueError(
                        "Choose a new .img filename in an existing folder."
                    )
            if self.step < 4:
                self.set_step(self.step + 1)
                return
            self.start_build()
        except (ValueError, OSError, ImportError) as err:
            messagebox.showerror("Ace Boot Studio", str(err), parent=self.root)

    def start_build(self):
        self.busy = True
        self.rail_items()
        self.next_btn.configure(state="disabled")
        self.status.configure(text="Checking the release files…")
        modes = self.selected_modes()

        def job():
            def report(stage, done, total):
                self.events.put(("progress", (stage, done, total)))

            try:
                if self.target in BOARD_TARGETS:
                    from boot_studio_platform import export_board

                    result = export_board(
                        Path(self.output),
                        modes,
                        hardware=self.target,
                        manifest=Path(self.files["board"]),
                        progress=report,
                    )
                else:
                    args = {}
                    for role in self.roles():
                        args["mini_image" if role == "mini" else "full_iso"] = (
                            self.files[role]
                        )
                        args[role + "_sha256"] = self.hashes[role]
                    result = compose(
                        Path(self.output),
                        modes,
                        hardware=self.target,
                        progress=report,
                        **args,
                    )
                warning = ""
                if self.write_drive:
                    try:
                        from boot_studio_writer import launch_imager

                        launch_imager(
                            Path(self.output), result["sha256"], result["size_bytes"]
                        )
                    except Exception as error:
                        warning = " The image is ready. " + str(error)
                self.events.put(("complete", (result, warning)))
            except Exception as error:
                self.events.put(("error", str(error)))

        threading.Thread(target=job, daemon=True).start()

    def poll(self):
        while True:
            try:
                kind, data = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                phase, done, total = data
                self.status.configure(text=phase)
                self.progress.configure(value=100 * done / total if total else 0)
            elif kind == "complete":
                self.result, warning = data
                self.busy = False
                self.progress.configure(value=100)
                self.status.configure(
                    text="Image verified. " + str(Path(self.output).name) + warning,
                    fg=MINT,
                )
                self.next_btn.configure(text="Create another", state="normal")
                self.rail_items()
            else:
                self.busy = False
                self.status.configure(text=data, fg=ORANGE)
                self.next_btn.configure(state="normal")
                self.rail_items()
        self.root.after(90, self.poll)

    def close(self):
        if self.busy:
            messagebox.showinfo(
                "Ace Boot Studio",
                "Wait for the current image operation to finish.",
                parent=self.root,
            )
        else:
            self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full")
    parser.add_argument("--mini")
    parser.add_argument("--hardware", choices=TARGETS, default="auto")
    parser.add_argument("--flavour", choices=FLAVOURS, default="full")
    options = parser.parse_args()
    root = tk.Tk()
    Studio(root, options)
    root.mainloop()


if __name__ == "__main__":
    main()
