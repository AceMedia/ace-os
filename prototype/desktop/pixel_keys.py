"""Arc-style recessed keycaps on native, keyboard-operable ttk buttons."""
import tkinter as tk
from tkinter import ttk


def inset(y, height):
    distance = min(y, height - 1 - y)
    if distance <= 0:
        return 6
    return 4 if distance < 3 else 2 if distance < 5 else 0


def paint(image, face, bevel, edge, socket, depth):
    # The eight centre columns tile without stretching the ordered pixels.
    image.blank()
    for y in range(28):
        rim = inset(y, 28)
        cap_y = y - 1 - depth
        cap = 1 + inset(cap_y, 23) if 0 <= cap_y < 23 else 24
        row = []
        for x in range(rim, 24 - rim):
            if x in (rim, 23 - rim) or y in (0, 27):
                colour = edge
            elif cap <= x < 24 - cap:
                colour = face
                if cap_y >= 19:
                    colour = bevel if (x + cap_y) % 2 or cap_y == 22 else face
            else:
                colour = socket
            row.append(colour)
        image.put("{" + " ".join(row) + "}", to=(rim, y))


def configure(root, style, mode, orange, on_orange, ink, muted, panel, line, focus):
    root = root._root()
    if not hasattr(root, "_ace_key_images"):
        root._ace_key_images = {}
    dark = mode == "dark"
    socket = "#161419" if dark else "#a49da6"
    rim = "#706974" if dark else "#716a75"
    for variant, face, lip, text in (
        ("Primary", orange, "#995208", on_orange),
        ("Secondary", "#454349" if dark else "#e0dbe1", "#79747d" if dark else "#988e99", ink),
    ):
        element = f"Ace{variant}.cap"
        key_style = f"Ace{variant}.TButton"
        hover = "#ffac38" if variant == "Primary" else ("#57535b" if dark else "#d4ccd6")
        states = {
            "normal": (face, lip, rim, socket, 0),
            "disabled": (panel, line, line, panel, 0),
            "pressed": (face, lip, focus, socket, 4),
            "user1": (hover, lip, focus, socket, 2),
            "active": (hover, lip, focus, socket, 1),
            "focus": (face, lip, focus, socket, 0),
        }
        first = element not in root._ace_key_images
        if first:
            root._ace_key_images[element] = {
                state: tk.PhotoImage(master=root, width=24, height=28) for state in states
            }
        images = root._ace_key_images[element]
        for state, colours in states.items():
            paint(images[state], *colours)
        if first:
            style.element_create(element, "image", images["normal"],
                                 *((state, images[state]) for state in states if state != "normal"),
                                 border=(8, 8, 8, 9), padding=(3, 1, 3, 3), sticky="nsew")
            style.layout(key_style, [(element, {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})
            ]})])
        style.configure(key_style, foreground=text, anchor="center")
        style.map(key_style, foreground=[("disabled", muted), ("!disabled", text)])


def configure_fields(root, style, panel, edge, focus, shadow, ink, disabled):
    root = root._root()
    field_element = "AceInput.field"
    indicator = "AceToggle.indicator"
    first = not hasattr(root, "_ace_input_images")
    if first:
        root._ace_input_images = {
            "field": {state: tk.PhotoImage(master=root, width=16, height=16)
                      for state in ("normal", "focus", "disabled")},
            "toggle": {state: tk.PhotoImage(master=root, width=17, height=17)
                       for state in ("normal", "selected", "active", "disabled")},
        }

    def fill_tile(image, background, border, inner):
        size = image.width()
        image.blank()
        for y in range(size):
            step = (3, 1, 0)[min(2, y, size - 1 - y)]
            colours = []
            for x in range(step, size - step):
                if y in (0, size - 1) or x in (step, size - step - 1):
                    value = border
                elif inner and y <= 3:
                    value = inner
                else:
                    value = background
                colours.append(value)
            image.put("{" + " ".join(colours) + "}", to=(step, y))

    fields = root._ace_input_images["field"]
    for state, border in (("normal", edge), ("focus", focus), ("disabled", disabled)):
        fill_tile(fields[state], panel, border, shadow)
    toggles = root._ace_input_images["toggle"]
    fill_tile(toggles["normal"], panel, edge, shadow)
    fill_tile(toggles["active"], panel, focus, shadow)
    fill_tile(toggles["disabled"], panel, disabled, None)
    fill_tile(toggles["selected"], panel, focus, shadow)
    for x, y in ((4, 8), (6, 10), (8, 8), (10, 6), (12, 4)):
        toggles["selected"].put(ink, to=(x, y, x + 2, y + 3))

    if first:
        style.element_create(field_element, "image", fields["normal"],
                             ("disabled", fields["disabled"]), ("focus", fields["focus"]),
                             border=5, sticky="nsew")
        style.element_create(indicator, "image", toggles["normal"],
                             ("disabled", toggles["disabled"]), ("selected", toggles["selected"]),
                             ("active", toggles["active"]), padding=(0, 0, 7, 0))

        def substitute(layout, element, replacement):
            return [(replacement if name == element else name,
                     {**spec, "children": substitute(spec["children"], element, replacement)}
                     if "children" in spec else spec) for name, spec in layout]

        for name, element in (("TEntry", "Entry.field"), ("TCombobox", "Combobox.field"),
                              ("TSpinbox", "Spinbox.field")):
            style.layout(name, substitute(style.layout(name), element, field_element))
        style.layout("TCheckbutton", substitute(style.layout("TCheckbutton"), "Checkbutton.indicator", indicator))

    style.configure("TCheckbutton", background=shadow, foreground=ink, padding=(0, 3))
    style.map("TCheckbutton", foreground=[("disabled", disabled)], background=[("active", shadow)])


def set_padding(widget, padx, pady):
    widget.ace_base_padding = (padx, pady)
    if getattr(widget._root(), "ace_large_touch", False):
        padx, pady = max(padx, 12), max(pady, 10)
    # Move the label with its cap while keeping the socket and hit area still.
    name = f"p{padx}x{pady}.{widget.ace_font_style}"
    style = ttk.Style(widget)
    rest = (padx, pady, padx, pady + 4)
    style.configure(name, padding=rest)
    style.map(name, padding=[("disabled", rest), ("pressed", (padx, pady + 4, padx, pady)),
                             ("user1", (padx, pady + 2, padx, pady + 2)),
                             ("active", (padx, pady + 1, padx, pady + 3))])
    widget.configure(style=name)


class KeyButton(ttk.Button):
    """Keep changing action captions consistent with the native key face."""
    def configure(self, cnf=None, **options):
        if isinstance(cnf, dict):
            options = {**cnf, **options}
            cnf = None
        if not getattr(self, "ace_preserve_case", False) and isinstance(options.get("text"), str):
            options["text"] = options["text"].upper()
        return super().configure(cnf, **options)

    config = configure


def button(parent, variant, pixel_font, *, font=None, padx=10, pady=7, preserve_case=False, **options):
    if not font or font[0] != pixel_font:
        font = (pixel_font, -10)
    if not preserve_case and isinstance(options.get("text"), str):
        options["text"] = options["text"].upper()
    options.setdefault("width", 0)
    widget = KeyButton(parent, **options)
    widget.ace_preserve_case = preserve_case
    widget.ace_font_style = f"{font}.Ace{variant}.TButton"
    ttk.Style(parent).configure(widget.ace_font_style, font=font)
    set_padding(widget, padx, pady)
    timer = None

    def settle(_=None):
        nonlocal timer
        if timer is not None:
            widget.after_cancel(timer)
            timer = None
        widget.state(["!user1"])

    def release(_):
        nonlocal timer
        settle()
        if widget.instate(["pressed", "!disabled"]):
            widget.state(["user1"])
            timer = widget.after(55, settle)

    def enter(event):
        event.widget.event_generate("<<Invoke>>")
        return "break"

    widget.bind("<Return>", enter)
    widget.bind("<ButtonRelease-1>", release, add="+")
    widget.bind("<Destroy>", lambda _: widget.after_cancel(timer) if timer is not None else None, add="+")
    return widget
