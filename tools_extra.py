"""Mac Control MCP v1.2 - Extra Tools
Keyboard key, scroll, open app/url, clipboard, windows, drag, shell command.
All tools validate inputs, check return codes, report real status.
"""
import os, re, shlex, subprocess, time
from tools import (
    osa, has_cliclick, run_cliclick, validate_coord, validate_text,
    sanitize_app_name, validate_key, MAX_COORD, MAX_TEXT_LEN, MAX_APP_NAME,
    MAX_URL_LEN, MAX_CLIP_SIZE, MAX_SCROLL, VALID_KEYS, VALID_MODS,
    ALLOWED_CMDS_READ, ALLOWED_CMDS_WRITE, ALLOWED_CMDS_ADMIN,
    BLOCKED_ARGS, REMOVED_CMDS, SHELL_TIMEOUT, SHELL_MAX_OUT, SHELL_DANGEROUS
)

Q = chr(34)
KM = {"return":"return","enter":"return","tab":"tab","escape":"escape","space":"space","delete":"delete","up":"up arrow","down":"down arrow","left":"left arrow","right":"right arrow"}
CKM = {"return":"kp:return","tab":"kp:tab","escape":"kp:escape","space":"kp:space","delete":"kp:delete","up arrow":"kp:arrow-up","down arrow":"kp:arrow-down","left arrow":"kp:arrow-left","right arrow":"kp:arrow-right"}

def keyboard_key(key):
    key, err = validate_key(key)
    if err: return err
    if "+" in key:
        parts = key.split("+")
        mods = []
        ak = parts[-1].strip()
        for m in parts[:-1]:
            ml = m.strip().lower()
            if ml in ("cmd","command"): mods.append("command down")
            elif ml in ("ctrl","control"): mods.append("control down")
            elif ml in ("alt","option"): mods.append("option down")
            elif ml == "shift": mods.append("shift down")
        ms = ", ".join(mods)
        mk = KM.get(ak.lower(), ak)
        if len(mk) == 1:
            _, stderr, rc = osa("tell application " + Q + "System Events" + Q + " to keystroke " + Q + mk + Q + " using {" + ms + "}")
        else:
            _, stderr, rc = osa("tell application " + Q + "System Events" + Q + " to key code " + mk + " using {" + ms + "}")
        if rc != 0: return "Failed: {}".format(stderr)
    else:
        mk = KM.get(key.lower(), key)
        if has_cliclick():
            cc = CKM.get(mk, "kp:{}".format(mk))
            ok, err = run_cliclick([cc])
            if not ok: return "Failed: {}".format(err)
        else:
            if len(mk) == 1:
                _, stderr, rc = osa("tell application " + Q + "System Events" + Q + " to keystroke " + Q + mk + Q)
                if rc != 0: return "Failed: {}".format(stderr)
    return "Key: {}".format(key)

def scroll(direction="down", amount=3):
    if direction not in ("up", "down"): return "direction must be up or down"
    try: amount = int(amount)
    except (TypeError, ValueError): return "amount must be integer"
    if amount < 1 or amount > MAX_SCROLL: return "amount out of range 1-{}".format(MAX_SCROLL)
    if not has_cliclick(): return "Error: cliclick not installed"
    sign = "+" if direction == "up" else "-"
    for _ in range(amount):
        ok, err = run_cliclick(["sc:{}".format(sign)])
        if not ok: return "Scroll failed: {}".format(err)
        time.sleep(0.05)
    return "Scrolled {} by {}".format(direction, amount)

def open_app(name):
    name, err = sanitize_app_name(name)
    if err: return err
    try:
        r = subprocess.run(["open", "-a", name], capture_output=True, text=True, timeout=10)
        if r.returncode != 0: return "Failed to open {}: {}".format(name, r.stderr.strip())
        return "Opened {}".format(name)
    except subprocess.TimeoutExpired:
        return "Timed out opening {}".format(name)

def open_url(url):
    if not url or len(url) > MAX_URL_LEN: return "Invalid URL"
    if not url.startswith(("http://", "https://")): return "URL must start with http:// or https://"
    try:
        r = subprocess.run(["open", url], capture_output=True, text=True, timeout=10)
        if r.returncode != 0: return "Failed to open URL: {}".format(r.stderr.strip())
        return "Opened URL"
    except subprocess.TimeoutExpired:
        return "Timed out opening URL"

def clip_read():
    try:
        r = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5)
        if r.returncode != 0: return "Failed to read clipboard"
        content = r.stdout[:MAX_CLIP_SIZE]
        return content if content else "(empty clipboard)"
    except Exception as e:
        return "Error: {}".format(e)

def clip_write(text):
    text, err = validate_text(text, MAX_CLIP_SIZE, "clipboard text")
    if err: return err
    try:
        p = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
        p.communicate(text.encode(), timeout=5)
        if p.returncode != 0: return "Failed to write clipboard"
        return "Clipboard set ({} chars)".format(len(text))
    except subprocess.TimeoutExpired:
        try: p.kill()
        except Exception: pass
        return "Clipboard write timed out"
    except Exception as e:
        return "Error: {}".format(e)

def get_windows():
    s = "set o to " + Q + Q + chr(10)
    s += "tell application " + Q + "System Events" + Q + chr(10)
    s += "repeat with p in (every process whose visible is true)" + chr(10)
    s += "set pn to name of p" + chr(10)
    s += "try" + chr(10)
    s += "repeat with w in (every window of p)" + chr(10)
    s += "set o to o & pn & " + Q + " | " + Q + " & (name of w) & linefeed" + chr(10)
    s += "end repeat" + chr(10)
    s += "end try" + chr(10)
    s += "end repeat" + chr(10)
    s += "end tell" + chr(10)
    s += "return o"
    out, stderr, rc = osa(s)
    if rc != 0: return "Failed: {}".format(stderr)
    return out if out else "No windows"

def activate_app(name):
    name, err = sanitize_app_name(name)
    if err: return err
    _, stderr, rc = osa("tell application " + Q + name + Q + " to activate")
    if rc != 0: return "Failed to activate {}: {}".format(name, stderr)
    return "Activated {}".format(name)

def get_frontmost():
    out, stderr, rc = osa("tell application " + Q + "System Events" + Q + " to get name of first application process whose frontmost is true")
    if rc != 0: return "Failed: {}".format(stderr)
    return out if out else "Unknown"

def screen_size():
    try:
        r = subprocess.run(["system_profiler", "SPDisplaysDataType"], capture_output=True, text=True, timeout=10)
        for line in r.stdout.splitlines():
            if "Resolution" in line: return line.strip()
        return "Resolution not found"
    except Exception as e:
        return "Error: {}".format(e)

def drag(x1, y1, x2, y2):
    for name, v in [("x1",x1),("y1",y1),("x2",x2),("y2",y2)]:
        _, err = validate_coord(v, name)
        if err: return err
    if not has_cliclick(): return "Drag requires cliclick"
    ok, err = run_cliclick(["dd:{},{}".format(x1, y1), "du:{},{}".format(x2, y2)])
    if not ok: return "Drag failed: {}".format(err)
    return "Dragged ({},{}) to ({},{})".format(x1, y1, x2, y2)

def cmd_check(command, permission_level="read"):
    if not command or not command.strip():
        return False, "Empty command"
    for d in SHELL_DANGEROUS:
        if d in command:
            return False, "Blocked: shell operator in command"
    try:
        parts = shlex.split(command)
    except ValueError as e:
        return False, "Invalid command syntax: {}".format(e)
    if not parts:
        return False, "Empty command"
    cmd = os.path.basename(parts[0])
    if cmd in REMOVED_CMDS:
        return False, "{} is not allowed (can execute arbitrary code)".format(cmd)
    all_allowed = ALLOWED_CMDS_READ | ALLOWED_CMDS_WRITE | ALLOWED_CMDS_ADMIN
    if cmd not in all_allowed:
        return False, "Command not allowed: {}".format(cmd)
    if cmd in ALLOWED_CMDS_ADMIN and permission_level != "admin":
        return False, "{} requires admin permission".format(cmd)
    if cmd in ALLOWED_CMDS_WRITE and permission_level == "read":
        return False, "{} requires write permission".format(cmd)
    blocked = BLOCKED_ARGS.get(cmd, set())
    for arg in parts[1:]:
        if arg in blocked:
            return False, "Blocked argument for {}: {}".format(cmd, arg)
        if arg.startswith("-") and any(arg.startswith(b) for b in blocked):
            return False, "Blocked argument for {}: {}".format(cmd, arg)
    return True, parts

def run_command(command, permission_level="read"):
    ok, result = cmd_check(command, permission_level)
    if not ok: return result
    parts = result
    try:
        r = subprocess.run(parts, capture_output=True, text=True, timeout=SHELL_TIMEOUT, cwd=os.path.expanduser("~"))
        out = r.stdout[:SHELL_MAX_OUT]
        if r.stderr: out += chr(10) + "STDERR: " + r.stderr[:10000]
        if r.returncode != 0: out += chr(10) + "Exit code: {}".format(r.returncode)
        return out if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Timed out after {}s".format(SHELL_TIMEOUT)
    except Exception as e:
        return "Error: {}".format(e)
