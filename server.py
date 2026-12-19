#!/usr/bin/env python3
"""Mac Control MCP Server v1.0
Full macOS computer control via MCP protocol.
Tools: screenshot, mouse, keyboard, scroll, open app/url, clipboard, windows, drag, shell.
Deps: Flask + macOS system tools. Optional: brew install cliclick
"""
import base64, hmac, json, os, subprocess, tempfile, time
from flask import Flask, request, jsonify
from tools import (
    screenshot, mouse_move, mouse_click, keyboard_type, keyboard_key,
    scroll, open_app, open_url, clip_read, clip_write,
    get_windows, activate_app, get_frontmost, screen_size, drag, run_command
)

def load_env():
    p = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(p):
        with open(p) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

load_env()
TOKEN = os.environ.get("MAC_CONTROL_TOKEN", "").strip()
HOST = os.environ.get("MAC_CONTROL_HOST", "127.0.0.1")
PORT = int(os.environ.get("MAC_CONTROL_PORT", "18780"))
if not TOKEN:
    print("Error: MAC_CONTROL_TOKEN must be set in .env")
    exit(1)

app = Flask(__name__)

TOOLS = [
    {"name": "screenshot", "description": "Take a screenshot of the entire screen", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "mouse_move", "description": "Move mouse to x,y", "inputSchema": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"]}},
    {"name": "mouse_click", "description": "Click mouse (left/right/double)", "inputSchema": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}, "button": {"type": "string", "enum": ["left", "right", "double"]}, "clicks": {"type": "integer"}}}},
    {"name": "keyboard_type", "description": "Type text", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "keyboard_key", "description": "Press a key or combo (e.g. cmd+c, return, tab)", "inputSchema": {"type": "object", "properties": {"key": {"type": "string"}}, "required": ["key"]}},
    {"name": "scroll", "description": "Scroll up or down", "inputSchema": {"type": "object", "properties": {"direction": {"type": "string", "enum": ["up", "down"]}, "amount": {"type": "integer"}}}},
    {"name": "open_app", "description": "Open an application by name", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "open_url", "description": "Open a URL in default browser", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "clipboard_read", "description": "Read clipboard contents", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "clipboard_write", "description": "Write text to clipboard", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "get_windows", "description": "List all visible windows", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "activate_app", "description": "Bring an app to front", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "get_frontmost", "description": "Get the frontmost application name", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "screen_size", "description": "Get screen resolution", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "drag", "description": "Drag from (x1,y1) to (x2,y2)", "inputSchema": {"type": "object", "properties": {"x1": {"type": "integer"}, "y1": {"type": "integer"}, "x2": {"type": "integer"}, "y2": {"type": "integer"}}, "required": ["x1", "y1", "x2", "y2"]}},
    {"name": "run_command", "description": "Run a whitelisted shell command", "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}
]

def ok_text(rid, text):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}]}}

def ok_image(rid, data):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "image", "data": data["data"], "mimeType": data["mimeType"]}]}}

def err_text(rid, text):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}], "isError": True}}

def process(d):
    m = d.get("method", "")
    rid = d.get("id")
    p = d.get("params", {})
    if m == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "mac-control-mcp", "version": "1.0.0"}}}
    if m == "notifications/initialized":
        return None
    if m == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if m == "tools/call":
        n = p.get("name", "")
        args = p.get("arguments", {})
        try:
            if n == "screenshot":
                img = screenshot()
                return ok_image(rid, img)
            elif n == "mouse_move":
                return ok_text(rid, mouse_move(args["x"], args["y"]))
            elif n == "mouse_click":
                return ok_text(rid, mouse_click(args.get("x"), args.get("y"), args.get("button", "left"), args.get("clicks", 1)))
            elif n == "keyboard_type":
                return ok_text(rid, keyboard_type(args["text"]))
            elif n == "keyboard_key":
                return ok_text(rid, keyboard_key(args["key"]))
            elif n == "scroll":
                return ok_text(rid, scroll(args.get("direction", "down"), args.get("amount", 3)))
            elif n == "open_app":
                return ok_text(rid, open_app(args["name"]))
            elif n == "open_url":
                return ok_text(rid, open_url(args["url"]))
            elif n == "clipboard_read":
                return ok_text(rid, clip_read())
            elif n == "clipboard_write":
                return ok_text(rid, clip_write(args["text"]))
            elif n == "get_windows":
                return ok_text(rid, get_windows())
            elif n == "activate_app":
                return ok_text(rid, activate_app(args["name"]))
            elif n == "get_frontmost":
                return ok_text(rid, get_frontmost())
            elif n == "screen_size":
                return ok_text(rid, screen_size())
            elif n == "drag":
                return ok_text(rid, drag(args["x1"], args["y1"], args["x2"], args["y2"]))
            elif n == "run_command":
                return ok_text(rid, run_command(args["command"]))
            else:
                return err_text(rid, f"Unknown tool: {n}")
        except Exception as e:
            return err_text(rid, str(e))
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown method: {m}"}}

@app.route("/mcp", methods=["POST"])
def mcp():
    auth = request.headers.get("Authorization", "")
    if not hmac.compare_digest(auth, f"Bearer {TOKEN}"):
        return jsonify({"error": "unauthorized"}), 401
    d = request.get_json()
    if isinstance(d, list):
        results = [r for x in d for r in (process(x),) if r]
        return jsonify(results)
    r = process(d)
    return jsonify(r) if r else ("", 204)

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"ok": True, "version": "1.0.0"})

if __name__ == "__main__":
    print(f"Mac Control MCP v1.0 on {HOST}:{PORT}")
    print(f"  MCP endpoint: http://{HOST}:{PORT}/mcp")
    print(f"  Tools: {len(TOOLS)}")
    app.run(host=HOST, port=PORT)
