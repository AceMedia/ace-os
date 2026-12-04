import json
from pathlib import Path
import platform
import subprocess
import sys

server = Path(__file__).resolve().parents[1] / "ace_mcp.py"


def message(method, request_id=None, **params):
    request = {"jsonrpc": "2.0", "method": method}
    if request_id is not None:
        request["id"] = request_id
    if params:
        request["params"] = params
    return json.dumps(request)


requests = [
    message("tools/list", 0),
    message("initialize", 1, protocolVersion="2025-06-18"),
    message("notifications/initialized"),
    message("tools/list", 2),
    message("tools/call", 3, name="ace_system_info", arguments={}),
    message("tools/call", 4, name="ace_system_info", arguments={"command": "id"}),
    message("ping", 5),
    "invalid json",
]
completed = subprocess.run(
    [sys.executable, str(server)], input="\n".join(requests) + "\n",
    text=True, capture_output=True, check=True, timeout=8,
)
responses = [json.loads(line) for line in completed.stdout.splitlines()]
assert [reply["id"] for reply in responses] == [0, 1, 2, 3, 4, 5, None]
assert responses[0]["error"]["code"] == -32002
assert responses[1]["result"]["protocolVersion"] == "2025-06-18"
assert [tool["name"] for tool in responses[2]["result"]["tools"]] == ["ace_system_info"]
result = responses[3]["result"]
info = result["structuredContent"]
assert set(info) == {"base", "architecture", "kernel", "edition", "desktopVersion"}
assert info["architecture"] == platform.machine()
assert info == json.loads(result["content"][0]["text"])
assert responses[4]["error"]["code"] == -32602
assert responses[5]["result"] == {}
assert responses[6]["error"]["code"] == -32700
assert completed.stderr == ""
print("MCP stdio test passed")
