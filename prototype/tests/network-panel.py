"""Check network report, glyph thresholds and non-disclosure without a radio."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop.network_manager import security
from desktop.network_panel import Indicator, describe, safe_error

assert security(1, 0, 0x100) == "WPA2"
assert security(1, 0, 0x400) == "WPA3"
assert security(1, 0, 0x200) == "Enterprise"
assert security(0, 0, 0x800) == "Enhanced open"
assert security(0, 0, 0) == "Open"
assert "fixture-secret" not in safe_error(RuntimeError("fixture-secret"))


class Image:
    def blank(self):
        self.pixels = []

    def put(self, colour, to):
        self.pixels.append((colour, to))


widget = object.__new__(Indicator)
widget.image = Image()
widget.colours = ("bg", "ink", "hover", "grey", "active")
for strength, expected in [(0, 1), (25, 1), (26, 2), (50, 2), (75, 3), (100, 4)]:
    widget.state = dict(wireless_connected=True, signal=strength)
    widget.draw()
    assert sum(c == "active" for c, _ in widget.image.pixels) == expected
widget.state = {}
widget.draw()
assert all(c == "grey" for c, _ in widget.image.pixels)
widget.state = dict(carrier=True, wired_connected=True)
widget.draw()
assert len(widget.image.pixels) > 4 and all(c == "active" for c, _ in widget.image.pixels)
widget.state.update(wireless_connected=True, signal=50)
widget.draw()
wired_cells = [(colour, rect) for colour, rect in widget.image.pixels if rect[2] <= 16]
wifi_cells = [(colour, rect) for colour, rect in widget.image.pixels if rect[0] >= 16]
assert len(wired_cells) > 4 and all(colour == "active" for colour, _ in wired_cells)
assert [colour for colour, _ in wifi_cells] == ["active", "active", "grey", "grey"]

assert "hardware switch" in describe(dict(wired="",wifi="wlan0",wireless_connected=False,hardware=False))
widget.button = Mock()
widget.desktop = SimpleNamespace(ace_status=Mock())
widget.copy_connection_text("2001:db8::1", "IP address copied.")
widget.button.clipboard_clear.assert_called_once()
widget.button.clipboard_append.assert_called_once_with("2001:db8::1")
widget.desktop.ace_status.set.assert_called_once_with("IP address copied.")
print("Network glyph, security, clipboard confirmation and sanitised errors passed.")
