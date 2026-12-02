"""Ace OS launcher for the shared IGA desktop browser."""
from pathlib import Path
import sys

from PyQt6.QtCore import QCoreApplication, QStandardPaths
from PyQt6.QtGui import QIcon

from iga_browser import browser, desktop

ACE_HOME = "https://acemedia.ninja/"
ACE_LINKS = (
    ("Ace Media", ACE_HOME),
    ("Ace Kit", "https://kit.acemedia.ninja/"),
    ("Ace Media Host", "https://acemedia.host/"),
    ("IGA Browser", "https://iga.acemedia.ninja/"),
)


def main():
    QCoreApplication.setOrganizationName("AceMedia")
    QCoreApplication.setApplicationName("IGA Browser")
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    if not Path(browser.bookmarks_path(str(folder))).exists():
        for title, url in ACE_LINKS:
            browser.add_bookmark(str(folder), title, url)
    def brand_window(app, window):
        icon = QIcon(str(Path(__file__).with_name("logo.png")))
        app.setWindowIcon(icon)
        window.setWindowIcon(icon)

    return desktop.main(argv=sys.argv[1:] or [ACE_HOME], folder=folder, on_ready=brand_window)


if __name__ == "__main__":
    raise SystemExit(main())
