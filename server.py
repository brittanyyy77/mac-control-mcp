#!/usr/bin/env python3
"""Mac Control MCP Server v1.1 (P0+P1 security rewrite)
16 tools with permission levels, input validation, real status reporting.
"""
import base64, hmac, json, os, subprocess, tempfile, time, logging
from datetime import datetime
from flask import Flask, request, jsonify
from tools import screenshot, mouse_move, mouse_click, keyboard_type
from tools_extra import (
    keyboard_key, scroll, open_app, open_url, clip_read, clip_write,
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
PERMISSION = os.environ.get("MAC_CONTROL_PERMISSION", "admin").strip().lower()
if not TOKEN:
    print("Error: MAC_CONTROL_TOKEN must be set in .env")
    exit(1)
if PERMISSION not in ("read", "write", "admin"):
    print("Warning: invalid permission level, defaulting to read")
    PERMISSION = "read"

logging.basicConfig(
    filename=os.path.join(os.path.dirname(__file__), "mac-control.log"),
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

app = Flask(__name__)

TOOL_PERMISSIONS = {
    "screenshot": "read", "get_windows": "read", "get_frontmost": "read",
    "screen_size": "read", "clipboard_read": "read",
    "mouse_move": "write", "mouse_click": "write", "keyboard_type": "write",
    "keyboard_key": "write", "scroll": "write", "open_app": "write",
    "open_url": "write", "clipboard_write": "write", "activate_app": "write",
    "drag": "write",
    "run_command": "admin"
}
PERM_ORDER = {"read": 0, "write": 1, "admin": 2}

def check_perm(tool_name):
    needed = TOOL_PERMISSIONS.get(tool_name, "admin")
    return PERM_ORDER.get(PERMISSION, 0) >= PERM_ORDER.get(needed, 2)

TOOLS = [
    {"name": "screenshot", "description": "Take a screenshot of the entire screen", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "mouse_move", "description": "Move mouse to x,y", "inputSchema": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"]}},
    {"name": "mouse_click", "description": "Click mouse (left/right/double)", "inputSchema": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}, "button": {"type": "string", "enum": ["left", "right", "double"]}, "clicks": {"type": "integer"}}}},
    {"name": "keyboard_type", "description": "Type text", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "keyboard_key", "description": "Press a key or combo (cmd+c, return, tab)", "inputSchema": {"type": "object", "properties": {"key": {"type": "string"}}, "required": ["key"]}},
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
    {"name": "run_command", "description": "Run a whitelisted shell command (array mode, no shell injection)", "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}
]

def ok_text(rid, text):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": str(text)}]}}

def ok_image(rid, data):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "image", "data": data["data"], "mimeType": data["mimeType"]}]}}

def err_text(rid, text):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": str(text)}], "isError": True}}

def process(d):
    m = d.get("method", "")
    rid = d.get("id")
    p = d.get("params", {})
    if m == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "mac-control-mcp", "version": "1.1.0"}}}
    if m == "notifications/initialized":
        return None
    if m == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if m == "tools/call":
        n = p.get("name", "")
        args = p.get("arguments", {})
        if not check_perm(n):
            logging.warning("Permission denied: %s (level=%s)", n, PERMISSION)
            return err_text(rid, "Permission denied: {} requires {} level".format(n, TOOL_PERMISSIONS.get(n, "admin")))
        t0 = time.time()
        try:
            if n == "screenshot":
                img = screenshot()
                if "error" in img:
                    logging.error("screenshot: %s", img["error"])
                    return err_text(rid, img["error"])
                logging.info("screenshot: ok (%.1fs)", time.time()-t0)
                return ok_image(rid, img)
            elif n == "mouse_move": r = mouse_move(args.get("x"), args.get("y"))
            elif n == "mouse_click": r = mouse_click(args.get("x"), args.get("y"), args.get("button", "left"), args.get("clicks", 1))
            elif n == "keyboard_type": r = keyboard_type(args.get("text"))
            elif n == "keyboard_key": r = keyboard_key(args.get("key"))
            elif n == "scroll": r = scroll(args.get("direction", "down"), args.get("amount", 3))
            elif n == "open_app": r = open_app(args.get("name"))
            elif n == "open_url": r = open_url(args.get("url"))
            elif n == "clipboard_read": r = clip_read()
            elif n == "clipboard_write": r = clip_write(args.get("text"))
            elif n == "get_windows": r = get_windows()
            elif n == "activate_app": r = activate_app(args.get("name"))
            elif n == "get_frontmost": r = get_frontmost()
            elif n == "screen_size": r = screen_size()
            elif n == "drag": r = drag(args.get("x1"), args.get("y1"), args.get("x2"), args.get("y2"))
            elif n == "run_command": r = run_command(args.get("command"), PERMISSION)
            else:
                return err_text(rid, "Unknown tool: {}".format(n))
            logging.info("%s: %s (%.1fs)", n, str(r)[:100], time.time()-t0)
            return ok_text(rid, r)
        except Exception as e:
            logging.error("%s: exception %s", n, e)
            return err_text(rid, str(e))
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Unknown method: {}".format(m)}}

@app.route("/mcp", methods=["POST"])
def mcp_endpoint():
    a = request.headers.get("Authorization", "")
    if not hmac.compare_digest(a, "Bearer {}".format(TOKEN)):
        logging.warning("Unauthorized request from %s", request.remote_addr)
        return jsonify({"error": "unauthorized"}), 401
    d = request.get_json()
    if isinstance(d, list):
        results = [r for x in d for r in (process(x),) if r]
        return jsonify(results)
    r = process(d)
    return jsonify(r) if r else ("", 204)

@app.route("/health", methods=["GET"])
def health():
    deps = {"cliclick": subprocess.run(["which","cliclick"], capture_output=True).returncode == 0}
    return jsonify({"ok": True, "version": "1.1.0", "permission": PERMISSION, "dependencies": deps})

if __name__ == "__main__":
    deps = []
    if subprocess.run(["which","cliclick"], capture_output=True).returncode == 0:
        deps.append("cliclick")
    print("Mac Control MCP v1.1 on {}:{}".format(HOST, PORT))
    print("  Permission level: {}".format(PERMISSION))
    print("  Dependencies: {}".format(", ".join(deps) if deps else "none (install cliclick for mouse/keyboard)"))
    print("  Log: mac-control.log")
    print("  MCP: http://{}:{}/mcp".format(HOST, PORT))
    print("  Tools: {}".format(len(TOOLS)))
    app.run(host=HOST, port=PORT)
