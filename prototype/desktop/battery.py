"""Battery status for portable computers using the kernel power-supply interface."""
from pathlib import Path
import tkinter as tk


def read_batteries(root=Path("/sys/class/power_supply")):
    def number(path):
        try:
            return int(path.read_text())
        except (OSError, ValueError):
            return None

    batteries = []
    for device in sorted(root.glob("*")):
        try:
            if (device / "type").read_text().strip() != "Battery":
                continue
            scope = device / "scope"
            if (scope.exists() and scope.read_text().strip() == "Device") or number(device / "present") == 0:
                continue
            percent = number(device / "capacity")
            status = (device / "status").read_text().strip()
        except OSError:
            continue
        health = None
        for unit in ("energy", "charge"):
            full = number(device / f"{unit}_full")
            design = number(device / f"{unit}_full_design")
            if full is not None and design and full >= 0 and design > 0:
                health = round(full / design * 100)
                break
        if percent is not None and not 0 <= percent <= 100:
            percent = None
        timer = {"Charging": "time_to_full_now", "Discharging": "time_to_empty_now"}.get(status)
        seconds = number(device / timer) if timer else None
        watts = number(device / "power_now")
        batteries.append((device.name, percent, status, health,
                          seconds if seconds and seconds > 0 else None,
                          abs(watts) / 1_000_000 if watts else None))
    return batteries


def battery_lines(rows):
    lines = []
    for name, level, status, health, seconds, watts in rows:
        charge = f"{level}%" if level is not None else "Charge unavailable"
        lines.append(f"{name}   {charge}   {status}")
        if health is not None:
            lines.append(f"Full capacity is {health}% of design")
        if seconds is not None:
            hours, minutes = divmod(max(1, round(seconds / 60)), 60)
            remaining = f"{hours} h {minutes} min" if hours else f"{minutes} min"
            endpoint = "full" if status == "Charging" else "empty"
            lines.append(f"About {remaining} until {endpoint}")
        if watts is not None:
            lines.append(f"Battery power {watts:.1f} W")
    return lines


class Battery:
    def __init__(self, parent, anchor, preferences):
        self.anchor = anchor
        self.preferences = preferences
        self.colours = None
        self.rows = []
        self.button = tk.Button(parent, text="Battery", relief="flat", bd=0, highlightthickness=0,
                                padx=4, font=("TkDefaultFont", 10), command=self.open)
        self.tick()

    def style(self, surface, ink, hover, muted, accent, _):
        self.colours = surface, ink, hover, muted, accent
        self.button.configure(bg=surface, fg=ink, activebackground=hover, activeforeground=ink)
        self.place()

    def place(self):
        if self.rows and self.anchor.winfo_manager() == "pack":
            vertical = self.preferences and self.preferences.values["taskbar_edge"] in {"left", "right"}
            self.button.pack(before=self.anchor, side="bottom" if vertical else "right",
                             fill="x" if vertical else "y")
        elif self.button.winfo_manager():
            self.button.pack_forget()

    def tick(self):
        fresh = read_batteries()
        if fresh != self.rows:
            self.rows = fresh
            levels = [level for _, level, *_ in fresh if level is not None]
            state = " +" if any(status == "Charging" for _, _, status, *_ in fresh) else ""
            self.button.configure(text=(f"{round(sum(levels) / len(levels))}%{state}" if levels else "Battery"))
            self.place()
        self.button.after(15000, self.tick)

    def open(self):
        from .panel import popup_position
        surface, ink, hover, _, _ = self.colours
        button = self.button
        menu = tk.Menu(button, tearoff=False, bg=surface, fg=ink, activebackground=hover,
                       activeforeground=ink, disabledforeground=ink)
        lines = battery_lines(self.rows)
        for line in lines:
            menu.add_command(label=line, state="disabled")

        def copy_status():
            button.clipboard_clear()
            button.clipboard_append("\n".join(lines))

        menu.add_separator()
        menu.add_command(label="Copy battery status", command=copy_status)
        menu.update_idletasks()
        edge = self.preferences.values["taskbar_edge"] if self.preferences else "bottom"
        x, y = popup_position(button, edge, menu.winfo_reqwidth(), menu.winfo_reqheight())
        button.winfo_toplevel().ace_battery_menu = menu
        menu.bind("<Unmap>", lambda _: menu.after_idle(menu.destroy))
        menu.tk_popup(x, y)

