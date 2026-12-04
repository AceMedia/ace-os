#!/usr/bin/env python3
"""Run the uConsole Media page on its own."""
import argparse
import json
from pathlib import Path
from PyQt6.QtCore import QFileSystemWatcher, QTimer
from PyQt6.QtWidgets import QApplication, QMainWindow
from ops_gui import media, style


def desktop_theme(path):
    try:
        mode = json.loads(path.read_text(encoding="utf-8")).get("theme")
    except (OSError, ValueError, AttributeError):
        mode = None
    return mode if mode in ("dark", "light") else "dark"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", choices=("dark", "light"))
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    app = QApplication(["Ace Media Player"])
    app.setStyle("Fusion")
    window = QMainWindow()
    appearance = Path.home() / ".config/ace-os/appearance.json"
    window.theme = args.theme or desktop_theme(appearance)
    window.setWindowTitle("Ace Media Player")
    window.resize(1120, 720)
    window.setStyleSheet(style.stylesheet(window.theme))
    page = media.build(window)
    window.setCentralWidget(page)
    if hasattr(page, "stop"):
        app.aboutToQuit.connect(page.stop)
    elif args.smoke:
        raise SystemExit("Qt Multimedia player controls did not initialise")
    if args.theme is None and appearance.parent.is_dir():
        watcher = QFileSystemWatcher([str(appearance.parent)], window)

        def follow_desktop_theme(_):
            if appearance.is_file() and str(appearance) not in watcher.files():
                watcher.addPath(str(appearance))
            selected = desktop_theme(appearance)
            if selected != window.theme:
                window.theme = selected
                window.setStyleSheet(style.stylesheet(selected))
                window.update()

        watcher.directoryChanged.connect(follow_desktop_theme)
        watcher.fileChanged.connect(follow_desktop_theme)
        follow_desktop_theme("")
    window.show()
    if args.smoke:
        QTimer.singleShot(700, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

