#!/usr/bin/env python3
"""Run the uConsole Media page on its own."""
import argparse
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QMainWindow
from ops_gui import media, style


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    app = QApplication(["Ace Media Player"])
    app.setStyle("Fusion")
    window = QMainWindow()
    window.theme = args.theme
    window.setWindowTitle("Ace Media Player")
    window.resize(1120, 720)
    window.setStyleSheet(style.stylesheet(args.theme))
    page = media.build(window)
    window.setCentralWidget(page)
    if hasattr(page, "stop"):
        app.aboutToQuit.connect(page.stop)
    elif args.smoke:
        raise SystemExit("Qt Multimedia player controls did not initialise")
    window.show()
    if args.smoke:
        QTimer.singleShot(700, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

