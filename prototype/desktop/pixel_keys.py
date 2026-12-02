"""Tile a small Arc-style keycap around a native, keyboard-operable ttk button."""
import tkinter as tk
from tkinter import ttk


def paint(image, face, lip, edge, pressed):
    # The middle eight pixels repeat across the button at their original scale.
    image.blank()
    for y in range(24):
        inset = 5 if y in (0, 23) else 3 if y in (1, 2, 21, 22) else 1
        bottom = 21 if pressed else 18
        row = []
        for x in range(inset, 24 - inset):
            if y in (0, 23) or x in (inset, 23 - inset):
                colour = edge
            elif y >= bottom:
                colour = lip if (x + y) % 2 == 0 or y >= 22 else edge
            else:
                colour = face
            row.append(colour)
        image.put("{" + " ".join(row) + "}", to=(inset, y))


def configure(root, style, mode, orange, on_orange, ink, muted, panel, line, focus):
    root = root._root()
    if not hasattr(root, "_ace_key_images"):
        root._ace_key_images = {}
    dark = mode == "dark"
    for variant, face, lip, text in (
        ("Primary", orange, "#995208", on_orange),
        ("Secondary", "#454349" if dark else "#e0dbe1", "#79747d" if dark else "#988e99", ink),
    ):
        element = f"Ace{variant}.cap"
        key_style = f"Ace{variant}.TButton"
        states = {
            "normal": (face, lip, "#30272c", False),
            "active": ("#ffb34d" if variant == "Primary" else line, lip, focus, False),
            "pressed": (face, lip, focus, True),
            "focus": (face, lip, focus, False),
            "disabled": (panel, line, line, False),
        }
        first = element not in root._ace_key_images
        if first:
            root._ace_key_images[element] = {
                state: tk.PhotoImage(master=root, width=24, height=24) for state in states
            }
        images = root._ace_key_images[element]
        for state, colours in states.items():
            paint(images[state], *colours)
        if first:
            style.element_create(element, "image", images["normal"],
                                 *((state, images[state]) for state in ("disabled", "pressed", "active", "focus")),
                                 border=(8, 6, 8, 7), padding=(3, 1, 3, 3), sticky="nsew")
            style.layout(key_style, [(element, {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})
            ]})])
        style.configure(key_style, foreground=text, anchor="center")
        style.map(key_style, foreground=[("disabled", muted), ("!disabled", text)])


def button(parent, variant, pixel_font, *, font=None, padx=10, pady=4, **options):
    font = font or (pixel_font, 8)
    base = f"Ace{variant}.TButton"
    style_name = f"{font}.{base}"
    ttk.Style(parent).configure(style_name, font=font)
    widget = ttk.Button(parent, style=style_name, padding=(padx, pady, padx, pady + 3), **options)

    def enter(event):
        event.widget.event_generate("<<Invoke>>")
        return "break"

    widget.bind("<Return>", enter)
    return widget
