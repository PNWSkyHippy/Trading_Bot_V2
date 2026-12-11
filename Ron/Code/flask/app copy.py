from flask import Flask, render_template, request

app = Flask(__name__)

@app.get("/")
def home():
    return render_template("home.html", name=None, error=None)

@app.post("/greet")
def greet():
    name = request.form.get("name", "").strip()
    if not name:
        return render_template(
            "home.html", name=None, error="Please enter your name."
        ), 400
    if len(name) > 80:
        return render_template(
            "home.html", name=None, error="Use 80 characters or fewer."
        ), 400
    return render_template("home.html", name=name, error=None)

@app.get("/api/info")
def info():
    return {"course": "Flask", "ready": True}

@app.errorhandler(404)
def not_found(error):
    return "<h1>Page not found</h1><p>Try the home page.</p>", 404