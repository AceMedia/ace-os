#!/usr/bin/env python3
"""Run the uConsole Media page on its own."""
import argparse
import json
from pathlib import Path
from PyQt6.QtCore import QFileSystemWatcher, QTimer
from PyQt6.QtGui import QActionGroup
from PyQt6.QtMultimedia import QMediaDevices
from PyQt6.QtWidgets import QApplication, QLabel, QMainWindow
from ops_gui import media, style


# Match the Ace desktop surfaces while retaining the uConsole player layout.
ACE_SURFACES = {
    "dark": {"bg": "#1c1a20", "panel": "#24212a", "card": "#24212a",
             "row": "#2b2731", "border": "#3a3540", "text": "#f0ebf1",
             "muted": "#b0a9b6", "tab_off": "#1c1a20", "tab_hover": "#35303b",
             "btn": "#24212a", "accent": "#f39510", "accent2": "#ffb34d", "field": "#1c1a20"},
    "light": {"bg": "#f3f0f4", "panel": "#e9e4eb", "card": "#f3f0f4",
              "row": "#e9e4eb", "border": "#cfc7d1", "text": "#2a252e",
              "muted": "#625b68", "tab_off": "#f3f0f4", "tab_hover": "#ddd6df",
              "btn": "#e9e4eb", "accent": "#f39510", "accent2": "#914600", "field": "#f3f0f4"},
}


def apply_theme(window, selected):
    window.theme = selected
    colours = ACE_SURFACES[selected]
    window.setStyleSheet(style.stylesheet(selected) + f"""
        QMainWindow, QMenuBar, QMenu {{
            background: {colours["bg"]};
            color: {colours["text"]};
        }}
        QTreeWidget {{
            background: {colours["panel"]};
            alternate-background-color: {colours["row"]};
            color: {colours["text"]};
            border: 1px solid {colours["border"]};
        }}
        QTreeWidget::item:selected, QMenuBar::item:selected, QMenu::item:selected {{
            background: {colours["accent"]};
            color: #211722;
        }}
        QPushButton:pressed, QTableWidget::item:selected, #tag {{ color: #211722; }}
    """)


def desktop_theme(path):
    try:
        mode = json.loads(path.read_text(encoding="utf-8")).get("theme")
    except (OSError, ValueError, AttributeError):
        mode = None
    return mode if mode in ("dark", "light") else "dark"


def audio_menu(window, output):
    menu = window.menuBar().addMenu("Audio output")
    devices = QMediaDevices(window)
    group = QActionGroup(menu)
    selected_id = None

    def select(device=None):
        nonlocal selected_id
        selected_id = device.id() if device is not None else None
        output.setDevice(device if device is not None else devices.defaultAudioOutput())

    def refresh():
        outputs = devices.audioOutputs()
        for action in group.actions():
            group.removeAction(action)
        menu.clear()
        if selected_id is None or all(device.id() != selected_id for device in outputs):
            select()
        default = menu.addAction("System default")
        default.setCheckable(True)
        default.setChecked(selected_id is None)
        default.triggered.connect(lambda: select())
        group.addAction(default)
        for device in outputs:
            action = menu.addAction(device.description())
            action.setCheckable(True)
            action.setChecked(device.id() == selected_id)
            action.triggered.connect(lambda _checked, target=device: select(target))
            group.addAction(action)
        if not outputs:
            menu.addAction("No audio outputs available").setEnabled(False)

    devices.audioOutputsChanged.connect(refresh)
    refresh()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", choices=("dark", "light"))
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    app = QApplication(["Ace Media Player"])
    app.setStyle("Fusion")
    window = QMainWindow()
    appearance = Path.home() / ".config/ace-os/appearance.json"
    for mode, colours in ACE_SURFACES.items():
        style.TOKENS[mode].update(colours)
        style.MUTED[mode] = colours["muted"]
    window.setWindowTitle("Ace Media Player")
    window.resize(1120, 720)
    apply_theme(window, args.theme or desktop_theme(appearance))
    page = media.build(window)
    for label in page.findChildren(QLabel):
        if label.text() == media.HARDWARE_NOTE:
            label.hide()
            break
    window.setCentralWidget(page)
    if hasattr(page, "stop"):
        app.aboutToQuit.connect(page.stop)
        audio_menu(window, page.player.audioOutput())
    elif args.smoke:
        raise SystemExit("Qt Multimedia player controls did not initialise")
    if args.theme is None and appearance.parent.is_dir():
        watcher = QFileSystemWatcher([str(appearance.parent)], window)

        def follow_desktop_theme(_):
            if appearance.is_file() and str(appearance) not in watcher.files():
                watcher.addPath(str(appearance))
            selected = desktop_theme(appearance)
            if selected != window.theme:
                apply_theme(window, selected)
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

