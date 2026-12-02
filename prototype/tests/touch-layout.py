"""Check opt-in target sizing, restoration and persistence on real Tk widgets."""
import tempfile
import tkinter as tk
from tkinter import ttk
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import theme, touch_layout

with tempfile.TemporaryDirectory() as temp, patch.object(Path,"home",return_value=Path(temp)):
    root = tk.Tk()
    theme.apply(root, "dark")
    button = theme.primary_button(root,text="Select",padx=2,pady=2)
    check = tk.Checkbutton(root,text="Option",padx=2,pady=2)
    themed = ttk.Checkbutton(root, text="Pixel toggle")
    tree = ttk.Treeview(root)
    for widget in (button,check,themed,tree):
        widget.pack()
    toggle = touch_layout.settings_controls(root,root)
    root.update()
    def sizes():
        return (button.winfo_reqheight(), check.winfo_reqheight(), themed.winfo_reqheight(),
                int(ttk.Style(root).lookup("Treeview", "rowheight")))
    small = sizes()
    toggle.invoke();root.update();large = sizes()
    assert all(big > normal for big,normal in zip(large,small)),(large,small)
    root.destroy()
    root=tk.Tk();theme.apply(root,"dark")
    assert root.ace_large_touch and touch_layout.preference().is_file()
    touch_layout.save(root,False);root.update()
    assert not touch_layout.preference().exists()
    root.destroy()
print("Larger native buttons, classic options and file rows passed; persisted and switched off")
