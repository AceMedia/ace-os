"""Check the report tail never starts halfway through a private log field."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop.feedback import LOG_BYTES, log_tail, redact_game_log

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
print("Game-log boundaries and redaction passed.")
