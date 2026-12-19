"""Mac Control MCP v1.2 - Core Tools
Screenshot, mouse, click, keyboard type.
All tools validate inputs, check return codes, report real status.
No sensitive content in return values used for logging.
"""
import base64, os, re, subprocess, tempfile, time

MAX_COORD = 10000
MAX_TEXT_LEN = 5000
MAX_APP_NAME = 100
MAX_URL_LEN = 2000
MAX_CLIP_SIZE = 100000
MAX_SCROLL = 50
MAX_CLICKS = 5
MAX_KEY_LEN = 30

VALID_KEYS = {
    "return","enter","tab","escape","space","delete",
    "up","down","left","right",
    "home","end","pageup","pagedown",
    "f1","f2","f3","f4","f5","f6","f7","f8","f9","f10","f11","f12"
}
VALID_MODS = {"cmd","command","ctrl","control","alt","option","shift"}

ALLOWED_CMDS_READ = {"ls","cat","head","tail","pwd","whoami","date","echo","grep","wc","du","df","which","file","hostname","uptime","ps"}
ALLOWED_CMDS_WRITE = {"mkdir","cp","mv","touch","open"}
ALLOWED_CMDS_ADMIN = {"git","brew","pip3","npm"}
BLOCKED_ARGS = {
    "find": {"-delete","-exec","-execdir","-ok","-okdir"},
    "git": {"config","remote","push","--exec"},
    "pip3": {"install","uninstall"},
    "npm": {"install","uninstall","run","exec","npx"},
    "brew": {"install","uninstall","remove","services"}
}
REMOVED_CMDS = {"python3","node","curl","pm2","top","find","chmod"}
SHELL_TIMEOUT = 30
SHELL_MAX_OUT = 1048576
SHELL_DANGEROUS = {";","|","&&","||","$(","`",">","<",">>","<<","\n"}

def validate_coord(v, name="coord"):
    if v is None: return None, "{} is required".format(name)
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
    if len(t) == 0: return None, "{} cannot be empty".format(name)
    return t, None

def sanitize_app_name(name):
    if not name or len(name) > MAX_APP_NAME:
        return None, "Invalid app name"
    if not re.match(r"^[a-zA-Z0-9 _.\-()]+$", name):
        return None, "App name contains invalid characters"
    return name, None

def validate_key(key):
    if not key or len(key) > MAX_KEY_LEN:
        return None, "Invalid key"
    if "+" in key:
        parts = key.split("+")
        for m in parts[:-1]:
            if m.strip().lower() not in VALID_MODS:
                return None, "Invalid modifier: {}".format(m.strip())
        ak = parts[-1].strip().lower()
        if len(ak) != 1 and ak not in VALID_KEYS:
            return None, "Invalid key: {}".format(ak)
    else:
        kl = key.lower()
        if len(kl) != 1 and kl not in VALID_KEYS:
            return None, "Invalid key: {}".format(key)
    return key, None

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
        try:
            if os.path.exists(path): os.unlink(path)
        except Exception:
            pass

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
        return "Error: cliclick not installed"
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
    if has_cliclick():
        ok, err = run_cliclick(["t:{}".format(text)])
        if not ok: return "Failed to type: {}".format(err)
    else:
        Q = chr(34)
        safe = text.replace(chr(92), chr(92)+chr(92)).replace(Q, chr(92)+Q)
        _, stderr, rc = osa("tell application " + Q + "System Events" + Q + " to keystroke " + Q + safe + Q)
        if rc != 0: return "Failed to type: {}".format(stderr)
    return "Typed {} chars".format(len(text))
