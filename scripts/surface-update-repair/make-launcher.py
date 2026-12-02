"""Embed an already signed GUI repair ZIP in a single freedesktop launcher."""
import base64
from pathlib import Path
import sys

archive, signature, output = map(Path, sys.argv[1:])
stub = """import base64,configparser,pathlib,subprocess,sys,tempfile,urllib.parse,zipfile
url=urllib.parse.urlparse(sys.argv[1])
launcher=pathlib.Path(urllib.parse.unquote(url.path) if url.scheme=='file' else sys.argv[1])
cfg=configparser.ConfigParser(interpolation=None)
cfg.read(launcher,encoding='utf-8')
entry=cfg['Desktop Entry']
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp)
    archive=folder/'repair.zip'
    sig=folder/'repair.sig'
    archive.write_bytes(base64.b64decode(entry['X-Ace-Payload'],validate=True))
    sig.write_bytes(base64.b64decode(entry['X-Ace-Signature'],validate=True))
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
encoded = base64.b64encode(stub.encode()).decode()
desktop = [
    "[Desktop Entry]", "Type=Application", "Name=Repair Ace Updates",
    "Comment=Repair the local service used by Check Ace channel",
    "Icon=system-software-update", "Terminal=false", "Categories=System;",
    f"""Exec=/usr/bin/python3 -I -c "import base64;exec(base64.b64decode('{encoded}'))" %k""",
    "X-Ace-Payload=" + base64.b64encode(archive.read_bytes()).decode(),
    "X-Ace-Signature=" + base64.b64encode(signature.read_bytes()).decode(),
]
output.write_text("\n".join(desktop)+"\n", encoding="utf-8")
