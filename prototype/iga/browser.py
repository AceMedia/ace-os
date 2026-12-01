"""Standalone Ace window for the reusable uConsole IGA browser helpers."""
import sys

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QMainWindow, QPushButton, QVBoxLayout, QWidget

import iga


def main():
    iga.prepare_app()
    app = QApplication(sys.argv)
    app.setApplicationName("IGA")
    widgets, core = iga.load_engine()
    window = QMainWindow()
    window.setWindowTitle("IGA")
    window.resize(1040, 700)
    colours = {"bg": "#1c1a20", "card": "#24212a", "text": "#f0ebf1", "muted": "#b0a9b6",
               "border": "#3a3540", "accent": "#f39510"}
    app.setStyleSheet("QMainWindow, QWidget { background: #1c1a20; color: #f0ebf1; }"
                      "QPushButton, QLineEdit { background: #24212a; border: 1px solid #3a3540; padding: 6px; }")

    class WebPage(core.QWebEnginePage):
        def acceptNavigationRequest(self, url, navigation_type, main_frame):
            return not main_frame or url.scheme() in {"http", "https", "data", "about"}

    container = QWidget()
    layout = QVBoxLayout(container)
    navigation = QHBoxLayout()
    layout.addLayout(navigation)
    address = QLineEdit()
    address.setPlaceholderText("Enter a web address")
    view = widgets.QWebEngineView()
    page = WebPage(view)
    iga.deny_permissions(page, core.QWebEnginePage)
    view.setPage(page)
    layout.addWidget(view, 1)

    def home():
        links = [{"title": title, "url": url} for title, url in (
            ("Ace Media", "https://acemedia.ninja/"),
            ("Ace Kit", "https://kit.acemedia.ninja/"),
            ("Ace Media Host", "https://acemedia.host/"),
        )]
        html = iga.start_page(links, colours)
        view.setHtml(html.partition("<p class='muted'>")[0] + "</body></html>")
        address.clear()

    def navigate():
        result = iga.to_url(address.text())
        if result is None:
            return
        action, value = result
        if action == "refuse":
            window.statusBar().showMessage(value, 5000)
        elif value == iga.START:
            home()
        else:
            view.setUrl(QUrl(value))

    for label, callback in (("Back", view.back), ("Forward", view.forward),
                            ("Reload", view.reload), ("Home", home)):
        button = QPushButton(label)
        button.clicked.connect(callback)
        navigation.addWidget(button)
    navigation.addWidget(address, 1)
    address.returnPressed.connect(navigate)
    view.urlChanged.connect(lambda url: address.setText(
        url.toString() if url.scheme() in {"http", "https"} else ""))
    window.setCentralWidget(container)
    home()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
