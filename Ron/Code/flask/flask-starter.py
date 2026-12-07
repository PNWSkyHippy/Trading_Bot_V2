# be101-flask-starter.py
#
# BE101 warm-up: your first Flask app, ready to run before class starts
# Monday, December 7, 2026. BE101 is Web Fundamentals -- history of the web,
# static vs dynamic apps, core web technologies, and the structure of the
# internet -- with hands-on Flask apps. This file is the hands-on part,
# kept at BE101 level: routes, dynamic pages, and JSON. No database, no
# auth, no REST framework yet -- that is BE102-BE104.
#
# HOW TO RUN (Windows PowerShell, in the folder with this file):
#     pip install flask
#     python .\be101-flask-starter.py
# Then open http://127.0.0.1:5000/ in a browser.
# Stop it with Ctrl+C. Nothing is installed globally except Flask itself.
#
# THE MENTAL MODEL (C/C++ analogy, since that is your background):
# A web server is a program that sits in a loop reading requests off a
# socket -- like a switchboard operator. Flask's @app.route lines are a
# dispatch table: URL pattern in, function out, the same idea as a table
# of function pointers keyed by a string, or a switch statement on the
# request path. The function builds the response and returns it, and
# Flask sends it back down the socket. "Static" means the file is served
# as-is, like reading a file off disk. "Dynamic" means a function builds
# the page fresh for each request, like printf with variables filled in.
# The browser is the client, Flask is the server, HTTP is the agreed
# language between them: a request line, headers, and an optional body.

from datetime import datetime

from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)

# A tiny bit of in-memory state, so you can see a dynamic page change.
# This lives only while the server runs -- restart it and the count
# resets. That is the whole point: dynamic content is computed per
# request, not read from a file.
VISITS = {"home": 0}


@app.route("/")
def home():
    """The home page: dynamic HTML built fresh on every request."""
    VISITS["home"] += 1
    now = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
    return render_template_string(
        """
        <h1>Hello from Flask</h1>
        <p>This page was built by a Python function, not read from a file.
           That is what "dynamic" means.</p>
        <p>Server time: {{ now }}</p>
        <p>This page has been visited {{ count }} time(s) since the server started.</p>
        <ul>
          <li><a href="/hello/Ron">/hello/Ron</a> -- a route with a variable in it</li>
          <li><a href="/api/status">/api/status</a> -- the same server answering in JSON</li>
          <li><a href="/api/time">/api/time</a> -- JSON with the current time</li>
        </ul>
        """,
        now=now,
        count=VISITS["home"],
    )


@app.route("/hello/<name>")
def hello(name):
    """A route with a variable part: /hello/Ron, /hello/World, anything.

    Flask takes the <name> piece out of the URL and passes it to this
    function as an argument. One function, unlimited pages -- that is why
    dynamic apps beat a folder full of static files.
    """
    return f"<h1>Hello, {name}!</h1><p>This page did not exist as a file. " \
           f"Flask built it from the name in the URL.</p>"


@app.route("/api/status")
def api_status():
    """A JSON endpoint: the shape every API you build in BE102 will use.

    jsonify() turns a Python dict into a JSON response with the right
    Content-Type header, so a browser, a React front end (FE102), or
    another program can all read it the same way.
    """
    return jsonify({"ok": True, "app": "be101-flask-starter", "visits": VISITS["home"]})


@app.route("/api/time")
def api_time():
    """JSON with a value computed at request time -- dynamic data, not a file."""
    return jsonify({"now": datetime.now().isoformat(timespec="seconds")})


@app.route("/api/echo", methods=["POST"])
def api_echo():
    """POST endpoint: read JSON the client sent, send JSON back.

    Try it from PowerShell:
        Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/echo `
            -ContentType 'application/json' -Body '{"message": "hi from PowerShell"}'
    GET asks for something; POST sends something. That distinction is the
    seed of REST, which BE102 builds on: GET/POST/PUT/DELETE as verbs,
    URLs as nouns.
    """
    data = request.get_json(silent=True) or {}
    return jsonify({"you_sent": data, "received_at": datetime.now().isoformat(timespec="seconds")})


if __name__ == "__main__":
    # debug=True reloads the server when you save the file, and shows a
    # useful error page in the browser. Use it while learning; turn it
    # off for anything real.
    app.run(host="127.0.0.1", port=5000, debug=True)
