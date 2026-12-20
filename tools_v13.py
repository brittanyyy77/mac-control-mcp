import subprocess, os, base64, tempfile, json, re, time
from tools import has_cliclick, run_cliclick, validate_coord, validate_text, osa

Q = chr(34)

def get_retina_scale():
    try:
        r = subprocess.run(["system_profiler", "SPDisplaysDataType"], capture_output=True, text=True, timeout=10)
        for line in r.stdout.splitlines():
            if "Retina" in line:
                return 2
        return 1
    except Exception:
        return 1

RETINA_SCALE = get_retina_scale()

def scale_coord(x, y):
    if x is not None: x = int(x) // RETINA_SCALE
    if y is not None: y = int(y) // RETINA_SCALE
    return x, y

def type_chinese(text):
    """Type Chinese text via clipboard paste. Works with any input method."""
    text, err = validate_text(text)
    if err: return err
    try:
        p = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
        p.communicate(text.encode("utf-8"), timeout=5)
        if p.returncode != 0: return "Failed to write clipboard"
    except Exception as e:
        return "Clipboard error: {}".format(e)
    time.sleep(0.15)
    _, stderr, rc = osa("tell application " + Q + "System Events" + Q + " to keystroke " + Q + "v" + Q + " using {command down}")
    if rc != 0: return "Failed to paste: {}".format(stderr)
    return "Typed {} chars (via clipboard)".format(len(text))

def click_scaled(x, y, button="left"):
    """Click at screenshot pixel coordinates, auto-scaled for Retina displays.
    Pass the x,y you see in the screenshot image, this function divides by Retina scale."""
    x, err = validate_coord(x, "x")
    if err: return err
    y, err = validate_coord(y, "y")
    if err: return err
    lx, ly = scale_coord(x, y)
    if not has_cliclick(): return "Error: cliclick not installed"
    act = {"left": "c", "right": "rc", "double": "dc"}.get(button, "c")
    ok, err = run_cliclick(["{}:{},{}".format(act, lx, ly)])
    if not ok: return "Click failed: {}".format(err)
    return "Clicked pixel({},{}) logical({},{}) scale={}".format(x, y, lx, ly, RETINA_SCALE)

def move_scaled(x, y):
    """Move mouse to screenshot pixel coordinates, auto-scaled for Retina."""
    x, err = validate_coord(x, "x")
    if err: return err
    y, err = validate_coord(y, "y")
    if err: return err
    lx, ly = scale_coord(x, y)
    if not has_cliclick(): return "Error: cliclick not installed"
    ok, err = run_cliclick(["m:{},{}".format(lx, ly)])
    if not ok: return "Move failed: {}".format(err)
    return "Moved to pixel({},{}) logical({},{}) scale={}".format(x, y, lx, ly, RETINA_SCALE)

def drag_scaled(x1, y1, x2, y2):
    """Drag from one screenshot pixel coordinate to another, auto-scaled for Retina."""
    for name, v in [("x1",x1),("y1",y1),("x2",x2),("y2",y2)]:
        _, err = validate_coord(v, name)
        if err: return err
    lx1, ly1 = scale_coord(x1, y1)
    lx2, ly2 = scale_coord(x2, y2)
    if not has_cliclick(): return "Drag requires cliclick"
    ok, err = run_cliclick(["dd:{},{}".format(lx1, ly1), "du:{},{}".format(lx2, ly2)])
    if not ok: return "Drag failed: {}".format(err)
    return "Dragged pixel({},{}) to pixel({},{})".format(x1, y1, x2, y2)
