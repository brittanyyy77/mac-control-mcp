#!/usr/bin/env python3
"""Mac Control MCP Server v1.4
22 tools with permission levels, input validation, real status reporting.
v1.4: Added screenshot_grid (coordinate overlay) + find_text (OCR).
Default permission: read (least privilege).
"""
import base64, hmac, json, os, subprocess, tempfile, time, logging
from datetime import datetime
from flask import Flask, request, jsonify
from tools import screenshot, mouse_move, mouse_click, keyboard_type
from tools_extra import (
    keyboard_key, scroll, open_app, open_url, clip_read, clip_write,
    get_windows, activate_app, get_frontmost, screen_size, drag, run_command
)
from tools_v13 import type_chinese, click_scaled, move_scaled, drag_scaled
from tools_v14 import screenshot_grid, find_text

MAX_REQUEST_SIZE = 1048576
ALLOWED_ORIGINS = {"http://127.0.0.1", "http://localhost"}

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
PERMISSION = os.environ.get("MAC_CONTROL_PERMISSION", "read").strip().lower()
if not TOKEN:
    print("Error: MAC_CONTROL_TOKEN must be set in .env")
    exit(1)
if PERMISSION not in ("read", "write", "admin"):
    print("Warning: invalid permission level, defaulting to read")
    PERMISSION = "read"

log_path = os.path.join(os.path.dirname(__file__), "mac-control.log")
logging.basicConfig(
    filename=log_path, level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_SIZE

TOOL_PERMISSIONS = {
    "screenshot": "read", "get_windows": "read", "get_frontmost": "read",
    "screen_size": "read", "clipboard_read": "read",
    "screenshot_grid": "read", "find_text": "read",
    "mouse_move": "write", "mouse_click": "write", "keyboard_type": "write",
    "keyboard_key": "write", "scroll": "write", "open_app": "write",
    "open_url": "write", "clipboard_write": "write", "activate_app": "write",
    "drag": "write", "run_command": "admin",
    "type_chinese": "write", "click_scaled": "write",
    "move_scaled": "write", "drag_scaled": "write"
}
PERM_ORDER = {"read": 0, "write": 1, "admin": 2}

def check_perm(tool_name):
    needed = TOOL_PERMISSIONS.get(tool_name, "admin")
    return PERM_ORDER.get(PERMISSION, 0) >= PERM_ORDER.get(needed, 2)

def check_origin():
    origin = request.headers.get("Origin", "")
    if not origin: return True
    for allowed in ALLOWED_ORIGINS:
        if origin.startswith(allowed): return True
    return False

def check_auth():
    auth_header = request.headers.get("Authorization", "")
    if auth_header and hmac.compare_digest(auth_header, "Bearer {}".format(TOKEN)):
        return True
    query_token = request.args.get("token", "")
    if query_token and hmac.compare_digest(query_token, TOKEN):
        return True
    return False

def safe_log(tool, status, elapsed):
    logging.info("tool=%s status=%s elapsed=%.2fs", tool, status, elapsed)

TOOLS = [
    {"name": "screenshot", "description": "Take a screenshot of the entire screen", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "screenshot_grid", "description": "Take a screenshot with coordinate grid overlay. Red lines and labels every N pixels for precise coordinate reading.", "inputSchema": {"type": "object", "properties": {"spacing": {"type": "integer", "description": "Grid line spacing in pixels (default 200, range 50-500)"}}}},
    {"name": "find_text", "description": "Find text on screen using OCR. Returns pixel coordinates for use with click_scaled. Supports Chinese and English.", "inputSchema": {"type": "object", "properties": {"query": {"type": "string", "description": "Text to search for on screen"}}, "required": ["query"]}},
    {"name": "mouse_move", "description": "Move mouse to logical x,y", "inputSchema": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"]}},
    {"name": "mouse_click", "description": "Click mouse at logical coords (left/right/double)", "inputSchema": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}, "button": {"type": "string", "enum": ["left", "right", "double"]}, "clicks": {"type": "integer"}}}},
    {"name": "keyboard_type", "description": "Type ASCII text (English only)", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "type_chinese", "description": "Type Chinese/Unicode text via clipboard paste", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "click_scaled", "description": "Click at screenshot pixel coordinates, auto-scaled for Retina. Pass the x,y from screenshot image directly.", "inputSchema": {"type": "object", "properties": {"x": {"type": "integer", "description": "x pixel coordinate from screenshot"}, "y": {"type": "integer", "description": "y pixel coordinate from screenshot"}, "button": {"type": "string", "enum": ["left", "right", "double"]}}, "required": ["x", "y"]}},
    {"name": "move_scaled", "description": "Move mouse to screenshot pixel coordinates, auto-scaled for Retina", "inputSchema": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"]}},
    {"name": "drag_scaled", "description": "Drag between screenshot pixel coordinates, auto-scaled for Retina", "inputSchema": {"type": "object", "properties": {"x1": {"type": "integer"}, "y1": {"type": "integer"}, "x2": {"type": "integer"}, "y2": {"type": "integer"}}, "required": ["x1", "y1", "x2", "y2"]}},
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
    {"name": "drag", "description": "Drag using logical coords (x1,y1) to (x2,y2)", "inputSchema": {"type": "object", "properties": {"x1": {"type": "integer"}, "y1": {"type": "integer"}, "x2": {"type": "integer"}, "y2": {"type": "integer"}}, "required": ["x1", "y1", "x2", "y2"]}},
    {"name": "run_command", "description": "Run a whitelisted shell command (array mode, no shell injection)", "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}
]

def ok_text(rid, text):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": str(text)}]}}

def ok_image(rid, data):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "image", "data": data["data"], "mimeType": data["mimeType"]}]}}

def err_text(rid, text):
    return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": str(text)}], "isError": True}}

def jsonrpc_error(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}

def process(d):
    if not isinstance(d, dict):
        return jsonrpc_error(None, -32600, "Invalid request")
    m = d.get("method")
    rid = d.get("id")
    if not m:
        return jsonrpc_error(rid, -32600, "Missing method")
    p = d.get("params") or {}
    if not isinstance(p, dict):
        return jsonrpc_error(rid, -32602, "Invalid params")
    if m == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "mac-control-mcp", "version": "1.4.0"}}}
    if m == "notifications/initialized":
        return None
    if m == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if m == "tools/call":
        n = p.get("name", "")
        args = p.get("arguments") or {}
        if not isinstance(args, dict):
            return err_text(rid, "arguments must be object")
        if not check_perm(n):
            safe_log(n, "permission_denied", 0)
            return err_text(rid, "Permission denied: {} requires {} level".format(n, TOOL_PERMISSIONS.get(n, "admin")))
        t0 = time.time()
        try:
            if n == "screenshot":
                img = screenshot()
                elapsed = time.time() - t0
                if "error" in img:
                    safe_log(n, "error", elapsed)
                    return err_text(rid, img["error"])
                safe_log(n, "ok", elapsed)
                return ok_image(rid, img)
            elif n == "screenshot_grid":
                img = screenshot_grid(args.get("spacing", 200))
                elapsed = time.time() - t0
                if isinstance(img, dict) and "error" in img:
                    safe_log(n, "error", elapsed)
                    return err_text(rid, img["error"])
                safe_log(n, "ok", elapsed)
                return ok_image(rid, img)
            elif n == "find_text":
                r = find_text(args.get("query", ""))
                elapsed = time.time() - t0
                status = "ok" if not str(r).startswith(("Error", "Failed", "find_text error")) else "error"
                safe_log(n, status, elapsed)
                return ok_text(rid, r)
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
            elif n == "type_chinese": r = type_chinese(args.get("text"))
            elif n == "click_scaled": r = click_scaled(args.get("x"), args.get("y"), args.get("button", "left"))
            elif n == "move_scaled": r = move_scaled(args.get("x"), args.get("y"))
            elif n == "drag_scaled": r = drag_scaled(args.get("x1"), args.get("y1"), args.get("x2"), args.get("y2"))
            else:
                return err_text(rid, "Unknown tool: {}".format(n))
            elapsed = time.time() - t0
            status = "ok" if not str(r).startswith(("Error","Failed","Blocked","Invalid","Timed")) else "error"
            safe_log(n, status, elapsed)
            return ok_text(rid, r)
        except Exception as e:
            safe_log(n, "exception", time.time() - t0)
            return err_text(rid, "Internal error")
    return jsonrpc_error(rid, -32601, "Method not found: {}".format(m))

@app.route("/mcp", methods=["POST"])
def mcp_endpoint():
    if not check_origin():
        logging.warning("Blocked origin: %s", request.headers.get("Origin", ""))
        return jsonify({"error": "origin not allowed"}), 403
    if not check_auth():
        logging.warning("Unauthorized request")
        return jsonify({"error": "unauthorized"}), 401
    ct = request.content_type or ""
    if "json" not in ct.lower():
        return jsonify(jsonrpc_error(None, -32700, "Content-Type must be application/json")), 400
    try:
        d = request.get_json(force=False)
    except Exception:
        return jsonify(jsonrpc_error(None, -32700, "Parse error")), 400
    if d is None:
        return jsonify(jsonrpc_error(None, -32700, "Empty or invalid JSON")), 400
    if isinstance(d, list):
        results = [r for x in d for r in (process(x),) if r]
        return jsonify(results)
    r = process(d)
    return jsonify(r) if r else ("", 204)

@app.route("/health", methods=["GET"])
def health():
    cc = subprocess.run(["which","cliclick"], capture_output=True).returncode == 0
    return jsonify({"ok": True, "version": "1.4.0", "permission": PERMISSION, "cliclick": cc})

if __name__ == "__main__":
    cc = subprocess.run(["which","cliclick"], capture_output=True).returncode == 0
    from tools_v13 import RETINA_SCALE
    print("Mac Control MCP v1.4 on {}:{}".format(HOST, PORT))
    print("  Permission: {}".format(PERMISSION))
    print("  Retina scale: {}x".format(RETINA_SCALE))
    print("  cliclick: {}".format("yes" if cc else "no (brew install cliclick)"))
    print("  Log: {}".format(log_path))
    print("  MCP: http://{}:{}/mcp".format(HOST, PORT))
    print("  Tools: {}".format(len(TOOLS)))
    if HOST != "127.0.0.1":
        print("  WARNING: not bound to localhost")
    app.run(host=HOST, port=PORT)
