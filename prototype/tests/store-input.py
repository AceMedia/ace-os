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
    search = next(w for w in descend(view) if isinstance(w, ttk.Entry))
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
media_installed = False
media_actions = []


def media_request(action, key):
    global media_installed
    media_actions.append((action, key))
    assert key == "ace-os-media"
    if action == "preview-media":
        return True, {"size": 1048576, "downloads": 2, "installs": 2, "upgrades": 0}
    assert action in ("install-media", "remove-module"), action
    media_installed = action == "install-media"
    return True, "Ace Media state changed."


def media_inventory(*_args, **_options):
    return SimpleNamespace(stdout="ace-os-media installed\n" if media_installed else "")


with patch.object(store.Path, "is_socket", return_value=True), \
     patch.object(store.subprocess, "run", side_effect=media_inventory), \
     patch.object(store, "steam_install_constraint", return_value=""), \
     patch.object(store, "app_details", return_value={}), \
     patch.object(store, "request", side_effect=media_request), \
     patch.object(store.dialog, "confirm", return_value=True) as confirm, \
     patch.object(store.shutil, "which", return_value="/usr/bin/ace-media"), \
     patch.object(store.subprocess, "Popen") as launch:
    store.open_store(root)
    view = root._ace_store
    wait_ms(650)
    title = next(w for w in descend(view) if isinstance(w, tk.Label) and w["text"] == "Ace Media Player")
    card = title.master.master
    button = next(w for w in descend(card) if isinstance(w, ttk.Button) and w["text"] == "PREVIEW")
    button.invoke()
    wait_ms(650)
    assert media_actions == [("preview-media", "ace-os-media"), ("install-media", "ace-os-media")]
    assert "including dependencies" in confirm.call_args.args[2]
    assert button["text"] == "OPEN"
    button.invoke()
    launch.assert_called_once_with(["ace-media"])
    remove = next(w for w in descend(card) if isinstance(w, ttk.Button) and w["text"] == "REMOVE")
    remove.invoke()
    wait_ms(650)
    assert media_actions[-1] == ("remove-module", "ace-os-media")
    assert button["text"] == "PREVIEW"
    view.destroy()
    wait_ms(450)
with patch.object(store.Path, "is_socket", return_value=True), \
     patch.object(store.subprocess, "run", return_value=SimpleNamespace(stdout="")), \
     patch.object(store, "steam_install_constraint", return_value=""), \
     patch.object(store, "app_details", return_value={}) as metadata, \
     patch.object(store, "download_plan", side_effect=[
         store.CatalogueMissing("Unable to locate package mousepad:amd64"),
         store.DownloadPlan(size=1024, downloads=1, installs=1, upgrades=0),
     ]) as plan, \
     patch.object(store, "request", return_value=(True, "Catalogue refreshed")) as request, \
     patch.object(store.dialog, "confirm", return_value=False) as confirm:
    store.open_store(root)
    view = root._ace_store
    wait_ms(650)
    title = next(w for w in descend(view) if isinstance(w, tk.Label) and w["text"] == "Mousepad")
    preview = next(w for w in descend(title.master.master)
                   if isinstance(w, ttk.Button) and w["text"] == "PREVIEW")
    metadata.reset_mock()
    preview.invoke()
    wait_ms(850)
    request.assert_called_once_with("refresh-catalogue", "")
    metadata.assert_called_once()
    assert [call.args for call in plan.call_args_list] == [("mousepad",), ("mousepad",)]
    assert confirm.call_args.args[1] == "Install Mousepad?"
    assert preview["text"] == "PREVIEW"
    request.reset_mock()
    refresh = next(w for w in descend(view) if isinstance(w, ttk.Button) and w["text"] == "REFRESH CATALOGUE")
    refresh.invoke()
    wait_ms(650)
    request.assert_called_once_with("refresh-catalogue", "")
    assert refresh.instate(["!disabled"])
    assert plan.call_count == 2
    view.geometry("350x500")
    wait_ms(200)
    search = next(w for w in descend(view) if isinstance(w, ttk.Entry))
    assert search.winfo_width() >= 150
    for title in ("REFRESH CATALOGUE", "VIVALDI DOWNLOAD"):
        control = next(w for w in descend(view) if isinstance(w, ttk.Button) and w["text"] == title)
        assert control.winfo_ismapped()
        assert control.winfo_rootx() + control.winfo_width() <= view.winfo_rootx() + view.winfo_width()
    view.destroy()
    wait_ms(450)
root.destroy()
print("Store wheel scrolling, Escape to clear and zero idle package polling passed.")

print("The Media card previews, confirms, installs, opens and removes through the expected actions.")
