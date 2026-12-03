"""Session-wide Openbox decorations and picom composition."""
import atexit
import os
from pathlib import Path
import re
import shutil
import subprocess

from . import theme

BASE_THEME = Path("/usr/share/themes/Ace/openbox-3/themerc")
PRESETS = {
    "Ace Kit": {"radius": 7, "width": 1, "colour": "#60505e", "shadow": 35},
    "Soft": {"radius": 14, "width": 1, "colour": "#786e83", "shadow": 55},
    "Classic": {"radius": 0, "width": 2, "colour": "#426dc0", "shadow": 20},
    "Minimal": {"radius": 3, "width": 0, "colour": "#60505e", "shadow": 0},
}
LIMITS = {"radius": 24, "width": 6, "shadow": 80}


def validate(value):
    if not isinstance(value, dict):
        return None
    colour = value.get("colour")
    if not isinstance(colour, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", colour):
        return None
    if any(type(value.get(key)) is not int or not 0 <= value[key] <= limit
           for key, limit in LIMITS.items()):
        return None
    return {key: value[key] for key in PRESETS["Ace Kit"]}


def saved_presets(value):
    if not isinstance(value, dict):
        return {}
    return {name: clean for name, settings in value.items()
            if 0 < len(name.strip()) <= 32 and name not in (*PRESETS, "Custom")
            and (clean := validate(settings)) is not None}


def replace_file(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".new")
    temporary.write_text(contents)
    temporary.replace(path)



def configure_openbox():
    # Openbox derives the hit targets from the title-label font height.
    config_dir = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    config = config_dir / "openbox/rc.xml"
    source = config if config.is_file() else Path("/etc/xdg/openbox/rc.xml")
    original = source.read_text()

    def enlarge(match):
        return re.sub(r"(<size>)(\d+)(</size>)",
                      lambda size: f"{size[1]}{max(13, int(size[2]))}{size[3]}", match[0])

    contents = re.sub(r'<font\s+place="(?:ActiveWindow|InactiveWindow)"[^>]*>.*?</font>',
                      enlarge, original, flags=re.S)
    # Select our generated decorations even on systems with an older user rc.xml.
    contents = re.sub(r"(<theme\b[^>]*>.*?<name>)\s*[^<]+(</name>)",
                      lambda match: match[1] + "Ace Session" + match[2], contents, count=1, flags=re.S)
    if contents != original:
        replace_file(config, contents)

def decoration(base, settings, mode):
    palette = dict(zip(theme.TOKEN_NAMES, theme.PALETTES[mode]))
    background, panel, line, ink, muted = (palette[key] for key in ("BG", "PANEL", "LINE", "INK", "MUTED"))
    values = {
        "border.width": settings["width"],
        "window.handle.width": 0,
        "window.active.border.color": settings["colour"],
        "window.inactive.border.color": line,
        "window.active.client.color": panel,
        "window.inactive.client.color": line,
        "window.active.title.bg.color": panel,
        "window.inactive.title.bg.color": background,
        "window.active.label.text.color": ink,
        "window.inactive.label.text.color": muted,
        "window.*.button.unpressed.image.color": ink,
        "window.*.button.hover.bg.color": theme.ORANGE,
        "window.*.button.pressed.bg.color": line,
        "window.*.button.pressed.image.color": ink,
        "menu.border.color": line,
        "menu.items.bg.color": panel,
        "menu.items.text.color": ink,
        "menu.items.disabled.text.color": muted,
        "menu.items.active.bg.color": theme.ORANGE,
        "menu.title.bg.color": background,
        "menu.title.text.color": ink,
        "menu.separator.color": line,
        "window.*.handle.bg.color": panel,
        "window.*.grip.bg.color": line,
    }
    return "\n".join(f"{key}: {values[key]}" if (key := row.partition(":")[0]) in values else row
                     for row in base.splitlines()) + "\n"


def composition(settings):
    return """backend = "xrender";
vsync = false;
unredir-if-possible = true;
corner-radius = %d;
shadow = %s;
shadow-radius = 14;
shadow-offset-x = -14;
shadow-offset-y = -9;
shadow-opacity = %.2f;
rounded-corners-exclude = [
    "override_redirect", "window_type = 'desktop'", "window_type = 'dock'",
    "_NET_WM_STATE@:32a *= '_NET_WM_STATE_MAXIMIZED_VERT'"
];
shadow-exclude = [
    "override_redirect", "window_type = 'desktop'", "window_type = 'dock'",
    "_NET_WM_STATE@:32a *= '_NET_WM_STATE_MAXIMIZED_VERT'"
];
""" % (settings["radius"], "true" if settings["shadow"] else "false", settings["shadow"] / 100)


class WindowStyle:
    def __init__(self, folder):
        self.enabled = os.environ.get("ACE_WINDOW_CHROME") == "1"
        self.compositor = shutil.which("picom") if self.enabled else None
        self.settings_file = folder / "picom.conf"
        self.theme_file = Path.home() / ".themes/Ace Session/openbox-3/themerc"
        self.process = None
        self.current = None
        if self.compositor:
            atexit.register(self.stop)

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process = None

    def apply(self, settings, mode):
        if not self.enabled or self.current == (settings, mode):
            return
        old = self.current[0] if self.current else {}
        if self.current is None or mode != self.current[1] or any(
            old.get(key) != settings[key] for key in ("width", "colour")
        ):
            replace_file(self.theme_file, decoration(BASE_THEME.read_text(), settings, mode))
            configure_openbox()
            for bitmap in BASE_THEME.parent.glob("*.xbm"):
                replace_file(self.theme_file.with_name(bitmap.name), bitmap.read_text())
            subprocess.run(["openbox", "--reconfigure"], check=True, timeout=3)
        if self.compositor and (self.current is None or any(
            old.get(key) != settings[key] for key in ("radius", "shadow")
        )):
            replace_file(self.settings_file, composition(settings))
            self.stop()
            self.process = subprocess.Popen([self.compositor, "--config", str(self.settings_file)])
        self.current = settings.copy(), mode

    def alive(self):
        return self.process is not None and self.process.poll() is None
