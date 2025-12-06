import json
import os

from flask import (
    Flask,
    abort,
    g,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)

# --- 設定 ---
DATA_FILE = "threads.json"
USERS_FILE = "users.json"
SECRET_KEY = "your_very_secret_key"  # 必ず複雑なキーに変更してください
app.secret_key = SECRET_KEY


# --- データ操作 ---
def load_json(filename):
    if os.path.exists(filename) and os.path.getsize(filename) > 0:
        with open(filename, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return {} if filename == USERS_FILE else []
    return {} if filename == USERS_FILE else []


def save_json(data, filename):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


load_threads = lambda: load_json(DATA_FILE)
save_threads = lambda data: save_json(data, DATA_FILE)
load_users = lambda: load_json(USERS_FILE)
save_users = lambda data: save_json(data, USERS_FILE)


# --- ユーザー認証 ---
def get_current_user():
    return session.get("username")


# Load translations
try:
    with open("src/lang/en.json", "r", encoding="utf-8") as f:
        en_text = json.load(f)
    with open("src/lang/ja.json", "r", encoding="utf-8") as f:
        ja_text = json.load(f)
    translations = {
        "en": en_text,
        "ja": ja_text,
    }
except FileNotFoundError:
    print(
        "Error: Language JSON files not found. Make sure 'src/lang/en.json' and 'src/lang/ja.json' exist."
    )
    translations = {"en": {}, "ja": {}}  # Provide empty dicts to prevent crashes

# Navigation data (from src/config/nav.ts)
nav = [
    {"name": "home", "path": "/"},
    {"name": "sites", "path": "/sites"},
    {"name": "apps", "path": "/apps"},
    {"name": "docs", "path": "/docs"},
    {"name": "policy", "path": "/policy"},
    {"name": "bot", "path": "/bot"},
    {"name": "forum", "path": "/forum"},
]


@app.before_request
def before_request():
    path_parts = request.path.strip("/").split("/")

    # Determine the language based on the first part of the path
    if path_parts and path_parts[0] in translations:
        g.lang = path_parts[0]
        g.lang_prefix = f"/{g.lang}"
        # If accessing root with /en or /ja, redirect to /en/ or /ja/ for consistency
        if len(path_parts) == 1 and request.path.endswith("/"):
            pass  # Already correctly formatted
        elif len(path_parts) == 1 and not request.path.endswith("/"):
            return redirect(f"/{g.lang}/")
    else:
        g.lang = "en"  # Default language
        g.lang_prefix = ""

    g.t = translations.get(g.lang, {})  # Get translations for current language
    g.nav = nav


@app.route("/")
def root_index():
    return redirect("/en")


# --- Forum HTML page display routes ---
@app.route("/forum")
def forum_index():
    return render_template("forum/index.html")


@app.route("/forum/board")
def forum_board():
    return render_template("forum/board.html")


@app.route("/forum/thread/<int:thread_id>")
def forum_view_thread(thread_id):
    return render_template("forum/thread.html", thread_id=thread_id, thread={})


# --- Forum API routes (JSON) ---
@app.route("/api/forum/threads")
def api_forum_threads():
    threads = load_threads()
    threads_with_ids = [dict(t, id=i) for i, t in enumerate(threads)]
    return jsonify(threads_with_ids)


@app.route("/api/forum/thread/<int:thread_id>")
def api_forum_view_thread(thread_id):
    threads = load_threads()
    if 0 <= thread_id < len(threads):
        return jsonify(threads[thread_id])
    return jsonify({"error": "Thread not found"}), 404


@app.route("/forum/new_thread", methods=["POST"])
def forum_new_thread():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Please login to post."}), 401

    title = request.form.get("title")
    comment = request.form.get("comment")

    if title and comment:
        threads = load_threads()
        new_thread_data = {
            "title": title,
            "comments": [{"name": user, "comment": comment}],
        }
        threads.append(new_thread_data)
        save_threads(threads)
        return jsonify({"success": True, "thread": new_thread_data}), 201
    return jsonify({"error": "Title and comment are required."}), 400


@app.route("/forum/new_comment/<int:thread_id>", methods=["POST"])
def forum_new_comment(thread_id):
    user = get_current_user()
    if not user:
        return jsonify({"error": "Please login to post."}), 401

    threads = load_threads()

    if 0 <= thread_id < len(threads):
        comment = request.form.get("comment")
        if comment:
            new_comment_data = {"name": user, "comment": comment}
            threads[thread_id]["comments"].append(new_comment_data)
            save_threads(threads)
            return jsonify({"success": True, "comment": new_comment_data}), 201
    return jsonify({"error": "Comment is required."}), 400


# --- Forum Login/Register/Logout ---
@app.route("/forum/register", methods=["GET", "POST"])
def forum_register():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        users = load_users()
        if username in users:
            return render_template(
                "forum/register.html", error="Username already exists."
            )
        if not username or not password:
            return render_template(
                "forum/register.html", error="Username and password are required."
            )
        users[username] = generate_password_hash(password)
        save_users(users)
        session["username"] = username
        return redirect(url_for("forum_board"))
    return render_template("forum/register.html", error=None)


@app.route("/forum/login", methods=["GET", "POST"])
def forum_login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        users = load_users()
        if username not in users or not check_password_hash(
            users.get(username, ""), password
        ):
            return render_template(
                "forum/login.html", error="Invalid username or password."
            )
        session["username"] = username
        return redirect(url_for("forum_board"))
    return render_template("forum/login.html", error=None)


@app.route("/forum/logout")
def forum_logout():
    session.pop("username", None)
    return redirect(url_for("forum_board"))


@app.route("/<lang_code>/")
@app.route("/<lang_code>/<path:subpath>")  # Catch all for language-prefixed paths
def lang_prefixed_route(lang_code, subpath=""):
    if lang_code not in translations:
        # If an invalid language code is in the URL, redirect to default lang root
        return redirect(url_for("root_index"))

    # The g.lang, g.lang_prefix, g.t are already set by before_request
    # This route primarily serves as a catch-all for language-prefixed URLs
    # For now, it will only render index.html. More specific page routes will be added.

    # For a page like /en/home, subpath would be 'home'.
    # We need to map this 'subpath' to a specific template.
    # For now, let's keep it simple and just show index.html.
    # This will be updated in the next step when converting individual pages.

    # If subpath is empty or 'home', render home.html
    if not subpath or subpath == "home":
        return render_template(
            "home.html", lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        )
    elif subpath == "sites":  # Added for sites.html
        return render_template(
            "sites.html", lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        )
    elif subpath == "apps":  # Added for apps.html
        return render_template(
            "apps.html", lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        )
    elif subpath == "bot":
        return render_template(
            "bot.html", lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        )
    elif subpath == "demo":
        return render_template(
            "demo.html", lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        )
    elif subpath == "docs":  # Added for docs.html
        return render_template(
            "docs.html", lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        )
    elif subpath == "policy":  # Added for policy.html
        return render_template(
            "policy.html", lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        )

    # If there's a subpath, for now, we'll try to render a template named after it.
    # This is a placeholder and will be properly implemented in the next step.
    template_name = f"{subpath}.html"
    try:
        return render_template(
            template_name, lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        )
    except Exception:
        # If template not found, fallback to index or a 404 page
        return render_template(
            "home.html", lang=g.lang, langPrefix=g.lang_prefix, t=g.t, nav=g.nav
        ), 404


@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(500)
def error_return(error):
    # WerkzeugのHTTPExceptionは `description` 属性を持つ
    error_body = (
        error.description if hasattr(error, "description") else "An error occurred."
    )
    error_status = error.code if hasattr(error, "code") else 500
    return render_template(
        "error.html", error_body=error_body, error_status=error_status
    ), error_status


if __name__ == "__main__":
    app.run(host="localhost", port=8000, debug=True)
