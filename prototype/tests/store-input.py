"""Check Store input and idle lifecycle without querying or changing APT."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from threading import get_ident
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import store

root = tk.Tk()
root.withdraw()
failures = []
root.report_callback_exception = lambda *args: failures.append(args)

def descend(widget):
    for child in widget.winfo_children():
        yield child
        yield from descend(child)

def wait_ms(duration):
    flag = tk.BooleanVar(root)
    root.after(duration, flag.set, True)
    root.wait_variable(flag)
    assert not failures, failures

fixtures = [(f"fixture-{index}", "Fixture application") for index in range(35)]
main = get_ident()

def package_query(*args, **kwargs):
    assert get_ident() != main
    return SimpleNamespace(stdout="fixture-1 installed\nfixture-2 config-files\n")
with patch.object(store.subprocess, "run", side_effect=package_query), \
     patch.object(store, "steam_install_constraint", return_value=""), \
     patch.object(store, "app_details", return_value={}), \
     patch.object(store, "installed_apps", return_value=[fixtures[1]]) as installed, \
     patch.object(store, "search_apt", side_effect=lambda query: fixtures if query else []) as catalogue:
    store.open_store(root)
    view = root._ace_store
    wait_ms(700)
    assert len(root.tk.call("after", "info")) == 0
    search = next(w for w in descend(view) if isinstance(w, tk.Entry))
    search.insert(0, "fixture")
    wait_ms(700)
    catalogue.assert_called_with("fixture")
    canvas = next(w for w in descend(view) if isinstance(w, tk.Canvas))
    assert canvas.yview()[1] < 1
    canvas.event_generate("<Button-5>", x=10, y=10)
    root.update()
    assert canvas.yview()[0] > 0
    search.focus_force()
    search.event_generate("<Escape>")
    root.update()
    assert not search.get()
    category = next(w for w in descend(view) if isinstance(w, ttk.Combobox))
    category.set("Installed apps")
    wait_ms(700)
    installed.assert_called_with({"fixture-1"}, "")
    assert any(isinstance(w, tk.Label) and w["text"] == "fixture-1" and w.winfo_ismapped()
               for w in descend(view))
    reset = next(w for w in descend(view) if isinstance(w, ttk.Button) and w["text"] == "RESET")
    search.insert(0, "fixture")
    reset.invoke()
    assert category.get() == "All apps" and not search.get()
    view.destroy()
    wait_ms(450)
    assert len(root.tk.call("after", "info")) == 0
root.destroy()
print("Store wheel scrolling, Escape to clear and zero idle package polling passed.")

