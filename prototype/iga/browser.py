"""Ace OS launcher for the shared IGA desktop browser."""
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QStandardPaths

from iga_browser import browser, desktop

ACE_LINKS = (
    ("Ace Media", "https://acemedia.ninja/"),
    ("Ace Kit", "https://kit.acemedia.ninja/"),
    ("Ace Media Host", "https://acemedia.host/"),
)


def main():
    QCoreApplication.setOrganizationName("AceMedia")
    QCoreApplication.setApplicationName("IGA Browser")
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    if not Path(browser.bookmarks_path(str(folder))).exists():
        for title, url in ACE_LINKS:
            browser.add_bookmark(str(folder), title, url)
    return desktop.main(folder=folder)


if __name__ == "__main__":
    raise SystemExit(main())
