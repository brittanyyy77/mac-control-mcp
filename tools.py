import base64, json, os, subprocess, tempfile, time

ALLOWED_CMDS = [
    "ls","cat","head","tail","pwd","whoami","date","echo","find","grep",
    "wc","du","df","which","file","mkdir","cp","mv","touch","chmod",
    "open","python3","pip3","node","npm","git","brew","curl","pm2",
    "top","ps","hostname","uptime"
]
BLOCKED = ["rm -rf", "sudo", "mkfs", "dd if=", "> /dev/", "chmod 777"]
SHELL_TIMEOUT = 30
SHELL_MAX_OUT = 1048576

def cmd_ok(c):
    for b in BLOCKED:
        if b in c: return False, b
    w = os.path.basename(c.strip().split()[0]) if c.strip() else ""
    return (True, "") if w in ALLOWED_CMDS else (False, w)

def osa(script):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
    return r.stdout.strip(), r.stderr.strip()

def has_cliclick():
    return subprocess.run(["which", "cliclick"], capture_output=True).returncode == 0

def screenshot():
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        path = f.name
    try:
        subprocess.run(["screencapture", "-x", path], timeout=10)
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return {"type": "image", "data": b64, "mimeType": "image/png"}
    finally:
        if os.path.exists(path): os.unlink(path)

def mouse_move(x, y):
    if has_cliclick():
        subprocess.run(["cliclick", "m:{},{}".format(x, y)], timeout=5)
    return "Moved to ({},{})".format(x, y)

def mouse_click(x=None, y=None, button="left", clicks=1):
    if x is not None and y is not None:
        mouse_move(x, y)
        time.sleep(0.1)
    act = {"left": "c", "right": "rc", "double": "dc"}.get(button, "c")
    if clicks == 2: act = "dc"
    if has_cliclick():
        pos = "{},{}".format(x, y) if x is not None else "."
        subprocess.run(["cliclick", "{}:{}".format(act, pos)], timeout=5)
    p = " at ({},{})".format(x, y) if x is not None else ""
    return "{} click{}".format(button, p)

def keyboard_type(text):
    if has_cliclick():
        subprocess.run(["cliclick", "t:{}".format(text)], timeout=10)
    else:
        safe = text.replace(chr(34), chr(39))
        osa("tell application " + chr(34) + "System Events" + chr(34) + " to keystroke " + chr(34) + safe + chr(34))
    return "Typed: {}".format(text[:50])
