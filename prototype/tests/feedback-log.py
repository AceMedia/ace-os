"""Check the report tail never starts halfway through a private log field."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop.feedback import LOG_BYTES, log_tail, redact_game_log, steam_log_excerpt

with TemporaryDirectory() as folder:
    path = Path(folder) / "game.log"
    path.write_text("token=" + "x" * (LOG_BYTES * 2), encoding="utf-8")
    assert log_tail(path) == ""
    path.write_text("token=" + "x" * (LOG_BYTES * 2) + "\nDXVK: Device lost\n", encoding="utf-8")
    assert log_tail(path) == "DXVK: Device lost\n"
    line = "DXVK " + "x" * (LOG_BYTES - 5)
    path.write_text("Earlier line\n" + line, encoding="utf-8")
    assert log_tail(path) == line
    report = redact_game_log("Authorization: Bearer fake-token\nDXVK: Device lost")
    assert "fake-token" not in report and "DXVK: Device lost" in report
with TemporaryDirectory() as folder:
    home = Path(folder)
    assert steam_log_excerpt(home, home / "Steam") == ""
    (home / "steam-1361510.log").write_text("DXVK: Device lost\n")
    (home / "steam-invalid.log").write_text("Unrelated document\n")
    logs = home / "Steam/logs"
    logs.mkdir(parents=True)
    (logs / "cef_log.txt").write_text("token=private-test-value\nCEF: GPU process failed\n")
    (logs / "gameprocess_log.txt").write_text("Game process exited\n")
    excerpt = steam_log_excerpt(home, home / "Steam")
    assert "[steam-1361510.log]" in excerpt and "DXVK: Device lost" in excerpt
    assert "CEF: GPU process failed" in excerpt and "Game process exited" in excerpt
    assert "private-test-value" not in excerpt and "Unrelated document" not in excerpt

print("Game-log boundaries and redaction passed.")

if sys.argv[1:] == ["--ui"]:
    import tkinter as tk
    from tkinter import ttk
    from types import SimpleNamespace
    from unittest.mock import patch

    from desktop import feedback

    def controls(parent, kind):
        for child in parent.winfo_children():
            if isinstance(child, kind):
                yield child
            yield from controls(child, kind)

    root = tk.Tk()
    prefs = SimpleNamespace(values={"theme": "dark", "taskbar_edge": "bottom"})
    with (patch.object(feedback.effects, "screenshot", return_value=None),
          patch.object(feedback.shutil, "which", return_value=None),
          patch.object(feedback.subprocess, "Popen") as external):
        feedback.open_feedback(root, prefs)
        editor = root.ace_feedback
        next(controls(editor, tk.Entry)).insert(0, "Game crashed")
        attempt, expected, actual = controls(editor, tk.Text)
        attempt.insert("1.0", "I opened a game")
        actual.insert("1.0", "The window closed")
        review = next(w for w in controls(editor, ttk.Button) if w["text"].casefold() == "review report")
        review.invoke()
        panel = next(controls(editor, tk.Toplevel))
        body = next(controls(panel, tk.Text))
        assert panel.title() == "Review feedback"
        assert body["state"] == "disabled"
        assert "I opened a game" in body.get("1.0", "end")
        assert "Ace session diagnostics" not in body.get("1.0", "end")
        panel.destroy()
        opt_in = next(w for w in controls(editor, tk.Checkbutton) if w["text"] == "Include diagnostics")
        opt_in.invoke()
        review.invoke()
        body = next(controls(next(controls(editor, tk.Toplevel)), tk.Text))
        assert "Ace session diagnostics" in body.get("1.0", "end")
        external.assert_not_called()
    root.destroy()
    print("Feedback preview and diagnostics opt-in passed.")
