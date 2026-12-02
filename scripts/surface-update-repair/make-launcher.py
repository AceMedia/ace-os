"""Embed an already signed GUI repair ZIP in a single freedesktop launcher."""
import base64
from pathlib import Path
import sys

archive, signature, output = map(Path, sys.argv[1:])
stub = """import base64,pathlib,subprocess,sys,tempfile,zipfile
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp)
    archive=folder/'repair.zip'
    sig=folder/'repair.sig'
    archive.write_bytes(base64.b64decode('PAYLOAD_BASE64',validate=True))
    sig.write_bytes(base64.b64decode('SIGNATURE_BASE64',validate=True))
    verified=subprocess.run(['/usr/bin/gpgv','--keyring','/usr/share/keyrings/ace-os-archive.gpg',str(sig),str(archive)])
    if verified.returncode:
        subprocess.run(['/usr/bin/zenity','--error','--text=Ace could not verify the repair signature.'])
        sys.exit(1)
    with zipfile.ZipFile(archive) as z:
        for name in ('repair.py','store_backend.py','store_backend.sig'):
            (folder/name).write_bytes(z.read(name))
    sys.exit(subprocess.call(['/usr/bin/python3','-I',str(folder/'repair.py')]))
"""
# The outer command contains no shell expansion. The archive key is supplied
# by the original installation. Both the launcher and password UI run as user.
stub = stub.replace("PAYLOAD_BASE64", base64.b64encode(archive.read_bytes()).decode())
stub = stub.replace("SIGNATURE_BASE64", base64.b64encode(signature.read_bytes()).decode())
encoded = base64.b64encode(stub.encode()).decode()
desktop = [
    "[Desktop Entry]", "Type=Application", "Name=Repair Ace Updates",
    "Comment=Repair the local service used by Check Ace channel",
    "Icon=system-software-update", "Terminal=false", "Categories=System;",
    f'Exec=/usr/bin/python3 -I -c "import base64;exec(base64.b64decode(\'{encoded}\'))"',
]
output.write_text("\n".join(desktop)+"\n", encoding="utf-8")
