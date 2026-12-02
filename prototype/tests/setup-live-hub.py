import os,runpy,sys,tempfile,tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
real_file=Path.is_file;real_dir=Path.is_dir
def f(p):
    if str(p)=='/opt/ace-os/install-to-uefi-target.sh':return True
    if str(p)=='/etc/ace-os/installed-vm':return False
    return real_file(p)
def d(p):return str(p)=='/run/live' or real_dir(p)
def traverse(w):
    for kid in w.winfo_children():
        yield kid;yield from traverse(kid)
for which,script in [('INSTALL ACE OS','installer.py'),('TRY FULL DESKTOP','shell.py'),('TRY LIGHT DESKTOP','shell.py'),('FILE RECOVERY','recovery.py')]:
    def check(r):
        r.geometry(f"{r.winfo_screenwidth()}x{r.winfo_screenheight()}+0+0")
        r.update();r.focus_force();r.event_generate('<Escape>');r.update()
        buttons={w['text']:w for w in traverse(r) if isinstance(w,ttk.Button)}
        assert {"TRY FULL DESKTOP","TRY LIGHT DESKTOP","INSTALL ACE OS","FILE RECOVERY","DIAGNOSTICS","UTILITIES"} <= buttons.keys()
        assert which in buttons,buttons
        for w in buttons.values():
            x,y=w.winfo_rootx(),w.winfo_rooty()
            assert w.winfo_ismapped() and 0<=x<x+w.winfo_width()<=r.winfo_screenwidth() and 0<=y<y+w.winfo_height()<=r.winfo_screenheight()
        buttons[which].invoke()
    with tempfile.TemporaryDirectory() as home,patch.object(Path,'is_file',f),patch.object(Path,'is_dir',d),patch.object(Path,'home',return_value=Path(home)),patch.object(tk.Tk,'mainloop',check),patch.object(os,'execv') as launch:
        runpy.run_path(str(base/'setup.py'));assert launch.call_count==1 and launch.call_args.args[1][-1].endswith('/'+script)
    print('PASS',which,script)
