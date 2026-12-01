"""Keyboard-friendly Ace confirmation dialog."""
import tkinter as tk

from . import theme as t


def confirm(parent, heading, message, action):
    accepted = False
    window = tk.Toplevel(parent)
    window.withdraw()
    window.title(heading)
    window.transient(parent)
    window.resizable(False, False)
    body = tk.Frame(window, bg=t.PANEL, padx=22, pady=16)
    body.pack(fill="both", expand=True)
    width = min(420, parent.winfo_screenwidth() - 64)
    tk.Label(body, text=heading, bg=t.PANEL, fg=t.ORANGE, font=(t.BODY, 18),
             justify="left", wraplength=width).pack(anchor="w")
    tk.Label(body, text=message, bg=t.PANEL, fg=t.INK, font=(t.BODY, 13),
             justify="left", wraplength=width).pack(anchor="w", pady=(6, 15))
    buttons = tk.Frame(body, bg=t.PANEL)
    buttons.pack(fill="x")

    def close(value=False):
        nonlocal accepted
        accepted = value
        window.destroy()

    yes = tk.Button(buttons, text=action, command=lambda: close(True),
                    bg=t.ORANGE, fg=t.BG, font=(t.BODY, 13), padx=12, pady=4)
    yes.pack(side="right")
    no = tk.Button(buttons, text="Cancel", command=close, bg=t.BG, fg=t.INK,
                   font=(t.BODY, 13), padx=12, pady=4)
    no.pack(side="right", padx=(0, 8))
    for button in (no, yes):
        button.bind("<Return>", lambda event: event.widget.invoke())
    window.bind("<Escape>", lambda _: close())
    window.protocol("WM_DELETE_WINDOW", close)

    window.update_idletasks()
    x = max(0, parent.winfo_rootx() + (parent.winfo_width() - window.winfo_reqwidth()) // 2)
    y = max(0, parent.winfo_rooty() + (parent.winfo_height() - window.winfo_reqheight()) // 2)
    window.geometry(f"+{x}+{y}")
    window.deiconify()
    window.wait_visibility()
    window.grab_set()
    no.focus_set()
    window.wait_window()
    return accepted
