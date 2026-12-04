"""Exercise the physical installer controls and credential handoff without block devices."""
import contextlib
import io
import json
from pathlib import Path
import queue
import secrets
import sys
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import installer
import installer_backend as backend


disk = dict(path="/dev/test-disk", size=128_000_000_000, model="Fixture SSD",
            serial="QA", identity="fixture-identity", has_partitions=True, windows_possible=True,
            partitions=[dict(device="/dev/test-disk1",size_bytes=16_000_000_000,fstype="ntfs",label="Windows")])
disk["partitions"].extend(
    dict(device=f"/dev/test-disk{i}", size_bytes=1_000_000_000, fstype="", role="Windows recovery")
    for i in range(2, 6)
)
tiny = {**disk, "path": "/dev/fixture-small", "model": "Small fixture", "size": 64 * 1024**2}
password = secrets.token_urlsafe(18)
requests = queue.SimpleQueue()


class Service:
    def __init__(self, *_): pass
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def settimeout(self, _): pass
    def connect(self, path): assert path == "/run/ace-installer.sock"

    def sendall(self, data):
        self.packet = json.loads(data)
        requests.put(self.packet)

    @contextlib.contextmanager
    def makefile(self):
        response = ["disks", [disk, tiny]] if self.packet[0] == "disks" else ["done", "Fixture complete"]
        yield iter([json.dumps(response) + "\n"])


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


def check(root):
    def wait(condition):
        for _ in range(50):
            root.update()
            if condition(): return
            root.after(20)
        raise AssertionError("Fixture did not reach expected state")

    items = list(descendants(root))
    picker = next(x for x in items if isinstance(x, ttk.Combobox))
    action = next(x for x in items if isinstance(x, ttk.Button) and x['text'] == 'INSTALL')
    wait(lambda: len(picker['values']) == 2)
    assert requests.get()[0] == 'disks'
    assert picker.get() == '' and action.instate(['disabled'])
    picker.current(1)
    root.update()
    assert action.instate(['disabled'])
    assert any(isinstance(w, tk.Label) and w.cget('textvariable') and
               'This selection needs' in root.getvar(w.cget('textvariable')) for w in items)
    picker.current(0)
    picker.event_generate('<<ComboboxSelected>>')
    root.update()
    assert disk['model'] in picker.get() and 'GiB' in picker.get()
    assert 'Windows-compatible partitions' in picker.get()
    chosen_label = picker.get()
    refresh = next(w for w in items if isinstance(w, ttk.Button) and w["text"] == "REFRESH")
    refresh.invoke()
    wait(lambda: picker.get() == chosen_label)
    assert requests.get()[0] == "disks"
    iga = next(x for x in items if isinstance(x, tk.Checkbutton) and x['text'].startswith('IGA'))
    assert root.getboolean(root.getvar(iga['variable']))
    iga.invoke()
    assert not root.getboolean(root.getvar(iga['variable']))
    search = next(x for x in items if isinstance(x, tk.Entry) and x["width"] == 24)
    for char in "no-matching-app":
        search.insert("end", char)
    assert iga.winfo_manager() == "grid"
    wait(lambda: not iga.winfo_manager())
    search.delete(0, "end")
    wait(lambda: iga.winfo_manager() == "grid")

    def review(cancel=False):
        dialog = next(x for x in root.winfo_children() if isinstance(x, tk.Toplevel))
        elements = list(descendants(dialog))
        labels = ' '.join(x['text'] for x in elements if isinstance(x, tk.Label))
        assert disk['identity'] in labels and 'Windows' in labels and 'erased' in labels
        assert "128 MiB FAT32" in labels and "ext4" in labels
        existing = next(x for x in elements if isinstance(x,tk.Text))
        entries = existing.get("1.0", "end").splitlines()
        assert "/dev/test-disk1" in entries[0] and "ntfs" in entries[0]
        assert "/dev/test-disk2" in entries[1] and "Windows recovery" in entries[1]
        assert "unknown filesystem" in entries[1]
        assert "Existing partitions (5)" in labels
        scroll = next(x for x in elements if isinstance(x, ttk.Scrollbar))
        dialog.update()
        assert existing.yview()[1] < 1.0
        scroll.tk.call(scroll["command"], "moveto", 1)
        assert existing.yview()[1] == 1.0
        assert "/dev/test-disk5" in existing.get("@0,0", "end")
        assert dialog.winfo_reqheight() < root.winfo_screenheight()
        fields = [x for x in elements if isinstance(x, ttk.Entry)]
        assert fields[1]['show'] and fields[2]['show']
        reveal = next(x for x in elements if isinstance(x, ttk.Checkbutton) and x["text"] == "Show passwords")
        reveal.invoke()
        assert fields[1]["show"] == fields[2]["show"] == ""
        reveal.invoke()
        assert fields[1]["show"] == fields[2]["show"] == "*"
        if cancel:
            next(x for x in elements if isinstance(x, ttk.Button) and x['text']=='CANCEL').invoke()
            return
        keyboard_button = next(x for x in elements if isinstance(x, ttk.Button) and x["text"] == "ON-SCREEN KEYBOARD")
        keyboard_button.invoke()
        root.update()
        keyboard = next(x for x in dialog.winfo_children() if isinstance(x, tk.Toplevel))
        def tap(name):
            key = next(x for x in keyboard.winfo_children() if x["text"] == name)
            assert isinstance(key, ttk.Button)
            key.invoke()
        for name in ("a", "Shift", "B", "Symbols", "!", "Backspace"):
            tap(name)
        assert fields[0].get() == "aB"
        tap("Next")
        tap("@")
        tap("`")
        assert fields[1].get() == "@`" and fields[1]["show"] == "*"
        tap("Close")
        assert not keyboard.winfo_exists()
        for field in fields:
            field.delete(0, "end")
        submit = next(x for x in elements if isinstance(x, ttk.Button) and x['text']=='ERASE AND INSTALL')
        for x,value in zip(fields, ('operator',password,'different','')):
            x.insert(0,value)
        submit.invoke()
        assert dialog.winfo_exists() and requests.empty()
        assert fields[2].selection_present()
        fields[2].delete(0,'end'); fields[2].insert(0,password)
        submit.invoke()
        assert dialog.winfo_exists() and requests.empty()
        assert dialog.focus_get() is fields[3]
        fields[3].insert(0,'ERASE')
        submit.invoke()
    root.after(150, lambda: review(True))
    action.invoke()
    assert requests.empty()
    root.after(150, review)
    action.invoke()
    wait(lambda: not requests.empty())
    assert requests.get() == ['install-physical', disk['path'], 'full', [],
                              [disk['identity'],'operator',password]]
    root.destroy()


real_is_file = Path.is_file
def fixture_file(path):
    return str(path).endswith('/install/apps/iga/Packages') or real_is_file(path)


with patch.object(installer.socket,'socket',Service), patch.object(tk.Tk,'mainloop',check), \
        patch.object(Path,'is_file',fixture_file), \
        patch.object(installer, 'profile_sizes', return_value={'full': 3 * 1024**3}):
    installer.main()

with patch.object(backend,'physical_disks',return_value=[disk]), patch.object(backend,'run_install') as run, \
        contextlib.redirect_stdout(io.StringIO()):
    backend.install_physical(disk['path'],'full',[],['changed-identity','operator',password])
    run.assert_not_called()
    backend.install_physical(disk['path'],'full',['iga'],[disk['identity'],'operator',password])
    args=run.call_args.args
    assert args[0]==['/bin/bash',str(backend.PHYSICAL_RUNNER),disk['path'],'full',disk['identity'],'operator','iga']
    assert args[2]==f"ERASE {disk['identity']}\n{password}\n"
    assert password not in args[0]
print('Physical selection, IGA default/opt-out, Windows erase warning, cancel, credentials, stale drive and stdin handoff passed')
