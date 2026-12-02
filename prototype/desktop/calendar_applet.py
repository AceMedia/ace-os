"""Calendar and formatted date actions opened by the taskbar clock."""
import calendar
from datetime import date
import tkinter as tk

from . import theme as t


def open_calendar(panel, desktop, anchor, edge, position):
    current = getattr(panel, "ace_calendar", None)
    if current is not None and current.winfo_exists():
        current.destroy()
        return
    popup = t.app_window(desktop)
    panel.ace_calendar = popup
    popup.title("Calendar")
    popup.attributes("-topmost", True)
    popup.resizable(False, False)
    popup.bind("<Escape>", lambda _: popup.destroy())
    today = date.today()
    month = today.replace(day=1)

    heading = tk.Frame(popup, bg=t.PANEL, padx=8, pady=6)
    heading.pack(fill="x")
    title = tk.Label(heading, bg=t.PANEL, fg=t.INK, font=(t.BODY, 14))
    title.pack(side="left", fill="x", expand=True)
    t.secondary_button(heading, text="Next", command=lambda: move(1)).pack(side="right")
    t.secondary_button(heading, text="Previous", command=lambda: move(-1)).pack(side="right", padx=4)
    grid = tk.Frame(popup, bg=t.BG, padx=8, pady=8)
    grid.pack(fill="x")
    for column in range(7):
        grid.columnconfigure(column, weight=1, uniform="calendar-day")
    for column, name in enumerate(calendar.day_abbr):
        tk.Label(grid, text=name, bg=t.BG, fg=t.MUTED, font=(t.BODY, 10)).grid(
            row=0, column=column, sticky="ew")
    days = []
    for index in range(42):
        cell = tk.Label(grid, bg=t.BG, fg=t.INK, width=3, pady=4)
        cell.grid(row=1 + index//7, column=index%7, sticky="nsew")
        days.append(cell)

    def paint():
        title.configure(text=month.strftime("%B %Y"))
        numbers = [day for week in calendar.Calendar().monthdayscalendar(month.year, month.month) for day in week]
        numbers.extend([0] * (42 - len(numbers)))
        for day, cell in zip(numbers, days):
            active = day == today.day and month == today.replace(day=1)
            cell.configure(text=day or "", fg=t.BG if active else t.INK,
                           bg=t.CYAN if active else t.BG)

    def move(offset):
        nonlocal month
        year, number = divmod(month.year*12 + month.month - 1 + offset, 12)
        if 1 <= year <= 9999:
            month = date(year, number+1, 1)
            paint()

    def reset():
        nonlocal month
        month = today.replace(day=1)
        paint()

    def copy_date():
        popup.clipboard_clear()
        popup.clipboard_append(today.isoformat())

    actions = tk.Frame(popup, bg=t.PANEL, padx=8, pady=5)
    actions.pack(fill="x")
    t.secondary_button(actions, text="Today", command=reset).pack(side="left")
    t.secondary_button(actions, text="Copy today's date", command=copy_date).pack(side="right")
    popup.bind("<Left>", lambda _: move(-1))
    popup.bind("<Right>", lambda _: move(1))
    paint()
    popup.update_idletasks()
    width, height = popup.winfo_reqwidth(), popup.winfo_reqheight()
    x, y = position(anchor, edge, width, height)
    popup.geometry(f"+{x}+{y}")

