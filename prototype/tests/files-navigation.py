"""Exercise Ace Files with real Tk events and ordinary files in a temporary directory."""
import os
import threading
import sys
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import files, theme


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


def tree(window):
    return next(widget for widget in descendants(window) if isinstance(widget, ttk.Treeview))


def names(view, items):
    return [view.item(item, "text") for item in items]


def select(view, *wanted):
    rows = [row for row in view.get_children() if view.item(row, "text") in wanted]
    assert len(rows) == len(wanted)
    view.selection_set(rows)
    view.focus(rows[-1])


def key(view, sequence):
    view.focus_force()
    view.update()
    view.event_generate(sequence)
    view.update()


with tempfile.TemporaryDirectory() as temp:
    directory = Path(temp)
    folder = directory / "folder"
    folder.mkdir()
    for filename in ("photo1.jpg", "photo2.jpg", "photo10.jpg", ".hidden"):
        (directory / filename).write_text(filename)
    (directory / "shortcut").symlink_to("missing-target")
    root = tk.Tk()
    root.withdraw()
    theme.apply(root, "dark")
    files.open_files(root, directory)
    root.update()
    window = root.winfo_children()[0]
    listing = tree(window)
    assert names(listing, listing.get_children())[:4] == ["folder", "photo1.jpg", "photo2.jpg", "photo10.jpg"]
    select(listing, "photo2.jpg", "photo10.jpg")
    key(listing, "<Control-h>")
    assert ".hidden" in names(listing, listing.get_children())
    assert set(names(listing, listing.selection())) == {"photo2.jpg", "photo10.jpg"}
    key(listing, "<Control-h>")
    assert ".hidden" not in names(listing, listing.get_children())
    key(listing, "<F5>")
    assert listing.item(listing.focus(), "text") == "photo10.jpg"
    assert set(names(listing, listing.selection())) == {"photo2.jpg", "photo10.jpg"}
    x, y, *_ = listing.bbox(listing.get_children()[0])
    column_x = x + 32
    while y and listing.identify_region(column_x, y) != "heading":
        y -= 1
    assert y
    listing.event_generate("<ButtonPress-1>", x=column_x, y=y)
    listing.event_generate("<ButtonRelease-1>", x=column_x, y=y)
    root.update()
    assert names(listing, listing.get_children()) == ["folder", "shortcut", "photo10.jpg", "photo2.jpg", "photo1.jpg"]
    assert set(names(listing, listing.selection())) == {"photo2.jpg", "photo10.jpg"}
    assert listing.item(listing.focus(), "text") == "photo10.jpg"

    select(listing, "photo2.jpg")
    with patch.object(files.simpledialog, "askstring", return_value="renamed.jpg"):
        key(listing, "<F2>")
    assert (directory / "renamed.jpg").read_text() == "photo2.jpg"
    (directory / "photo2.jpg").write_text("unrelated")
    key(listing, "<Control-z>")
    assert (directory / "photo2.jpg").read_text() == "unrelated"
    assert (directory / "renamed.jpg").read_text() == "photo2.jpg"
    (directory / "photo2.jpg").unlink()
    key(listing, "<Control-z>")
    assert (directory / "photo2.jpg").read_text() == "photo2.jpg"
    assert not (directory / "renamed.jpg").exists()

    select(listing, "shortcut")
    key(listing, "<Alt-Return>")
    properties = next(widget for widget in window.winfo_children() if isinstance(widget, tk.Toplevel))
    assert properties.title() == "File properties"
    fields = [widget for widget in descendants(properties) if isinstance(widget, ttk.Entry)]
    assert all(widget.instate(["readonly"]) for widget in fields)
    assert "Symbolic link" in [field.get() for field in fields]
    assert "missing-target" in [field.get() for field in fields]
    properties.destroy()
    with patch.object(tk.Menu, "tk_popup") as popup:
        key(listing, "<Shift-F10>")
        popup.assert_called_once()
        menu = next(widget for widget in listing.winfo_children() if isinstance(widget, tk.Menu))
        assert any(menu.type(i) == "command" and menu.entrycget(i, "label") == "Properties"
                   for i in range(menu.index("end") + 1))
        assert names(listing, listing.selection()) == ["shortcut"]

    select(listing, "folder")
    marker = folder / "marker"
    marker.write_bytes(b"folder contents")
    with patch.object(files.simpledialog, "askstring", return_value="renamed-folder"):
        key(listing, "<F2>")
    key(listing, "<Control-z>")
    assert marker.read_bytes() == b"folder contents"
    marker.unlink()

    select(listing, "shortcut")
    with patch.object(files.simpledialog, "askstring", return_value="renamed-link"):
        key(listing, "<F2>")
    key(listing, "<Control-z>")
    assert (directory / "shortcut").is_symlink() and (directory / "shortcut").readlink() == Path("missing-target")
    select(listing, "photo1.jpg")
    with patch.object(files.simpledialog, "askstring", return_value="replaced"):
        key(listing, "<F2>")
    (directory / "replaced").unlink()
    (directory / "replaced").write_text("replacement")
    key(listing, "<Control-z>")
    assert (directory / "replaced").read_text() == "replacement" and not (directory / "photo1.jpg").exists()

    select(listing, "photo2.jpg")
    key(listing, "<Control-Return>")
    assert len(root.winfo_children()) == 1
    key(listing, "<Control-c>")
    select(listing, "folder")
    key(listing, "<Control-Return>")
    assert len(root.winfo_children()) == 2
    second = tree(root.winfo_children()[1])
    assert not second.get_children()
    key(second, "<Control-v>")
    for _ in range(100):
        root.after(10)
        root.update()
        if second.get_children():
            break
    assert (folder / "photo2.jpg").read_text() == (directory / "photo2.jpg").read_text()
    assert names(second, second.get_children()) == ["photo2.jpg"]
    select(listing, "photo10.jpg")
    key(listing, "<Control-c>")
    select(listing, "folder")
    key(listing, "<Control-Shift-V>")
    pasted = folder / "photo10.jpg"
    def status_contains(phrase):
        return any(isinstance(widget, tk.Label) and widget["textvariable"]
                   and phrase in root.getvar(widget["textvariable"]) for widget in descendants(window))

    for _ in range(100):
        root.after(10)
        root.update()
        if status_contains("Copied 1 file."):
            break
    assert status_contains("Copied 1 file.")
    assert pasted.read_text() == (directory / "photo10.jpg").read_text()
    assert names(listing, listing.selection()) == ["folder"]
    pasted.write_text("Keep the existing file")
    key(listing, "<Control-Shift-V>")
    assert status_contains("A file with that name already exists here.")
    assert pasted.read_text() == "Keep the existing file"
    pasted.unlink()
    key(listing, "<Control-n>")
    assert len(root.winfo_children()) == 3
    assert set(names(tree(root.winfo_children()[2]), tree(root.winfo_children()[2]).get_children())) == {
        "folder", "photo2.jpg", "photo10.jpg", "shortcut", "replaced"}
    select(listing, "folder")
    with patch.object(files.subprocess, "Popen") as terminal:
        key(listing, "<Control-Shift-T>")
        terminal.assert_called_once_with(["ace-terminal"], cwd=folder)
    theme.apply(root, "light")
    select(listing, "photo10.jpg")
    with patch.object(tk.Menu, "tk_popup"):
        listing.update()
        x, y, _, height = listing.bbox(listing.selection()[0])
        listing.event_generate("<Button-3>", x=x+24, y=y+height//2)
        menu = next(widget for widget in listing.winfo_children() if isinstance(widget, tk.Menu))
        action = next(index for index in range(menu.index("end")+1)
                      if menu.type(index) == "command" and menu.entrycget(index, "label") == "Properties")
        assert menu.entrycget(action, "accelerator") == "Alt+Enter"
        menu.invoke(action)
    properties = next(widget for widget in window.winfo_children() if isinstance(widget, tk.Toplevel))
    assert properties.cget("bg") == theme.BG
    fields = [widget.get() for widget in descendants(properties) if isinstance(widget, ttk.Entry)]
    assert "photo10.jpg" in fields and any("11 bytes" in field for field in fields)
    properties.destroy()
    select(listing, "photo2.jpg", "photo10.jpg")
    with patch.object(tk.Menu, "tk_popup"):
        listing.update()
        x, y, w, h = listing.bbox(listing.selection()[0])
        listing.event_generate("<Button-3>", x=x+24, y=y+h//2)
        menu = next(widget for widget in listing.winfo_children() if isinstance(widget, tk.Menu))
        names_action = next(index for index in range(menu.index("end")+1)
                            if menu.type(index) == "command" and menu.entrycget(index, "label") == "Copy names")
        menu.invoke(names_action)
    assert set(listing.clipboard_get().splitlines()) == {"photo2.jpg", "photo10.jpg"}
    assert any(isinstance(widget, tk.Label) and widget.cget("text") == "2 selected · 21 B"
               for widget in descendants(window))
    listing.focus(next(row for row in listing.selection() if listing.item(row, "text") == "photo10.jpg"))
    with patch.object(files.subprocess, "Popen") as opener:
        key(listing, "<Return>")
        assert opener.call_args.args[0] == ["xdg-open", str(directory / "photo10.jpg")]
    key(listing, "<Control-a>")
    assert len(listing.selection()) == len(listing.get_children())
    second.selection_remove(second.selection())
    key(second, "<Control-Shift-C>")
    assert second.clipboard_get() == str(folder)
    key(second, "<Alt-Up>")
    assert "folder" in names(second, second.get_children())
    bar = next(w for w in descendants(window) if isinstance(w, (tk.Entry, ttk.Entry)) and w.winfo_ismapped())
    with patch.object(Path, "iterdir", side_effect=AssertionError("Filter scanned disk")):
        bar.insert(0, "photo10")
        root.update()
        assert names(listing, listing.get_children()) == ["photo10.jpg"]
        bar.delete(0, "end")
    (directory / "new-on-disk").touch()
    key(listing, "<F5>")
    assert "new-on-disk" in names(listing, listing.get_children())
    key(listing, "<Control-l>")
    address = next(w for w in descendants(window) if isinstance(w, (tk.Entry, ttk.Entry))
                   and w.winfo_ismapped() and w.get() == str(directory))
    address.delete(0, "end")
    address.insert(0, "/edited-and-cancelled")
    key(address, "<Escape>")
    key(listing, "<Control-l>")
    assert address.get() == str(directory)

    fifo = directory / "pipe"
    os.mkfifo(fifo)
    for invalid in (fifo, directory / "shortcut"):
        try:
            files.copy_file(invalid, directory / "unsafe-copy", threading.Event(), lambda _: None)
        except OSError:
            pass
        else:
            raise AssertionError("Accepted a changed copy source")
        assert not (directory / "unsafe-copy").exists()
    nested = directory.joinpath("One", "Two", "Three", "Four", "Five")
    nested.mkdir(parents=True)
    before = set(root.winfo_children())
    files.open_files(root, nested)
    narrow = next(widget for widget in root.winfo_children() if widget not in before)
    narrow.geometry("590x540")
    root.update()
    overflow = next(widget for widget in descendants(narrow) if isinstance(widget, tk.Menubutton))
    menu = narrow.nametowidget(overflow["menu"])
    assert menu.index("end") >= 0
    edit = next(widget for widget in descendants(narrow) if isinstance(widget, ttk.Button)
                and widget["text"] == "EDIT PATH")
    assert edit.winfo_rootx() + edit.winfo_reqwidth() <= narrow.winfo_rootx() + narrow.winfo_width()
    menu.invoke(0)
    root.update()
    assert not overflow.winfo_exists() or overflow["text"] == "…"
    narrow.destroy()

    root.destroy()
print("Natural sort, selection, rename undo and independent folder windows passed.")
