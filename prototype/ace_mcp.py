#!/usr/bin/env python3
"""Expose basic local Ace system information through MCP over stdio."""
import json
from pathlib import Path
import platform
import sys

PROTOCOL = "2025-06-18"
TOOL = {
    "name": "ace_system_info",
    "description": "Read the operating system, kernel, architecture and Ace edition.",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}


def label(path):
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""


def system_info():
    desktop = Path(__file__).resolve().parent / "desktop/desktop-version"
    edition = label(Path("/etc/ace-os/install-profile"))
    try:
        base = platform.freedesktop_os_release().get("PRETTY_NAME", platform.system())
    except OSError:
        base = platform.system()
    return {
        "base": base,
        "architecture": platform.machine(),
        "kernel": platform.release(),
        "edition": {"full": "Ace Full", "light": "Ace Lite", "console": "Command line"}.get(edition, "Unknown"),
        "desktopVersion": label(desktop) or "Unknown",
    }


def serve(source, target):
    protocol_ready = False

    def answer(request_id, **message):
        target.write(json.dumps({"jsonrpc": "2.0", "id": request_id, **message}) + "\n")
        target.flush()

    def error(request_id, code, message):
        answer(request_id, error={"code": code, "message": message})

    for line in source:
        try:
            message = json.loads(line)
        except (ValueError, UnicodeError):
            error(None, -32700, "Parse error")
            continue
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            error(None, -32600, "Invalid request")
            continue
        method = message["method"]
        request_id = message.get("id")
        if "id" not in message:
            continue
        if type(request_id) not in (str, int):
            error(None, -32600, "Invalid request ID")
            continue
        params = message.get("params", {})
        if not isinstance(params, dict):
            error(request_id, -32602, "Invalid params")
        elif method == "initialize":
            if not isinstance(params.get("protocolVersion"), str):
                error(request_id, -32602, "Supply an MCP protocol version")
                continue
            protocol_ready = True
            answer(request_id, result={
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "Ace OS system information", "version": "0.1.0"},
            })
        elif method == "ping":
            answer(request_id, result={})
        elif not protocol_ready:
            error(request_id, -32002, "Initialize MCP first")
        elif method == "tools/list":
            answer(request_id, result={"tools": [TOOL]})
        elif method == "tools/call":
            if params.get("name") != TOOL["name"] or params.get("arguments", {}) != {}:
                error(request_id, -32602, "Unknown tool or invalid arguments")
                continue
            info = system_info()
            answer(request_id, result={
                "content": [{"type": "text", "text": json.dumps(info)}],
                "structuredContent": info,
            })
        else:
            error(request_id, -32601, "Method not found")


if __name__ == "__main__":
    serve(sys.stdin.buffer, sys.stdout)
