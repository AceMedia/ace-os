#!/usr/bin/python3
import json
import os
import pwd
import socket
import struct
import subprocess
import sys

with socket.socket(fileno=os.dup(0)) as peer:
    _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != pwd.getpwnam("ace").pw_uid:
        sys.exit(1)
try:
    action, source, destination = json.loads(sys.stdin.buffer.readline(4096))
    if action == "devices":
        command = ["lsblk", "-Jpo", "PATH,SIZE,TYPE,FSTYPE,LABEL,RO,MOUNTPOINTS"]
    else:
        if action not in ("browse", "backup", "verify", "check"):
            raise ValueError("Unknown action")
        command = ["/opt/ace-os/quick_tools.py", action]
        if action in ("browse", "backup", "check"):
            command.extend(["--source", source])
        if action in ("backup", "verify"):
            command.extend(["--destination", destination])
    result = subprocess.run(command, capture_output=True, text=True)
    print(json.dumps([result.returncode == 0, result.stdout or result.stderr]))
except (ValueError, TypeError, OSError) as error:
    print(json.dumps([False, str(error)]))
