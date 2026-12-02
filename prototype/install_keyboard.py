"""Local on-screen entry for the installer review dialog."""
from string import digits
import tkinter as tk

from desktop import theme as t


class ReviewKeyboard:
    def __init__(self, parent, fields):
        self.parent = parent
        self.fields = tuple(fields)
        self.index = 0
        self.window = None
        self.shift = False
        self.symbols = False
        for index, field in enumerate(self.fields):
            field.bind("<FocusIn>", lambda _, index=index: setattr(self, "index", index), add="+")

    def type_key(self, value):
        field = self.fields[self.index]
        selected = field.selection_present()
        if selected:
            field.delete("sel.first", "sel.last")
        if value == "Backspace":
            position = field.index("insert")
            if not selected and position:
                field.delete(position - 1, position)
        else:
            field.insert("insert", value)

    def next_field(self):
        self.index = (self.index + 1) % len(self.fields)
        self.fields[self.index].focus_set()

    def toggle(self):
        if self.window is not None and self.window.winfo_exists():
            self.window.destroy()
            self.window = None
            return
        self.shift = self.symbols = False
        window = self.window = tk.Toplevel(self.parent, bg=t.PANEL, padx=6, pady=6)
        window.title("Installer keyboard")
        window.transient(self.parent)
        width = min(590, self.parent.winfo_screenwidth() - 8)
        height = min(230, self.parent.winfo_screenheight() - 24)
        window.geometry(f"{width}x{height}+{(self.parent.winfo_screenwidth() - width)//2}"
                        f"+{max(0, self.parent.winfo_screenheight() - height - 30)}")

        def button(title, action):
            return tk.Button(window, text=title, command=action, takefocus=False,
                             bg=t.PANEL, fg=t.INK, activebackground=t.ORANGE,
                             activeforeground=t.BG, highlightthickness=0)

        keys = []
        for row, letters in enumerate((digits, "qwertyuiop", "asdfghjkl", "zxcvbnm")):
            for column, letter in enumerate(letters):
                key = button(letter, lambda row=row, column=column: self.type_key(rows()[row][column]))
                key.grid(row=row, column=column, padx=1, pady=1, sticky="nsew")
                keys.append((key, row, column))
        for column in range(10):
            window.columnconfigure(column, weight=1, uniform="key")
        for row in range(5):
            window.rowconfigure(row, weight=1, uniform="row")

        def rows():
            if self.symbols:
                return ("!@#$%^&*()", "-_+=[]{}./", "\\,?'\x22;~<>", "|123456")
            if self.shift:
                return (digits, "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")
            return (digits, "qwertyuiop", "asdfghjkl", "zxcvbnm")

        def mode(attribute):
            setattr(self, attribute, not getattr(self, attribute))
            for key, row, column in keys:
                key.configure(text=rows()[row][column])

        shortcuts = (("Shift", lambda: mode("shift"), 1), ("Symbols", lambda: mode("symbols"), 2),
                     ("Space", lambda: self.type_key(" "), 2),
                     ("Backspace", lambda: self.type_key("Backspace"), 2),
                     ("Next", self.next_field, 1), ("Close", self.toggle, 2))
        column = 0
        for name, action, span in shortcuts:
            button(name, action).grid(row=4, column=column, columnspan=span, sticky="nsew", padx=1, pady=2)
            column += span
        window.bind("<Escape>", lambda _: self.toggle())

