import json
import queue
import socket
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

BG, PANEL, INK, ORANGE = "#1a1b1e", "#222327", "#eeeef0", "#f39510"
FONT = "Bricolage Grotesque 96pt ExtraBold 96pt"
root = tk.Tk()
root.title("Ace AIO OS Recovery")
root.attributes("-fullscreen", True)
root.configure(bg=BG)
frame = tk.Frame(root, bg=BG, padx=42, pady=24)
frame.pack(fill="both", expand=True)
source_logo = tk.PhotoImage(file=Path(__file__).parent / "brand/logo.png")
logo, small_logo = source_logo.subsample(2), source_logo.subsample(3)
brand = tk.Label(frame, image=logo, bg=BG)
brand.pack(anchor="w")
section = tk.Label(frame, text="QUICK TOOLS / RECOVERY", font=("Press Start 2P", 12),
                   bg=BG, fg=ORANGE)
section.pack(anchor="w", pady=10)
heading = tk.Label(frame, text="Back up files", font=(FONT, 28), bg=BG, fg=INK)
heading.pack(anchor="w")
choices = {}
fields = {}
labels = []
for key, title in (("source", "Windows or Linux source · read-only"), ("destination", "Separate ext4 backup drive")):
    label = tk.Label(frame, text=title, bg=BG, fg=INK, font=(FONT, 15))
    label.pack(anchor="w", pady=(10, 2))
    labels.append(label)
    fields[key] = ttk.Combobox(frame, width=58, state="readonly")
    fields[key].pack(anchor="w", fill="x")
row = tk.Frame(frame, bg=BG)
row.pack(fill="x", pady=12)
status = tk.StringVar(value="Detecting drives…")
status_label = tk.Label(frame, textvariable=status, bg=BG, fg=ORANGE,
                        font=(FONT, 14), justify="left")
status_label.pack(anchor="w")
list_area = tk.Frame(frame, bg=BG)
list_area.pack(fill="both", expand=True, pady=(8, 0))
listing = tk.Listbox(list_area, bg=PANEL, fg=INK, font=("DejaVu Sans Mono", 12),
                     height=3, width=1, exportselection=False)
vertical = tk.Scrollbar(list_area, command=listing.yview)
vertical.pack(side="right", fill="y")
horizontal = tk.Scrollbar(list_area, command=listing.xview, orient="horizontal")
horizontal.pack(side="bottom", fill="x")
listing.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
listing.pack(fill="both", expand=True)
responses = queue.Queue()
buttons = []


def execute(action):
    if any(str(button["state"]) == "disabled" for button in buttons):
        return
    source, source_type, _ = choices.get(fields["source"].get(), ("", "", False))
    destination, _, destination_readonly = choices.get(fields["destination"].get(), ("", "", False))
    if (action in ("browse", "backup", "check") and not source or
            action in ("backup", "verify") and not destination):
        status.set("Select the required drives first.")
        return
    if action == "backup" and source == destination:
        status.set("Choose a different disk for the backup.")
        return
    if action == "backup" and destination_readonly:
        status.set("Choose a writable backup drive to copy files.")
        return
    if action == "check" and source_type != "ext4":
        status.set("Choose an unmounted ext4 source for this check.")
        return
    for button in buttons:
        button.configure(state="disabled")
    for field in fields.values():
        field.configure(state="disabled")
    status.set({"browse": "Reading source…", "backup": "Copying and checking files…",
                "verify": "Checking backup…", "devices": "Detecting drives…",
                "check": "Checking ext4 read-only…"}[action])

    def worker():
        try:
            with socket.socket(socket.AF_UNIX) as connection:
                connection.connect("/run/ace-recovery.sock")
                connection.sendall((json.dumps([action, source, destination]) + "\n").encode())
                with connection.makefile() as stream:
                    ok, output = json.load(stream)
        except (OSError, ValueError) as error:
            ok, output = False, str(error)
        responses.put((action, ok, output))

    threading.Thread(target=worker, daemon=True).start()


def flatten(devices):
    for device in devices:
        yield device
        yield from flatten(device.get("children", []))


def receive():
    if not responses.empty():
        action, ok, output = responses.get()
        for button in buttons:
            button.configure(state="normal")
        for field in fields.values():
            field.configure(state="readonly")
        if ok and action == "devices":
            selected = {key: choices.get(field.get()) for key, field in fields.items()}
            choices.clear()
            devices = list(flatten(json.loads(output)["blockdevices"]))
            for key, field in fields.items():
                labels = []
                for device in devices:
                    filesystems = ("ntfs", "ext4") if key == "source" else ("ext4",)
                    if (device["type"] not in ("disk", "part") or device["fstype"] not in filesystems
                            or any(device["mountpoints"] or [])):
                        continue
                    label = f'{device["path"]}  ·  {device["label"] or "Unlabelled"}  ·  {device["fstype"]}  ·  {device["size"]}'
                    if device["ro"]:
                        label += "  ·  Read-only"
                    choices[label] = (device["path"], device["fstype"], device["ro"])
                    labels.append(label)
                field["values"] = labels
                current = next((label for label in labels if choices[label] == selected[key]), "")
                field.set(current or (labels[0] if len(labels) == 1 else ""))
            listing.delete(0, "end")
            status.set("Choose a source to browse or check, or choose a backup drive to copy or verify.")
        elif action == "check":
            listing.delete(0, "end")
            for line in output.splitlines():
                listing.insert("end", line)
            status.set("Read-only ext4 check passed." if ok else "The check reported an issue. See the output below.")
        elif ok and action == "browse":
            listing.delete(0, "end")
            for line in output.splitlines():
                listing.insert("end", json.loads(line))
            status.set(f"{listing.size()} files · source mounted read-only for browsing")
        else:
            status.set(output.strip() or "Operation failed.")
    root.after(80, receive)


for title, action, key in (("Refresh", "devices", "r"), ("Browse files", "browse", "b"),
                           ("Copy and verify", "backup", "c"), ("Verify backup", "verify", "v"),
                           ("Check ext4 read-only", "check", "e")):
    button = tk.Button(row, text=title, command=lambda name=action: execute(name),
                       bg=ORANGE if action == "backup" else PANEL,
                       fg=BG if action == "backup" else INK, font=(FONT, 14), padx=12, pady=5)
    buttons.append(button)
    root.bind(f"<Control-{key}>", lambda event, name=action: execute(name))
desktop = tk.Button(row, text="Open desktop setup", command=lambda: (subprocess.Popen(
    ["/usr/bin/python3", "/opt/ace-os/setup.py"]), root.destroy()), bg=PANEL, fg=INK,
    font=(FONT, 14), padx=12, pady=5)


def layout_actions(available_width):
    actions = (*buttons, desktop)
    line_height = max(button.winfo_reqheight() for button in actions) + 4
    x = y = 0
    for button in actions:
        width = button.winfo_reqwidth() + 10
        if x and x + width > available_width:
            x = 0
            y += line_height
        button.place(x=x, y=y)
        x += width
    row.configure(height=y + line_height)
    status_label.configure(wraplength=max(1, available_width))


compact = None


def adapt(event):
    global compact
    narrow = event.height < 565
    if compact == narrow:
        return
    compact = narrow
    frame.configure(padx=20 if compact else 42, pady=10 if compact else 24)
    brand.configure(image=small_logo if compact else logo)
    section.configure(font=("Press Start 2P", 9 if compact else 12))
    section.pack_configure(pady=5 if compact else 10)
    heading.configure(font=(FONT, 21 if compact else 28))
    for label in labels:
        label.configure(font=(FONT, 12 if compact else 15))
        label.pack_configure(pady=(5 if compact else 10, 2))
    for button in (*buttons, desktop):
        button.configure(font=(FONT, 11 if compact else 14), pady=2 if compact else 5)
    row.pack_configure(pady=5 if compact else 12)
    status_label.configure(font=(FONT, 11 if compact else 14))
    layout_actions(row.winfo_width())


frame.bind("<Configure>", adapt)
row.bind("<Configure>", lambda event: layout_actions(event.width))
fields["source"].bind("<<ComboboxSelected>>", lambda event: listing.delete(0, "end"))
root.after(100, lambda: execute("devices"))
root.after(80, receive)
root.mainloop()
