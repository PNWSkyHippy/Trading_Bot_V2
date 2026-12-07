# be101-flask-timed.py
#
# BE101 follow-on: your @Timed idea, meet Flask's @app.route.
# You already have a @Timed decorator in local_fubctions.py that times a
# function. This file shows what happens when you stack that kind of
# decorator with Flask's route decorator -- and why the order matters.
#
# HOW TO RUN (Windows PowerShell, in the folder with this file):
#     pip install flask
#     python .\be101-flask-timed.py
# Then open http://127.0.0.1:5000/ and refresh it a few times, and watch
# the PowerShell window: each visit prints a [TIMED] line with how long
# the route took. Stop it with Ctrl+C.
#
# THE TWO DECORATORS, SIDE BY SIDE:
# - @timed WRAPS the function: it returns a new function that times the
#   call and then returns the result. The function you call is the wrapper.
# - @app.route REGISTERS the function: it records it in Flask's table and
#   hands the same function back unchanged. Nothing is wrapped.
#
# ORDER MATTERS -- read the decorators bottom-up, because that is the
# order Python applies them:
#
#     @app.route("/")      <- applied SECOND: registers whatever is below it
#     @timed               <- applied FIRST: wraps home() in a timer
#     def home(): ...
#
# That order works: Flask registers the timed wrapper, so every request
# goes through the timer. Flip them and it silently breaks:
#
#     @timed               <- applied SECOND: wraps the registered function,
#     @app.route("/")      <- applied FIRST: registers the plain home()
#     def home(): ...
#
# Flask's table still points at the plain home(), and the timed wrapper
# is never called -- no error, no timing lines, just silence. Same @
# syntax, two different jobs, and the stack order decides which one wins.
#
# WHY functools.wraps IS IN HERE:
# Flask names each route after the function's __name__. Without wraps,
# every timed function would be called "wrapper", and Flask would refuse
# to register the second one: "View function mapping is overwriting an
# existing endpoint function". wraps copies __name__ (and the docstring)
# from the original onto the wrapper, so each route keeps its own name.
# If your own @Timed does not use wraps yet, this is the one line to add.

import time
from datetime import datetime
from functools import wraps

from flask import Flask, jsonify, render_template_string

app = Flask(__name__)

VISITS = {"home": 0}


def timed(func):
    """Time one call and print how long it took. Your @Timed, in miniature."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed_ms = (time.perf_counter() - start) * 1000
        print(f"[TIMED] {func.__name__} took {elapsed_ms:.2f} ms")
        return result
    return wrapper


@app.route("/")
@timed
def home():
    """Dynamic home page, now timed. Refresh it and watch the console."""
    VISITS["home"] += 1
    now = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
    return render_template_string(
        """
        <h1>Hello from Flask, timed</h1>
        <p>This page was built by a Python function, not read from a file.</p>
        <p>Server time: {{ now }}</p>
        <p>This page has been visited {{ count }} time(s) since the server started.</p>
        <p>Each visit prints a <code>[TIMED]</code> line in the PowerShell window.</p>
        <ul>
          <li><a href="/api/status">/api/status</a> -- also timed, try it</li>
          <li><a href="/api/time">/api/time</a> -- not timed, for comparison</li>
        </ul>
        """,
        now=now,
        count=VISITS["home"],
    )


@app.route("/api/status")
@timed
def api_status():
    """JSON endpoint, timed the same way."""
    return jsonify({"ok": True, "app": "be101-flask-timed", "visits": VISITS["home"]})


@app.route("/api/time")
def api_time():
    """JSON endpoint, deliberately NOT timed -- compare the console output."""
    return jsonify({"now": datetime.now().isoformat(timespec="seconds")})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
