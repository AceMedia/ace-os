"""Check that a paused or hidden Monitor stops polling and resumes on demand."""
from concurrent.futures import Future
from pathlib import Path
import sys
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import monitor, theme


class SampleExecutor:
    def submit(self, collect):
        samples.append(collect)
        result = Future()
        result.set_result(((len(samples) * 100, len(samples) * 80), "1 GiB RAM", []))
        return result

    def shutdown(self, **_options):
        pass


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


def pump(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        root.update()
        time.sleep(.02)


def track_after(widget, delay, callback=None, *args):
    if delay == 500 and getattr(callback, "__module__", None) == monitor.__name__:
        polls.append(delay)
    return after(widget, delay, callback, *args)


root = tk.Tk()
root.withdraw()
theme.apply(root, "dark")
after = tk.Misc.after
samples = []
polls = []
try:
    with patch.object(monitor, "ThreadPoolExecutor", return_value=SampleExecutor()), \
            patch.object(tk.Misc, "after", track_after):
        window = theme.app_window(root)
        monitor.open_monitor(window)
        pump(.3)
        assert samples, "Monitor did not sample when first shown"
        pause = next(widget for widget in descendants(window) if isinstance(widget, ttk.Checkbutton))
        pause.invoke()
        before = len(samples)
        pump(2.2)
        assert len(samples) == before, "Paused Monitor sampled"
        pause.invoke()
        pump(.3)
        assert len(samples) > before, "Unpausing did not resume sampling"

        window.withdraw()
        before = len(samples)
        pump(2.2)
        assert len(samples) == before, "Hidden Monitor sampled"
        window.deiconify()
        pump(.3)
        assert len(samples) > before, "Showing the window did not resume sampling"
        window.destroy()
        window = theme.app_window(root)
        notebook = ttk.Notebook(window)
        notebook.pack(fill="both", expand=True)
        overview = ttk.Frame(notebook)
        processes = ttk.Frame(notebook)
        notebook.add(overview, text="Overview")
        notebook.add(processes, text="Processes")
        monitor.open_monitor(window, parent=processes)
        before = len(samples)
        pump(.3)
        assert len(samples) == before, "Inactive Processes tab sampled"
        notebook.select(processes)
        pump(.3)
        assert len(samples) > before, "Showing the Processes tab did not start sampling"
        notebook.select(overview)
        before = len(samples)
        pump(2.2)
        assert len(samples) == before, "Hidden Processes tab sampled"
        notebook.select(processes)
        pump(.3)
        assert len(samples) > before, "Reopening the Processes tab did not resume sampling"
        assert not polls, f"Monitor scheduled {len(polls)} idle polling callbacks"
finally:
    root.destroy()
print("Monitor paused and hidden without polling, then resumed on demand.")
