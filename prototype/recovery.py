import json
import queue
import socket
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from desktop import diagnostics, theme as t

BG, PANEL, INK, ORANGE = t.BG, t.PANEL, t.INK, t.ORANGE
FONT = "Bricolage Grotesque 96pt ExtraBold 96pt"
root = tk.Tk()
t.apply(root, "dark")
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
owners = {}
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
filter_row = tk.Frame(frame, bg=BG)
tk.Label(filter_row, text="Filter paths", bg=BG, fg=INK).pack(side="left", padx=(0, 8))
count = tk.StringVar()
tk.Label(filter_row, textvariable=count, bg=BG, fg=t.MUTED).pack(side="right", padx=(12, 0))
query = tk.StringVar()
search = ttk.Entry(filter_row, textvariable=query)
search.pack(side="left", fill="x", expand=True)
paths = ()
list_area = tk.Frame(frame, bg=BG)
list_area.pack(fill="both", expand=True, pady=(8, 0))
listed_paths = tk.Variable(value=())
listing = tk.Listbox(list_area, listvariable=listed_paths, bg=PANEL, fg=INK, font=("DejaVu Sans Mono", 12),
                     height=3, width=1, relief="flat", borderwidth=0, exportselection=False)
vertical = ttk.Scrollbar(list_area, command=listing.yview)
vertical.pack(side="right", fill="y")
horizontal = ttk.Scrollbar(list_area, command=listing.xview, orient="horizontal")
horizontal.pack(side="bottom", fill="x")
listing.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
listing.pack(fill="both", expand=True)
responses = queue.Queue()
buttons = {}
busy = False


def filter_paths(*_):
    terms = query.get().casefold().split()
    matches = tuple(path for path, folded in paths if all(term in folded for term in terms))
    listed_paths.set(matches)
    count.set(f"{len(matches):,} of {len(paths):,} files")


def clear_paths():
    global paths
    paths = ()
    filter_row.pack_forget()
    listed_paths.set(())


query.trace_add("write", filter_paths)


def update_actions():
    source, filesystem, _ = choices.get(fields["source"].get(), ("", "", False))
    destination, _, readonly = choices.get(fields["destination"].get(), ("", "", False))
    unlocked = bool(source) and filesystem.lower() != "bitlocker"
    allowed = {
        "devices": True, "browse": unlocked, "check": bool(source),
        "backup": unlocked and bool(destination) and not readonly and owners[source] != owners[destination],
        "verify": bool(destination),
    }
    for action, button in buttons.items():
        button.configure(state="normal" if allowed[action] and not busy else "disabled")
    for field in fields.values():
        field.configure(state="disabled" if busy or not field["values"] else "readonly")
    desktop.configure(state="disabled" if busy else "normal")


def execute(action):
    global busy
    if busy or str(buttons[action]["state"]) == "disabled":
        return
    source, source_type, _ = choices.get(fields["source"].get(), ("", "", False))
    destination, _, destination_readonly = choices.get(fields["destination"].get(), ("", "", False))
    if (action in ("browse", "backup", "check") and not source or
            action in ("backup", "verify") and not destination):
        status.set("Select the required drives first.")
        return
    if action == "backup" and owners[source] == owners[destination]:
        status.set("Choose a different disk for the backup.")
        return
    if action == "backup" and destination_readonly:
        status.set("Choose a writable backup drive to copy files.")
        return
    if action in ("browse", "backup") and source_type.lower() == "bitlocker":
        status.set("Blocked: locked BitLocker volume. Files are unavailable.")
        return
    if action in {"devices", "check", "browse"}:
        clear_paths()
    busy = True
    update_actions()
    status.set({"browse": "Reading source…", "backup": "Copying and checking files…",
                "verify": "Checking backup…", "devices": "Detecting drives…",
                "check": "Checking the selected filesystem read-only…"}[action])

    def worker():
        try:
            with socket.socket(socket.AF_UNIX) as connection:
                connection.connect("/run/ace-recovery.sock")
                connection.sendall((json.dumps([action, source, destination]) + "\n").encode())
                with connection.makefile() as stream:
                    ok, output = json.load(stream)
        except (OSError, ValueError) as error:
            ok, output = False, str(error)
        responses.put((action, source, ok, output))

    threading.Thread(target=worker, daemon=True).start()
    root.after(80, receive)


def flatten(devices, owner=None):
    for device in devices:
        parent = owner or device["path"]
        yield device, parent
        yield from flatten(device.get("children", []), parent)


def receive():
    global busy, paths
    if not responses.empty():
        action, requested_source, ok, output = responses.get()
        busy = False
        if ok and action == "devices":
            selected = {key: choices.get(field.get()) for key, field in fields.items()}
            choices.clear()
            owners.clear()
            devices = list(flatten(json.loads(output)["blockdevices"]))
            for key, field in fields.items():
                labels = []
                for device, owner in devices:
                    filesystems = ("ntfs", "ext4", "BitLocker", "bitlocker") if key == "source" else ("ext4",)
                    if (device["type"] not in ("disk", "part") or device["fstype"] not in filesystems
                            or any(device["mountpoints"] or [])):
                        continue
                    label = f'{device["path"]}  ·  {device["label"] or "Unlabelled"}  ·  {device["fstype"]}  ·  {device["size"]}'
                    if device["ro"]:
                        label += "  ·  Read-only"
                    choices[label] = (device["path"], device["fstype"], device["ro"])
                    owners[device["path"]] = owner
                    labels.append(label)
                field["values"] = labels
                current = next((label for label in labels if choices[label] == selected[key]), "")
                default = labels[0] if key == "destination" and len(labels) == 1 else ""
                field.set(current or default)
            listing.delete(0, "end")
            show_drive_help()
        elif action == "devices":
            choices.clear()
            owners.clear()
            for field in fields.values():
                field.set("")
                field["values"] = ()
            listing.delete(0, "end")
            status.set(output.strip() or "Could not read the drive list. Choose Refresh to retry.")
        elif action == "check" and choices.get(fields["source"].get(), ("",))[0] != requested_source:
            listing.delete(0, "end")
            status.set("Source changed. Run the check on the selected source.")
        elif action == "check":
            listing.delete(0, "end")
            for line in output.splitlines():
                listing.insert("end", line)
            lines = output.strip().splitlines()
            if lines and (lines[0].startswith(("NTFS ", "Dirty:", "Blocked:", "Unavailable:",
                                               "Unsupported:", "Inconclusive:"))):
                status.set(lines[0])
            else:
                status.set("Read-only filesystem check passed." if ok else "The check reported an issue. See the output below.")
        elif ok and action == "browse":
            files = tuple(json.loads(line) for line in output.splitlines())
            paths = tuple((path, path.casefold()) for path in files)
            filter_row.pack(fill="x", before=list_area, pady=(8, 0))
            query.set("")
            status.set("Browse finished. The source was mounted read-only.")
        else:
            status.set(output.strip() or "Operation failed.")
        update_actions()
    if busy:
        root.after(80, receive)


for title, action, key in (("Refresh", "devices", "r"), ("Browse files", "browse", "b"),
                           ("Copy and verify", "backup", "c"), ("Verify backup", "verify", "v"),
                           ("Check filesystem read-only", "check", "e")):
    make_button = t.primary_button if action == "backup" else t.secondary_button
    button = make_button(row, text=title, command=lambda name=action: execute(name))
    buttons[action] = button
    root.bind(f"<Control-{key}>", lambda event, name=action: execute(name))
desktop = t.secondary_button(row, text="Open desktop setup", command=lambda: (subprocess.Popen(
    ["/usr/bin/python3", "/opt/ace-os/setup.py"]), root.destroy()))
system_checks = t.secondary_button(row, text="System diagnostics",
                                   command=lambda: diagnostics.open_diagnostics(root))


def layout_actions(available_width):
    actions = (*buttons.values(), desktop, system_checks)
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
    for button in (*buttons.values(), desktop, system_checks):
        t.pixel_keys.set_padding(button, 8 if compact else 12, 2 if compact else 5)
    row.pack_configure(pady=5 if compact else 12)
    status_label.configure(font=(FONT, 11 if compact else 14))
    layout_actions(row.winfo_width())


def close_window():
    if not busy:
        root.destroy()


root.protocol("WM_DELETE_WINDOW", close_window)
frame.bind("<Configure>", adapt)
row.bind("<Configure>", lambda event: layout_actions(event.width))
def show_drive_help():
    if not fields["source"]["values"] and not fields["destination"]["values"]:
        status.set("No compatible drives found. Connect the source or an ext4 backup drive, then choose Refresh.")
    elif not fields["source"]["values"]:
        status.set("No compatible source found. You can still verify an existing backup.")
    elif not fields["destination"]["values"]:
        status.set("You can browse or check the source read-only. Connect a separate ext4 drive to back up.")
    elif choices.get(fields["source"].get(), ("", "", False))[1].lower() == "bitlocker":
        status.set("The selected source is locked by BitLocker. You can check its status read-only.")
    elif (source := choices.get(fields["source"].get())) and (target := choices.get(fields["destination"].get())) and owners[source[0]] == owners[target[0]]:
        status.set("Choose a backup destination on a separate physical drive.")
    elif choices.get(fields["destination"].get(), ("", "", False))[2]:
        status.set("The selected backup drive is read-only. Choose a writable ext4 drive to copy files.")
    else:
        status.set("Choose a source to browse or check, or choose a backup drive to copy or verify.")


def select_drive(event):
    if event.widget is fields["source"]:
        clear_paths()
    show_drive_help()
    update_actions()


for field in fields.values():
    field.bind("<<ComboboxSelected>>", select_drive)
update_actions()
root.after(100, lambda: execute("devices"))
root.mainloop()
