"""Local account controls for Ace Settings. Authentication uses the system PAM tools."""
import grp
import os
import pwd
import re
import shutil
import subprocess
import tkinter as tk
from tkinter import ttk

from . import login_configuration, theme as t


def controls(window, page):
    body = tk.Frame(page, bg=t.BG)
    body.pack(fill="both", expand=True, padx=16, pady=12)
    body.columnconfigure(1, weight=1)
    current = pwd.getpwuid(os.getuid()).pw_name
    try:
        admin_group = grp.getgrnam("sudo").gr_gid
        admin = admin_group == os.getgid() or admin_group in os.getgroups()
    except KeyError:
        admin = False
    local = tk.StringVar()
    name = tk.StringVar()
    role = tk.StringVar(value="Standard")
    status = tk.StringVar()

    def row(index, title, widget):
        tk.Label(body, text=title, bg=t.BG, fg=t.INK).grid(row=index, column=0, sticky="w", padx=(0, 8))
        widget.grid(row=index, column=1, sticky="ew", pady=5)
    users = ttk.Combobox(body, textvariable=local, state="readonly")
    row(0, "Local account", users)
    def refresh():
        accounts = (sorted(p.pw_name for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000)
                    if admin else [current])
        users.configure(values=accounts)
        if local.get() not in accounts:
            local.set(current if current in accounts else next(iter(accounts), ""))
    refresh()

    def run(title, argv):
        try:
            child = subprocess.Popen(["xterm", "-T", title, "-e", *argv])
        except OSError as error:
            status.set(str(error))
            return
        status.set("Complete the password prompts in the account window.")
        def finished():
            if not window.winfo_exists():
                return
            if child.poll() is None:
                window.after(500, finished)
                return
            refresh()
            status.set("Account change completed." if child.returncode == 0 else
                       "The change was cancelled or the system declined it.")
        window.after(400, finished)

    def password():
        selected = local.get()
        if selected:
            args = ["/usr/bin/passwd"] if selected == current else ["sudo", "--", "/usr/bin/passwd", selected]
            run("Change account password", args)
    t.primary_button(body, text="Change password", command=password).grid(row=1, column=1, sticky="w")
    def create():
        login = name.get()
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", login):
            status.set("Use a lower-case username beginning with a letter.")
            return
        run("Create an Ace OS account", ["sudo", "--", "/usr/bin/python3", "-I",
            "/opt/ace-os/desktop/create_account.py", login, role.get().lower()])
    if admin:
        ttk.Separator(body).grid(row=2, columnspan=2, sticky="ew", pady=12)
        row(3, "New username", ttk.Entry(body, textvariable=name))
        row(4, "Account type", ttk.Combobox(body, textvariable=role, state="readonly",
                                            values=("Standard", "Administrator")))
        t.primary_button(body, text="Create account", command=create).grid(row=5, column=1, sticky="w")
        choices = {"Type username": "manual", "List users and pictures": "list"}
        mode = tk.StringVar(value=next(name for name, key in choices.items()
                                       if key == login_configuration.read_mode()))
        row(6, "Sign-in screen", ttk.Combobox(body, textvariable=mode, state="readonly",
                                              values=tuple(choices)))

        def apply_mode():
            run("Change the Ace sign-in screen", ["sudo", "--", "/usr/bin/python3", "-I",
                "/opt/ace-os/desktop/login_configuration.py", choices[mode.get()]])

        t.secondary_button(body, text="Apply to next sign-in", command=apply_mode).grid(row=7, column=0, columnspan=2, sticky="w")
    tool = shutil.which("dm-tool")
    if tool and os.environ.get("XDG_SEAT_PATH"):
        def switch_account():
            try:
                child = subprocess.Popen([tool, "switch-to-greeter"],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                status.set("Could not start the sign-in screen.")
                return
            switch.configure(state="disabled")

            def switched():
                if child.poll() is None:
                    window.after(200, switched)
                    return
                switch.configure(state="normal")
                if child.returncode:
                    status.set("Could not open the sign-in screen from this session.")

            window.after(200, switched)

        switch = t.secondary_button(body, text="Switch account", command=switch_account)
        switch.grid(row=8, column=1, sticky="w", pady=(6, 0))

    tk.Label(body, textvariable=status, fg=t.MUTED, bg=t.BG, wraplength=410, justify="left").grid(
        row=9, columnspan=2, sticky="w", pady=9)
