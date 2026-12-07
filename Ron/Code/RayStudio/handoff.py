"""The link between the 3D viewer (the scene editor) and TkRay_Tracer (the render studio).

Both run as separate programs and talk through small files in handoff_state/ beside this module:
  send.json            the scene the viewer last sent
  <app>.alive          process id of a running "viewer" or "studio"
  <app>.raise          asks a running app to bring its window to the front
"""
import atexit
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(ROOT, "handoff_state")
SCRIPTS = {
    "viewer": os.path.join(ROOT, "3dViewerApp", "viewer3d.py"),
    "studio": os.path.join(ROOT, "RayTrace", "src", "TkRay_Tracer.py"),
}
FRESH_SECONDS = 60          # a send this recent is loaded by a studio that is only just starting
MARK = "// studio-size:"    # first line of a sent .pov: width height quality


def _path(name):
    return os.path.join(STATE_DIR, name)


def _write(name, text):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = _path(name + f".{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, _path(name))


def _read(name):
    try:
        with open(_path(name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _remove(name):
    try:
        os.remove(_path(name))
    except OSError:
        pass


# ---- which apps are running --------------------------------------------------------------------

def _pid_alive(pid):
    if pid <= 0:
        return False
    if os.name == "nt":                         # os.kill(pid, 0) would END the process on Windows
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259   # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def running(app):
    try:
        return _pid_alive(int(_read(app + ".alive")))
    except (TypeError, ValueError):
        return False


def announce(app):
    """Record that this process is the running `app` (forgotten again when it exits)."""
    _remove(app + ".raise")
    _write(app + ".alive", str(os.getpid()))

    def gone():
        if _read(app + ".alive") == str(os.getpid()):
            _remove(app + ".alive")
    atexit.register(gone)


def launch(app):
    script = SCRIPTS[app]
    proc = subprocess.Popen([sys.executable, script], cwd=os.path.dirname(script))
    _write(app + ".alive", str(proc.pid))       # so a second click does not start a second copy


def open_app(app):
    """Bring `app` to the front, starting it if needed. Returns True if it had to be started."""
    if running(app):
        _write(app + ".raise", str(time.time()))
        return False
    launch(app)
    return True


def take_raise(app):
    """True once after somebody asked this app to come to the front."""
    if _read(app + ".raise") is None:
        return False
    _remove(app + ".raise")
    return True


def raise_window(win):
    win.deiconify()
    win.lift()
    win.attributes("-topmost", True)
    win.after(200, lambda: win.attributes("-topmost", False))
    win.focus_force()


# ---- sending a scene ---------------------------------------------------------------------------

def size_line(width, height, quality):
    return f"{MARK} {int(width)} {int(height)} {quality}\n"


def render_size_args(pov_path):
    """POV-Ray options for a scene the viewer sent; [] for any other .pov file."""
    try:
        with open(pov_path, encoding="utf-8", errors="replace") as f:
            first = f.readline()
        if not first.startswith(MARK):
            return []
        width, height, quality = first[len(MARK):].split()
        args = [f"+W{int(width)}", f"+H{int(height)}"]
    except (OSError, ValueError):
        return []
    if quality == "final":
        args += ["+A0.2", "+AM2", "+R3"]
    return args


def publish(pov_path):
    """Viewer side: offer this .pov to the studio."""
    _write("send.json", json.dumps({"pov": os.path.abspath(pov_path), "stamp": time.time_ns()}))


def last_send():
    try:
        data = json.loads(_read("send.json"))
        return {"pov": str(data["pov"]), "stamp": int(data["stamp"])}
    except (TypeError, ValueError, KeyError):
        return None


def starting_stamp():
    """Studio start-up: sends up to this stamp count as already seen."""
    send = last_send()
    if send is None or time.time_ns() - send["stamp"] < FRESH_SECONDS * 1_000_000_000:
        return 0
    return send["stamp"]
