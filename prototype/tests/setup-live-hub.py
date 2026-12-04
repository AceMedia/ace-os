import os,runpy,subprocess,sys,tempfile,tkinter as tk
from pathlib import Path
from tkinter import font, ttk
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
for which,script in [('INSTALL ACE OS','installer.py'),('TRY ACE FULL','shell.py'),('TRY ACE LITE','shell.py'),('FILE RECOVERY','recovery.py')]:
    def check(r):
        r.geometry(f"{r.winfo_screenwidth()}x{r.winfo_screenheight()}+0+0")
        r.update();r.focus_force();r.event_generate('<Escape>');r.update()
        buttons={w['text']:w for w in traverse(r) if isinstance(w,ttk.Button)}
        assert {"TRY ACE FULL","TRY ACE LITE","INSTALL ACE OS","FILE RECOVERY","DIAGNOSTICS","UTILITIES"} <= buttons.keys()
        assert which in buttons,buttons
        for w in buttons.values():
            x,y=w.winfo_rootx(),w.winfo_rooty()
            assert w.winfo_ismapped() and 0<=x<x+w.winfo_width()<=r.winfo_screenwidth() and 0<=y<y+w.winfo_height()<=r.winfo_screenheight()
        # A tablet may report ordinary desktop DPI despite a dense panel.
        # Exercise landscape, portrait and the compact one-column layout.
        if which == 'INSTALL ACE OS':
            menu = next(w for w in traverse(r) if isinstance(w, tk.Menu))
            with patch.object(subprocess, "Popen") as spawn:
                assert menu.entrycget(2, "label") == "Terminal"
                menu.invoke(2)
                spawn.assert_called_once_with(("/usr/bin/ace-terminal",), cwd=base)
            r.attributes('-fullscreen', False)
            r.overrideredirect(True)
            for width, height in [(2736,1824), (1824,2736), (1280,800),
                                  (800,480), (640,360), (375,667), (320,480)]:
                r.geometry(f'{width}x{height}+0+0')
                r.update()
                for button in buttons.values():
                    x = button.winfo_rootx() - r.winfo_rootx()
                    y = button.winfo_rooty() - r.winfo_rooty()
                    assert 0 <= x < x + button.winfo_width() <= width
                    assert 0 <= y < y + button.winfo_height() <= height, (width, height, button["text"], y, button.winfo_height())
                    face = font.Font(root=r, font=ttk.Style(r).lookup(button['style'], 'font'))
                    assert face.measure(button['text']) + 8 <= button.winfo_width()
                    assert button.winfo_height() >= (80 if width >= 1800 else 38) , (width, height, button["text"], button.winfo_height())
        buttons[which].invoke()
    with tempfile.TemporaryDirectory() as home,patch.object(Path,'is_file',f),patch.object(Path,'is_dir',d),patch.object(Path,'home',return_value=Path(home)),patch.object(tk.Tk,'mainloop',check),patch.object(os,'execv') as launch:
        runpy.run_path(str(base/'setup.py'));assert launch.call_count==1 and launch.call_args.args[1][-1].endswith('/'+script)
    print('PASS',which,script)
