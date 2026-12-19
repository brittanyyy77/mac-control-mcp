import os, subprocess, time
from tools import osa, has_cliclick, cmd_ok, SHELL_TIMEOUT, SHELL_MAX_OUT

Q = chr(34)

def keyboard_key(key):
    km = {"return":"return","enter":"return","tab":"tab","escape":"escape","space":"space","delete":"delete","up":"up arrow","down":"down arrow","left":"left arrow","right":"right arrow"}
    ckm = {"return":"kp:return","tab":"kp:tab","escape":"kp:escape","space":"kp:space","delete":"kp:delete","up arrow":"kp:arrow-up","down arrow":"kp:arrow-down","left arrow":"kp:arrow-left","right arrow":"kp:arrow-right"}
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
        mk = km.get(ak.lower(), ak)
        if len(mk) == 1:
            osa("tell application " + Q + "System Events" + Q + " to keystroke " + Q + mk + Q + " using {" + ms + "}")
        else:
            osa("tell application " + Q + "System Events" + Q + " to key code " + mk + " using {" + ms + "}")
    else:
        mk = km.get(key.lower(), key)
        if has_cliclick():
            subprocess.run(["cliclick", ckm.get(mk, "kp:{}".format(mk))], timeout=5)
        else:
            if len(mk) == 1:
                osa("tell application " + Q + "System Events" + Q + " to keystroke " + Q + mk + Q)
    return "Key: {}".format(key)

def scroll(direction="down", amount=3):
    if has_cliclick():
        sign = "+" if direction == "up" else "-"
        for _ in range(abs(amount)):
            subprocess.run(["cliclick", "sc:{}".format(sign)], timeout=5)
            time.sleep(0.05)
    return "Scrolled {} by {}".format(direction, amount)

def open_app(name):
    subprocess.run(["open", "-a", name], timeout=10)
    return "Opened {}".format(name)

def open_url(url):
    subprocess.run(["open", url], timeout=10)
    return "Opened {}".format(url)

def clip_read():
    return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5).stdout

def clip_write(text):
    p = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
    p.communicate(text.encode())
    return "Clipboard set: {}".format(text[:50])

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
    out, _ = osa(s)
    return out if out else "No windows"

def activate_app(name):
    osa("tell application " + Q + name + Q + " to activate")
    return "Activated {}".format(name)

def get_frontmost():
    out, _ = osa("tell application " + Q + "System Events" + Q + " to get name of first application process whose frontmost is true")
    return out if out else "Unknown"

def screen_size():
    r = subprocess.run(["system_profiler", "SPDisplaysDataType"], capture_output=True, text=True, timeout=10)
    for line in r.stdout.splitlines():
        if "Resolution" in line: return line.strip()
    return "Unknown"

def drag(x1, y1, x2, y2):
    if has_cliclick():
        subprocess.run(["cliclick", "dd:{},{}".format(x1, y1), "du:{},{}".format(x2, y2)], timeout=10)
        return "Dragged ({},{}) to ({},{})".format(x1, y1, x2, y2)
    return "Drag requires cliclick"

def run_command(command):
    ok, reason = cmd_ok(command)
    if not ok: return "Blocked: {}".format(reason)
    try:
        r = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=SHELL_TIMEOUT, cwd=os.path.expanduser("~"))
        out = r.stdout[:SHELL_MAX_OUT]
        if r.stderr: out += chr(10) + "STDERR: " + r.stderr[:10000]
        return out if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Timed out after {}s".format(SHELL_TIMEOUT)
    except Exception as e:
        return "Error: {}".format(e)
