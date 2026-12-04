import os
import platform
import random
import subprocess
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from desktop import capabilities, diagnostics, theme as t

ASSETS = Path(__file__).resolve().parent / "brand"
BG, INK, MUTED, ORANGE = "#1a1b1e", "#eeeef0", "#a9aab2", "#f39510"
FONT, PIXEL = "Bricolage Grotesque 96pt ExtraBold 96pt", "Press Start 2P"


def read(path):
    try:
        return Path(path).read_text(errors="replace").strip("\x00 \t\r\n")
    except OSError:
        return ""


def hardware():
    dmi = Path("/sys/class/dmi/id")
    model = " ".join(filter(None, (read(dmi / "sys_vendor"), read(dmi / "product_name"))))
    model = model or read("/sys/firmware/devicetree/base/model")
    try:
        detected = subprocess.run(["systemd-detect-virt", "--vm"], capture_output=True,
                                  text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        detected = ""
    name = model.casefold()
    if detected not in ("", "none"):
        profile = "Virtual machine"
    elif "surface" in name:
        profile = "Microsoft Surface"
    elif "raspberry pi" in name:
        profile = "Raspberry Pi"
    else:
        profile = "PC / other hardware"
    firmware = "UEFI" if Path("/sys/firmware/efi").is_dir() else "Firmware undetected"
    mem_total = next((line for line in read("/proc/meminfo").splitlines()
                      if line.startswith("MemTotal:")), "")
    memory = int(mem_total.split()[1]) / 1048576 if mem_total else None
    mem_label = f"{memory:.1f} GiB RAM" if memory is not None else "RAM undetected"
    details = f"{platform.machine()}  /  {firmware}  /  {mem_label}"
    return profile, model or "Model unavailable", details, memory

root = tk.Tk()
t.defaults(root)
root.title("Ace AIO OS Setup")
root.configure(bg=BG)
if os.environ.get("ACE_WINDOWED"):
    root.geometry("1000x690")
else:
    root.attributes("-fullscreen", True)
logo = tk.PhotoImage(file=ASSETS / "logo.png")
profile, model, details, memory = hardware()
boot_args = read("/proc/cmdline").split()
installed = Path("/etc/ace-os/installed-vm").is_file()
persistent = "persistence-label=ACE_DESKTOP_RW" in boot_args
use_light = "ace.session=light" in boot_args or (
    "ace.session=full" not in boot_args and memory is not None and memory < 2)
mode = tk.StringVar(value="Lightweight" if use_light else "Desktop")
canvas = tk.Canvas(root, bg=BG, highlightthickness=0)
canvas.pack(fill="both", expand=True)
frame = 0
timer = None


def setup(event=None):
    global timer
    if timer is None:
        return
    root.after_cancel(timer)
    timer = None
    root.unbind("<Escape>")
    canvas.destroy()
    panel = tk.Frame(root, bg=BG, padx=48, pady=30)
    panel.place(x=0, y=0, relwidth=1, relheight=1)
    labels = []
    radios = []

    def label(value, face, size, color=INK, gap=4):
        widget = tk.Label(panel, text=value, bg=BG, fg=color, font=(face, size),
                          anchor="w", justify="left", wraplength=620)
        widget.pack(anchor="w", pady=gap)
        labels.append((widget, face, size, gap))

    def finish(layout=None):
        preference = Path.home() / ".config/ace-os/layout"
        preference.parent.mkdir(parents=True, exist_ok=True)
        preference.write_text((layout or mode.get()) + "\n")
        root.destroy()
        os.execv("/usr/bin/python3", ["python3", str(Path(__file__).with_name("shell.py"))])

    compact_logo = logo.subsample(2)
    mark = tk.Label(panel, image=logo, bg=BG)
    mark.image = compact_logo
    mark.pack(anchor="w")
    label("ACE AIO OS / SETUP", PIXEL, 12, ORANGE, 12)
    live = not installed and Path("/run/live").is_dir()
    label("Choose how to use Ace OS" if live else "Set up this computer", FONT, 28)
    label(f"Detected: {profile}\n{model}\n{details}", FONT, 13, MUTED)
    if live:
        actions = tk.Frame(panel, bg=BG)
        actions.pack(fill="x", pady=(6, 0))
        for col in range(2):
            actions.columnconfigure(col, weight=1, uniform="actions")
        def launch_utility(*command):
            subprocess.Popen(command, cwd=Path(__file__).parent)

        def leave_for(name):
            root.destroy()
            os.execv("/usr/bin/python3", ["python3", str(Path(__file__).with_name(name))])

        menu = tk.Menu(actions, tearoff=False)
        menu.add_command(label="Hardware capabilities", command=lambda: capabilities.open_status(root))
        menu.add_command(label="System monitor", command=lambda: launch_utility("/usr/bin/python3", "-m", "desktop.monitor"))
        menu.add_command(label="Terminal", command=lambda: launch_utility("/usr/bin/ace-terminal"))

        def utilities():
            anchor = controls[-1]
            menu.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())

        choices = [("Try Ace Full", lambda: finish("Desktop")),
                   ("Try Ace Lite", lambda: finish("Lightweight")),
                   ("Install Ace OS", lambda: leave_for("installer.py")),
                   ("File recovery", lambda: leave_for("recovery.py")),
                   ("Diagnostics", lambda: diagnostics.open_diagnostics(root)),
                   ("Utilities", utilities)]
        controls = []
        action_style = ttk.Style(root)
        large_logo = logo.zoom(2)
        for index, (title, command) in enumerate(choices):
            make = t.primary_button if index == 0 else t.secondary_button
            control = make(actions, text=title, command=command, font=(PIXEL, 9), padx=12, pady=8)
            control.ace_font_style = "Setup." + control.ace_font_style
            control.grid(row=index//2, column=index%2, sticky="ew", padx=3, pady=3)
            controls.append(control)
        if not Path("/opt/ace-os/install-to-uefi-target.sh").is_file():
            controls[2].configure(state="disabled")
        label("File recovery includes backup and read-only drive checks.", FONT, 11, MUTED, 6)
        button = controls[1] if use_light else controls[0]
    else:
        label("Choose your desktop layout", FONT, 19, INK, 10)
        for name in ("Desktop", "Lightweight"):
            radio = tk.Radiobutton(panel, text=name, value=name, variable=mode, bg=BG, fg=INK,
                                   selectcolor="#37383f", activebackground=BG, activeforeground=INK,
                                   highlightthickness=0, font=(FONT, 15))
            radio.pack(anchor="w")
            radios.append(radio)
        label("Preferences are saved." if installed or persistent else "Preferences apply to this live session.",
              FONT, 13, MUTED, 12)
        button = t.primary_button(panel, text="Continue to Ace AIO OS", command=finish,
                                  font=(PIXEL, 9), padx=18, pady=8)
        button.pack(anchor="w")
    button.focus_set()
    def continue_with_return(event):
        button.invoke()
        return "break"

    button.bind("<Return>", continue_with_return)

    def adapt(event=None):
        if event is not None and event.widget is not root:
            return
        width, height = root.winfo_width(), root.winfo_height()
        if live and width > 1 and height > 1:
            # Use viewport pixels throughout. X11 can report desktop DPI on a
            # high-density tablet, leaving point-sized controls far too small.
            scale = min(1.8, max(0.65, min(width / 980, height / 740)))
            short = height < 540
            columns = 1 if width < 480 else 2
            margin = max(8, round(24 * scale))
            panel_width = min(width, round(880 * scale) + 2 * margin)
            panel.place(relx=.5, rely=.5, x=0, y=0, anchor="center",
                        width=panel_width, relwidth="", relheight="", height="")
            panel.configure(padx=margin, pady=0)
            content_width = panel_width - 2 * margin
            if height < 415 or (columns == 1 and short):
                mark.pack_forget()
            else:
                mark.configure(image=large_logo if scale >= 1.7 else
                               compact_logo if scale < 0.95 else logo)
                mark.pack(before=labels[0][0], anchor="w")
            for widget, face, size, gap in labels:
                widget.configure(font=(face, -max(10, round(size * 1.4 * scale))),
                                 wraplength=content_width - 4)
                widget.pack_configure(pady=round(gap * scale * (0.35 if short else .75)))
            actions.columnconfigure(1, weight=int(columns == 2),
                                    uniform="actions" if columns == 2 else "")
            for index, control in enumerate(controls):
                action_style.configure(control.ace_font_style,
                                       font=(PIXEL, -max(10, round(14 * scale))))
                t.pixel_keys.set_padding(control, round(12 * scale),
                                         max(11, round(13 * scale)))
                control.grid_configure(row=index // columns, column=index % columns,
                                       padx=max(2, round(4 * scale)),
                                       pady=max(2, round(4 * scale)))
            return
        compact = height < 660 or width < 740
        if compact:
            panel.place_configure(x=0, y=0, relx=0, rely=0, relwidth=1, relheight=1, anchor="nw")
        else:
            panel.place_forget()
            panel.place(relx=0.5, rely=0.48, anchor="center")
        panel.configure(padx=22 if compact else 48, pady=14 if compact else 30)
        mark.configure(image=compact_logo if compact else logo)
        for widget, face, size, gap in labels:
            widget.configure(font=(face, max(8, round(size * 0.82)) if compact else size),
                             wraplength=min(620, max(120, width - 56)))
            widget.pack_configure(pady=gap // 2 if compact else gap)
        for radio in radios:
            radio.configure(font=(FONT, 12 if compact else 15))
        t.pixel_keys.set_padding(button, 12 if compact else 18, 5 if compact else 8)

    root.bind("<Configure>", adapt)
    adapt()


def animate():
    global frame, timer
    frame += 1
    canvas.delete("all")
    width, height = canvas.winfo_width(), canvas.winfo_height()
    palette = ("#645740", "#70532d", "#55663d", "#39616b", "#62506f")
    rng = random.Random(41)
    glyphs = ("+", ":", "/", "=", "[", "]", "1", "0")
    for x in range(8, width, 24):
        speed, offset = rng.randint(2, 8), rng.randrange(1200)
        cursor = (offset + frame * speed) % (height + 200)
        # Visit only rows inside the moving trail. Keep its grid and random
        # draws identical to the full-column scan.
        first = max(8, 8 + ((cursor - 160 - 8) // 16 + 1) * 16)
        for y in range(first, min(height, cursor), 16):
            if abs(x - width / 2) < max(190, logo.width() / 2 + 18) and (
                    height / 2 - 28 - logo.height() / 2 - 14 < y < height / 2 + 124):
                continue
            if rng.randrange(5) != 0:
                canvas.create_text(x, y, text=glyphs[(x // 24 + y // 16) % len(glyphs)],
                                   fill=palette[(x // 24) % len(palette)], font=(PIXEL, 8))
    canvas.create_image(width/2, height/2-28, image=logo)
    canvas.create_text(width/2, height/2+50, text="ACE AIO OS", fill=INK, font=(PIXEL, 24))
    canvas.create_text(width/2, height/2+102, text="The all-in-one OS  /  Esc to skip",
                       fill=MUTED, font=(FONT, 15))
    timer = root.after(75, setup if frame >= 36 else animate)


root.bind("<Escape>", setup)
timer = root.after(50, animate)
root.mainloop()
