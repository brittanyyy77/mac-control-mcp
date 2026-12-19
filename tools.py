"""Mac Control MCP - Core Tools (P0+P1 security rewrite)
Screenshot, mouse, click, keyboard type.
All tools validate inputs, check return codes, report real status.
"""
import base64, json, os, re, subprocess, tempfile, time

MAX_COORD = 10000
MAX_TEXT_LEN = 5000
MAX_APP_NAME = 100
MAX_URL_LEN = 2000
MAX_CLIP_SIZE = 100000
MAX_SCROLL = 50
MAX_CLICKS = 5

ALLOWED_CMDS_READ = ["ls","cat","head","tail","pwd","whoami","date","echo","find","grep","wc","du","df","which","file","hostname","uptime","top","ps"]
ALLOWED_CMDS_WRITE = ["mkdir","cp","mv","touch","chmod","open"]
ALLOWED_CMDS_ADMIN = ["python3","pip3","node","npm","git","brew","curl","pm2"]
SHELL_TIMEOUT = 30
SHELL_MAX_OUT = 1048576
SHELL_DANGEROUS = [";","|","&&","||","$(","`",">","<",">>","<<"]

def validate_coord(v, name="coord"):
    if v is None: return None, None
    try:
        v = int(v)
    except (TypeError, ValueError):
        return None, "{} must be integer".format(name)
    if v < 0 or v > MAX_COORD:
        return None, "{} out of range 0-{}".format(name, MAX_COORD)
    return v, None

def validate_text(t, max_len=MAX_TEXT_LEN, name="text"):
    if t is None: return None, "{} is required".format(name)
    t = str(t)
    if len(t) > max_len: return None, "{} too long (max {})".format(name, max_len)
    return t, None

def sanitize_app_name(name):
    if not name or len(name) > MAX_APP_NAME:
        return None, "Invalid app name"
    if not re.match(r"^[a-zA-Z0-9 _.\-()]+$", name):
        return None, "App name contains invalid characters"
    return name, None

def osa(script):
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
        return r.stdout.strip(), r.stderr.strip(), r.returncode
    except subprocess.TimeoutExpired:
        return "", "AppleScript timed out", -1
    except Exception as e:
        return "", str(e), -1

def has_cliclick():
    return subprocess.run(["which", "cliclick"], capture_output=True).returncode == 0

def run_cliclick(args):
    try:
        r = subprocess.run(["cliclick"] + args, capture_output=True, text=True, timeout=5)
        return r.returncode == 0, r.stderr.strip()
    except subprocess.TimeoutExpired:
        return False, "cliclick timed out"
    except Exception as e:
        return False, str(e)

def screenshot():
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        path = f.name
    try:
        r = subprocess.run(["screencapture", "-x", path], capture_output=True, timeout=10)
        if r.returncode != 0:
            return {"error": "screencapture failed: exit code {}".format(r.returncode)}
        if not os.path.exists(path) or os.path.getsize(path) < 100:
            return {"error": "Screenshot file missing or empty"}
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return {"type": "image", "data": b64, "mimeType": "image/png"}
    except subprocess.TimeoutExpired:
        return {"error": "screencapture timed out"}
    except Exception as e:
        return {"error": str(e)}
    finally:
        if os.path.exists(path): os.unlink(path)

def mouse_move(x, y):
    x, err = validate_coord(x, "x")
    if err: return err
    y, err = validate_coord(y, "y")
    if err: return err
    if not has_cliclick():
        return "Error: cliclick not installed (brew install cliclick)"
    ok, err = run_cliclick(["m:{},{}".format(x, y)])
    if not ok: return "Failed to move mouse: {}".format(err)
    return "Moved to ({},{})".format(x, y)

def mouse_click(x=None, y=None, button="left", clicks=1):
    if x is not None:
        x, err = validate_coord(x, "x")
        if err: return err
    if y is not None:
        y, err = validate_coord(y, "y")
        if err: return err
    if button not in ("left", "right", "double"):
        return "Invalid button: must be left, right, or double"
    try:
        clicks = int(clicks)
    except (TypeError, ValueError):
        return "clicks must be integer"
    if clicks < 1 or clicks > MAX_CLICKS:
        return "clicks out of range 1-{}".format(MAX_CLICKS)
    if not has_cliclick():
        return "Error: cliclick not installed (brew install cliclick)"
    if x is not None and y is not None:
        ok, err = run_cliclick(["m:{},{}".format(x, y)])
        if not ok: return "Failed to move: {}".format(err)
        time.sleep(0.1)
    act = {"left": "c", "right": "rc", "double": "dc"}.get(button, "c")
    if clicks == 2: act = "dc"
    pos = "{},{}".format(x, y) if x is not None else "."
    ok, err = run_cliclick(["{}:{}".format(act, pos)])
    if not ok: return "Failed to click: {}".format(err)
    p = " at ({},{})".format(x, y) if x is not None else ""
    return "{} click{}".format(button, p)

def keyboard_type(text):
    text, err = validate_text(text)
    if err: return err
    if not has_cliclick():
        Q = chr(34)
        safe = text.replace(chr(92), chr(92)+chr(92)).replace(Q, chr(92)+Q)
        _, stderr, rc = osa("tell application " + Q + "System Events" + Q + " to keystroke " + Q + safe + Q)
        if rc != 0: return "Failed to type: {}".format(stderr)
        return "Typed: {}".format(text[:50])
    ok, err = run_cliclick(["t:{}".format(text)])
    if not ok: return "Failed to type: {}".format(err)
    return "Typed: {}".format(text[:50])
