#!/usr/bin/env python3
"""Test the installed player with synthetic audio and two disposable Pulse sinks."""
import importlib.util
from pathlib import Path
import struct
import tempfile
import wave

from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtMultimedia import QMediaDevices
from PyQt6.QtWidgets import QApplication, QMainWindow

root = Path("/opt/ace-os/media")
import sys
sys.path.insert(0, str(root))
spec = importlib.util.spec_from_file_location("ace_media", root / "ace-media.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)

app = QApplication(["Ace Media playback check"])
window = QMainWindow()
window.theme = "dark"
body = launcher.media.build(window)
window.setCentralWidget(body)
output = body.player.audioOutput()
launcher.audio_menu(window, output)
menu = window.menuBar().actions()[0].menu()
outputs = [device for device in QMediaDevices.audioOutputs()
           if device.description().startswith("Ace QA ")]
assert len(outputs) == 2, [device.description() for device in outputs]
actions = {action.text(): action for action in menu.actions()}
positions = []
switched = []


def observe(position):
    positions.append(position)
    if position >= 350 and not switched:
        actions[outputs[1].description()].trigger()
        switched.append(output.device().id() == outputs[1].id())
    if position >= 1100:
        app.quit()


with tempfile.TemporaryDirectory() as scratch:
    sample = Path(scratch) / "tone.wav"
    with wave.open(str(sample), "wb") as audio:
        audio.setparams((1, 2, 16_000, 0, "NONE", "not compressed"))
        audio.writeframes(struct.pack("<2h", 750, -750) * 16_000)
    actions[outputs[0].description()].trigger()
    assert output.device().id() == outputs[0].id()
    body.player.positionChanged.connect(observe)
    body.player.setSource(QUrl.fromLocalFile(str(sample)))
    body.player.play()
    QTimer.singleShot(7000, app.quit)
    app.exec()
    body.stop()
    assert switched == [True] and max(positions, default=0) >= 1100, body.player.errorString()

print("The installed player decoded a WAV and advanced after switching Pulse outputs.")
