"""live_link.py - let the MCP server drive the viewer window you already have open.

Viewer side   Tools > Allow live control (MCP)  ->  set_enabled(app, True)
Client side   request("run", text="add cube 2")  (used by mcp3d_server.py)

A TCP socket on 127.0.0.1 only, so nothing off this computer can reach it.  The port and a random
token are written to ~/.viewer3d_live.json (VIEWER3D_LIVE_FILE overrides) and every request must
carry the token.  One JSON line in, one JSON line out.  Socket threads never touch Tk: they queue
the request and the Tk thread carries it out between its own events, after any running animation.

Only the standard library is imported at module level (the MCP side imports this too).
"""
import filecmp
import hmac
import json
import os
import queue
import secrets
import shutil
import socket
import socketserver
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
MARKER = os.path.join(HERE, ".live_link_on")        # exists = the user left live control ticked
WORK = os.path.join(HERE, "mcp_work")
OUT = os.path.join(WORK, "out")
MAX_REQUEST = 4_000_000
POLL_MS = 80
NOT_ON = ("the viewer isn't accepting live control: start viewer3d.py (restart it if it was already "
          "running before this feature) and tick Tools > Allow live control (MCP)")


class LiveError(Exception):
    """The viewer could not be reached, or refused the request."""


def link_file():
    """Where the running viewer says how to reach it."""
    return os.environ.get("VIEWER3D_LIVE_FILE") or os.path.join(os.path.expanduser("~"), ".viewer3d_live.json")


# ================================================================ client side
def request(op, timeout=120.0, **args):
    """Ask the running viewer to do `op`.  Returns its result; raises LiveError."""
    try:
        with open(link_file(), encoding="utf-8") as fh:
            info = json.load(fh)
        sock = socket.create_connection(("127.0.0.1", int(info["port"])), timeout=5)
        token = info["token"]
    except (OSError, ValueError, KeyError, TypeError):
        raise LiveError(NOT_ON)
    try:
        with sock:
            sock.settimeout(timeout + 30)
            msg = dict(args, op=op, token=token, timeout=timeout)
            sock.sendall(json.dumps(msg).encode("utf-8") + b"\n")
            with sock.makefile("rb") as fh:
                line = fh.readline()
        reply = json.loads(line)
    except (OSError, ValueError) as exc:
        raise LiveError(f"no answer from the viewer ({exc})")
    if not reply.get("ok"):
        raise LiveError(reply.get("error", "failed"))
    return reply.get("result")


# ================================================================ server side
class _Job:
    def __init__(self, req):
        self.req = req
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.state = "waiting"          # waiting -> running, or dropped (the client gave up)
        self.reply = None


class _Handler(socketserver.StreamRequestHandler):
    timeout = 10                        # for reading the request line

    def handle(self):
        link = self.server.link
        try:
            req = json.loads(self.rfile.readline(MAX_REQUEST))
            token = str(req.get("token", ""))
            wait = min(max(float(req.get("timeout", 120)), 0.1), 600.0)
        except (OSError, ValueError, TypeError, AttributeError):
            return
        if not hmac.compare_digest(token.encode("utf-8"), link.token.encode("utf-8")):
            reply = {"ok": False, "error": "wrong token"}
        else:
            job = _Job(req)
            link.inbox.put(job)
            if not job.done.wait(wait):
                with job.lock:
                    if job.state == "waiting":
                        job.state = "dropped"
                if job.state == "dropped":
                    job.reply = {"ok": False, "error": "the viewer stayed busy - nothing was done"}
                else:
                    job.done.wait()
            reply = job.reply
        try:
            self.wfile.write(json.dumps(reply).encode("utf-8") + b"\n")
        except OSError:
            pass


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    block_on_close = False


class LiveLink:
    """The listening socket plus the Tk-thread poller of one viewer window."""

    def __init__(self, app):
        self.app = app
        self.token = secrets.token_hex(24)
        self.inbox = queue.SimpleQueue()
        self.waiting = []
        self.server = None
        self._after = None

    def start(self):
        self.server = _Server(("127.0.0.1", 0), _Handler)
        self.server.link = self
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        path = link_file()
        tmp = path + ".tmp"
        info = {"port": self.server.server_address[1], "token": self.token, "pid": os.getpid()}
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(info, fh)
        os.replace(tmp, path)
        self._after = self.app.root.after(POLL_MS, self._poll)

    def stop(self):
        server, self.server = self.server, None
        if server is None:
            return
        try:
            self.app.root.after_cancel(self._after)
        except Exception:                                          # noqa: BLE001 - window already gone
            pass
        server.shutdown()
        server.server_close()
        try:                                    # remove the file only if a newer viewer hasn't replaced it
            with open(link_file(), encoding="utf-8") as fh:
                ours = json.load(fh).get("token") == self.token
            if ours:
                os.remove(link_file())
        except (OSError, ValueError, AttributeError):
            pass
        self._drain()
        for job in self.waiting:
            job.reply = {"ok": False, "error": "live control was turned off"}
            job.done.set()
        self.waiting = []

    def _drain(self):
        while True:
            try:
                self.waiting.append(self.inbox.get_nowait())
            except queue.Empty:
                return

    def _poll(self):
        """On the Tk thread: carry out queued requests, unless an animation job is running."""
        try:
            self._drain()
            while self.waiting and not (self.app.job_running or self.app.jobs):
                job = self.waiting.pop(0)
                with job.lock:
                    if job.state == "dropped":
                        continue
                    job.state = "running"
                try:
                    job.reply = {"ok": True, "result": handle(self.app, job.req)}
                except Exception as exc:                           # noqa: BLE001 - always answer
                    traceback.print_exc()
                    job.reply = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
                job.done.set()
        finally:
            if self.server is not None:
                self._after = self.app.root.after(POLL_MS, self._poll)


def set_enabled(app, on):
    """The menu tick: start or stop listening, and remember the choice for next launch."""
    link = getattr(app, "_live", None)
    try:
        if on:
            if link is None:
                link = LiveLink(app)
                link.start()
                app._live = link
            with open(MARKER, "a", encoding="utf-8"):
                pass
            print("Live control ON: an MCP client on this computer can now change this scene "
                  "(Tools menu turns it off)")
        else:
            if link is not None:
                link.stop()
                app._live = None
            if os.path.exists(MARKER):
                os.remove(MARKER)
            print("Live control off")
    except OSError as exc:
        print(f"Live control: {exc}")
    app.v_live.set(app._live is not None)


# ================================================================ carrying requests out
def _commands(app):
    """commands3d bound to the RUNNING viewer module (it is __main__ there, and importing
    'viewer3d' again would load a second copy)."""
    mod = sys.modules[type(app).__module__]
    sys.modules.setdefault("viewer3d", mod)
    import commands3d
    commands3d.V, commands3d.Entry, commands3d.num = mod, mod.Entry, mod.num
    return commands3d


def _signature(entries):
    """Everything about the scene that a command can change."""
    return repr([(e.row(), e.mesh_src, e.mat, e.mat_scale, e.group, e.layer, e.transforms,
                  e.csg, e.hollow, e.twin) for e in entries])


def _open_studio(app):
    """The viewer's Turtle Studio window, opening it (with the autosaved design) if needed."""
    st = app.turtle_studio
    if st is not None and st.top.winfo_exists():
        return st
    import turtle_gui
    st = turtle_gui.TurtleStudioWindow(app, ask_restore=False)
    app.turtle_studio = st
    try:
        if st.autosave and os.path.getsize(st.autosave) > 0:
            os.makedirs(OUT, exist_ok=True)
            shutil.copyfile(st.autosave, os.path.join(OUT, "studio_autosave_backup.logo"))
            st.load_path(st.autosave, replace=True)
    except OSError:
        pass
    return st


def _session(app):
    """A commands3d.Session that works directly on the viewer's own scene."""
    C = _commands(app)
    V = C.V
    CmdError = C.CmdError

    class LiveSession(C.Session):
        Entry = V.Entry

        def __init__(self):                     # no super(): it would empty the scene
            self.app = app
            self.mesh_dir = V.MESH_DIR
            self._tt = None
            self.base = _signature(app.entries)
            self.dirty = False
            self.studio_win = None
            self.start_entries = list(app.entries)

        @property
        def entries(self):
            return self.app.entries

        @entries.setter
        def entries(self, value):
            self.app.entries = value

        # -- keeping the window in step
        def flush(self):
            """Save pending changes to the active scene file (one undo step)."""
            if _signature(self.entries) == self.base:
                return
            self.app._undo_open = False
            self.app.save()
            self.base = _signature(self.entries)
            self.dirty = True

        def finish(self):
            self.flush()
            if self.dirty:
                now = {id(e) for e in self.entries}
                if any(id(e) not in now for e in self.start_entries):
                    self.app._pick_order = []
                    sel = self.app.selected
                    if sel and sel[0] == "s" and id(sel[1]) not in now:
                        self.app.selected = None
                self.app.refresh()
            if self.studio_win is not None and self.studio_win.top.winfo_exists():
                self.studio_win.sync()

        def _rebuild(self, e):
            super()._rebuild(e)                 # raises on bad geometry
            if e.twin:
                self.app.rebuild(e)             # also builds the mirrored partner
            return e.obj

        def _dispatch(self, tok):
            """A line that fails leaves the scene as it was."""
            keys = ("name", "c1", "c2", "group", "csg", "hollow", "obj", "twin_obj")
            saved = [(e, {k: getattr(e, k) for k in keys}, [list(r) for r in e.transforms])
                     for e in self.entries]
            try:
                return super()._dispatch(tok)
            except Exception:
                for e, values, transforms in saved:
                    for k, v in values.items():
                        setattr(e, k, v)
                    e.transforms = transforms
                raise

        # -- scene files: the viewer's own meaning of "new" and "open"
        def _switch(self, path, entries, existing):
            self.app.entries = entries
            self.app.script_objs, self.app.events = [], []
            self.app.selected, self.app._pick_order = None, []
            self.app._switch_scene(path)
            if existing:
                self.app._load_scene_director()
                self.app.refresh()
                self.app.preview_refresh()
            else:
                self.app.refresh()
                self.app.save()
            self.base = _signature(entries)
            self.start_entries = list(entries)

        def new(self):
            self.flush()
            path = V.timestamped_scene()
            stem, n = os.path.splitext(path)[0], 2
            while os.path.exists(path):
                path, n = f"{stem}_{n}.csv", n + 1
            self._switch(path, [], False)
            return f"new empty scene {os.path.basename(path)} (the previous file is kept)"

        def open(self, path):
            path = self._in(path)
            if not os.path.isfile(path) or not path.lower().endswith(".csv"):
                raise CmdError(f"no such scene file: {path}")
            entries = V.load_scene(path)
            if not entries:
                raise CmdError(f"no objects in {path} - is it a scene file?")
            self.flush()
            for e in entries:
                self.app.rebuild(e)
            self._switch(path, entries, True)
            return f"opened {len(entries)} object(s); the viewer now works in {path}"

        # -- verbs that need the GUI's extra care
        def delete(self, name):
            msg = super().delete(name)
            for o in self.entries:
                if o.csg and o.csg[1] == name:
                    o.csg = None
            return msg

        def rename(self, old, new):
            msg = super().rename(old, new)
            for o in self.entries:
                if o.csg and o.csg[1] == old:
                    o.csg = (o.csg[0], new) + tuple(o.csg[2:])
            return msg

        # -- paths: relative = mcp_work/out; never overwrite the user's files elsewhere
        def _in(self, path):
            if os.path.isabs(path):
                return path
            for folder in (OUT, HERE, os.path.join(HERE, "turtle_lib")):
                if os.path.isfile(os.path.join(folder, path)):
                    return os.path.join(folder, path)
            return os.path.join(OUT, path)

        def _out(self, path, exts):
            full = os.path.abspath(path if os.path.isabs(path) else os.path.join(OUT, path))
            if os.path.splitext(full)[1].lower() not in exts:
                raise CmdError(f"file name must end in {' or '.join(exts)}")
            mine = os.path.normcase(full).startswith(os.path.normcase(WORK) + os.sep)
            if os.path.exists(full) and not mine:
                raise CmdError(f"live control won't overwrite a file outside mcp_work: {full} (use a new name)")
            os.makedirs(os.path.dirname(full), exist_ok=True)
            return full

        def save(self, path):
            return super().save(self._out(path, (".csv",)))

        def export(self, path, scale=1.0, only=None):
            return super().export(self._out(path, (".stl", ".stla", ".obj")), scale, only)

        def import_mesh(self, path, name=None, scale=1.0):
            return super().import_mesh(self._in(path), name, scale)

        def turtle(self, path):
            return super().turtle(self._in(path))

        # -- the turtle verbs drive the viewer's Turtle Studio window, so the drawing is seen
        @property
        def studio(self):
            self.studio_win = _open_studio(self.app)
            return self.studio_win.s

        def tt(self, text):
            turtle = self.studio
            self.studio_win.say("[live] > " + text.replace("\n", "\n         "), "cmd")
            out = str(self._tcall(turtle.run, text))
            self.studio_win.say("  " + out, "ok")
            self.studio_win.sync()
            return out

        def _backup_design(self):
            """Keep a copy of a design that is about to be thrown away."""
            turtle = self.studio
            if not turtle.history:
                return ""
            os.makedirs(OUT, exist_ok=True)
            path = os.path.join(OUT, f"studio_backup_{time.strftime('%Y%m%d-%H%M%S')}.logo")
            n = 2
            while os.path.exists(path):
                path, n = f"{path[:-5]}_{n}.logo", n + 1
            turtle.save(path)
            return f" (previous design saved to {path})"

        def tclear(self):
            note = self._backup_design()
            return super().tclear() + note

        def treset(self):
            note = self._backup_design()
            return super().treset() + note

        def tload(self, path, replace=True):
            path = self._in(path)
            if not os.path.isfile(path):
                raise CmdError(f"no such file: {path}")
            note = self._backup_design() if replace else ""
            try:
                return super().tload(path, replace) + note
            except CmdError as exc:
                raise CmdError(f"{exc}{note}")

        def tsave(self, path):
            return super().tsave(self._out(path, (".logo", ".txt")))

    return LiveSession()


def handle(app, req):
    """Carry out one request on the Tk thread and return a JSON-friendly result."""
    fn = _OPS.get(req.get("op"))
    if fn is None:
        raise LiveError(f"unknown request '{req.get('op')}'")
    return fn(app, req)


def _op_status(app, _req):
    studio = app.turtle_studio
    return {"scene": os.path.abspath(app.scene_path), "objects": len(app.entries),   # may be kept relative
            "mesh_dir": sys.modules[type(app).__module__].MESH_DIR,
            "studio_open": bool(studio is not None and studio.top.winfo_exists()),
            "undo": len(getattr(app, "undo_stack", [])), "redo": len(getattr(app, "redo_stack", []))}


def _op_list(app, _req):
    if not app.entries:
        return "scene is empty"
    V = sys.modules[type(app).__module__]
    rows = []
    for e in app.entries:
        box = "no bbox"                                            # only when it failed to build
        if e.obj is not None:
            lo, hi = V.bbox([e])                                   # the same box `measure` reports
            box = f"x[{lo[0]:.2f},{hi[0]:.2f}] y[{lo[1]:.2f},{hi[1]:.2f}] z[{lo[2]:.2f},{hi[2]:.2f}]"
        rows.append(f"{e.name}  [{e.kind}]  group={e.group or '-'}  color={e.c1 or '-'}  {box}")
    return "\n".join(rows)


def _op_run(app, req):
    text = str(req.get("text", ""))
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    print(f"[live] {len(lines)} line(s): " + "; ".join(lines[:4]) + (" ..." if len(lines) > 4 else ""))
    sess = _session(app)
    try:
        report = sess.run(text)
    finally:
        sess.finish()
    return str(report)


def _op_undo(app, req):
    redo = bool(req.get("redo"))
    word = "redo" if redo else "undo"
    done = 0
    for _ in range(max(1, min(int(req.get("steps", 1)), 200))):
        if not getattr(app, word + "_stack", []):
            break
        getattr(app, word)()
        done += 1
    return f"{word}: {done} step(s); {len(app.entries)} object(s) in the viewer"


def _op_append(app, req):
    """Add the objects of another scene file (the MCP server's own) to the viewer's scene."""
    sess = _session(app)
    V = sys.modules[type(app).__module__]
    new = V.load_scene(str(req["scene"]))
    if not new:
        return "nothing to add"
    src_dir = str(req.get("mesh_dir") or "")
    names = {e.name for e in app.entries}
    groups = {g for e in app.entries for g in V.gsegs(e)}

    def fresh(base, taken):
        name, k = base, 2
        while name in taken:
            name, k = f"{base}_{k}", k + 1
        taken.add(name)
        return name

    nmap = {e.name: fresh(e.name, names) for e in new}
    gmap = {g: fresh(g, groups) for g in dict.fromkeys(g for e in new for g in V.gsegs(e))}
    added, failed = [], []
    for e in new:
        if e.mesh_src:
            e.mesh_src = _copy_mesh(os.path.join(src_dir, os.path.basename(e.mesh_src)), sess.mesh_dir)
        e.name = nmap[e.name]
        e.group = "/".join(gmap.get(g, g) for g in V.gsegs(e))
        if e.csg:
            op, target, g = e.csg
            target = "@" + gmap.get(target[1:], target[1:]) if target.startswith("@") else nmap.get(target, target)
            e.csg = (op, target, gmap.get(g, g) if g else "")
        try:
            sess._rebuild(e)
        except Exception as exc:                                   # noqa: BLE001
            failed.append(f"{e.name} ({exc})")
            continue
        app.entries.append(e)
        added.append(e.name)
    sess.finish()
    print(f"[live] added {len(added)} object(s)")
    msg = f"added {len(added)} object(s) to the viewer: {', '.join(added)}"
    return msg + (f"; could not build: {', '.join(failed)}" if failed else "")


def _copy_mesh(src, dest_dir):
    """Copy a mesh sidecar into the viewer's folder, never over a different file.  Returns its name."""
    name = os.path.basename(src)
    if not os.path.isfile(src):
        return name
    os.makedirs(dest_dir, exist_ok=True)
    stem, ext = os.path.splitext(name)
    k = 2
    while True:
        dest = os.path.join(dest_dir, name)
        if not os.path.exists(dest):
            shutil.copyfile(src, dest)
            return name
        if filecmp.cmp(src, dest, shallow=False):
            return name
        name, k = f"{stem}_{k}{ext}", k + 1


_OPS = {"status": _op_status, "list": _op_list, "run": _op_run, "undo": _op_undo, "append": _op_append}
