"""Check the early edition picker and its hand-off to graphical setup."""
from pathlib import Path
import subprocess
import sys
import tempfile

repo = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repo / "prototype"))
from install_profiles import netboot_profile

source = (repo / "scripts/netboot/ace-netboot").read_text()
start = source.index("choose_edition()")
end = source.index("fetch_release()", start)
with tempfile.TemporaryDirectory() as directory:
    handoff = Path(directory) / "install-profile"
    chooser = 'say() { echo "$*"; }; ask() { IFS= read -r reply; };' + chr(10)
    program = chooser + source[start:end] + 'choose_edition && printf "%s\\n" "$edition" >"$1"'
    assert netboot_profile(handoff) == "full"
    assert netboot_profile(handoff, default=None) is None
    for keys, expected in (("1\n", "full"), ("\n2\n", "light"), ("invalid\n3\n", "console")):
        subprocess.run(["sh", "-c", program, "picker", str(handoff)],
                       input=keys, text=True, check=True, capture_output=True)
        assert netboot_profile(handoff) == expected
    handoff.unlink()
    result = subprocess.run(["sh", "-c", program, "picker", str(handoff)],
                            input="q\n", text=True, capture_output=True)
    assert result.returncode == 1 and not handoff.exists()
    handoff.write_text("bad profile")
    assert netboot_profile(handoff) == "full"
    assert netboot_profile(handoff, default=None) is None
