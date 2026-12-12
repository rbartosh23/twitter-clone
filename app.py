"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from pathlib import Path
import secrets
import sqlite3
from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from db_create import initialize_database

HERE = Path(__file__).resolve().parent


@contextmanager
def connect(request):
    """Use with connect(request) as db to save changes and close the connection."""
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_app(database_path="social.db"):
    # Initialization waits until the server or TestClient starts this app.
    # Importing this module does not open the normal database.
    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.database_path = Path(database_path).resolve()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")

    # Signed-in visitors. Each key is a random token kept in the browser's
    # "session" cookie, and each value is that member's user id.
    # It lives inside create_app so every test app gets its own empty one.
    sessions = {}

    def current_user(request):
        """Return the signed-in member's row (id, username), or None."""
        token = request.cookies.get("session")
        user_id = sessions.get(token)
        if user_id is None:
            return None
        with connect(request) as db:
            return db.execute(
                "SELECT id, username FROM users WHERE id = ?", [user_id]
            ).fetchone()

    def render(request, name, context=None, status_code=200):
        """Show a template. Every page gets current_user so the menu can change."""
        if context is None:
            context = {}
        context["current_user"] = current_user(request)
        return templates.TemplateResponse(
            request, name, context, status_code=status_code
        )

    @app.get("/health")
    def health():
        return {"status": "ready"}

    # Home page: show every message with its author, newest first.
    @app.get("/")
    def home(request: Request):
        with connect(request) as db:
            rows = db.execute("""
                SELECT messages.id, messages.message, messages.created_at,
                       users.username, users.age
                FROM messages
                JOIN users ON messages.sender_id = users.id
                ORDER BY messages.created_at DESC, messages.id DESC
            """).fetchall()

        # Turn each row into a dictionary and add an easy-to-read time.
        messages = []
        for row in rows:
            message = dict(row)
            when = datetime.fromisoformat(str(message["created_at"]))
            message["readable_time"] = when.strftime("%B %d, %Y at %I:%M %p")
            messages.append(message)

        return render(request, "index.html", {"messages": messages})

    # ---------- Sign up ----------
    @app.get("/create_user")
    def create_user_form(request: Request):
        return render(request, "create_user.html")

    @app.post("/create_user")
    def create_user(
        request: Request,
        username: str = Form(""),
        password: str = Form(""),
        confirm: str = Form(""),
    ):
        username = username.strip()

        # Check the form. If something is wrong, show the form again with a note.
        error = None
        if not username or not password:
            error = "Please enter a username and a password."
        elif password != confirm:
            error = "The two passwords don't match. Please type them again."
        else:
            with connect(request) as db:
                taken = db.execute(
                    "SELECT id FROM users WHERE username = ?", [username]
                ).fetchone()
                if taken is not None:
                    error = "That username is taken. Please pick another one."
                else:
                    db.execute(
                        "INSERT INTO users (username, password) VALUES (?, ?)",
                        [username, password],
                    )

        if error is not None:
            return render(
                request, "create_user.html",
                {"error": error, "username": username}, status_code=400,
            )

        # Success: send them to the login page.
        return RedirectResponse("/login?created=1", status_code=303)

    # ---------- Log in ----------
    @app.get("/login")
    def login_form(request: Request):
        just_created = request.query_params.get("created") == "1"
        return render(request, "login.html", {"just_created": just_created})

    @app.post("/login")
    def login(
        request: Request,
        username: str = Form(""),
        password: str = Form(""),
    ):
        # The ? placeholders keep the form values from being run as SQL.
        with connect(request) as db:
            user = db.execute(
                "SELECT id FROM users WHERE username = ? AND password = ?",
                [username.strip(), password],
            ).fetchone()

        if user is None:
            return render(
                request, "login.html",
                {"bad_credentials": True}, status_code=401,
            )

        token = secrets.token_urlsafe(32)
        sessions[token] = user["id"]
        response = RedirectResponse("/", status_code=303)
        response.set_cookie("session", token, httponly=True, samesite="lax")
        return response

    # ---------- Post a message ----------
    @app.get("/create_message")
    def create_message_form(request: Request):
        return render(request, "create_message.html")

    @app.post("/create_message")
    def create_message(request: Request, message: str = Form("")):
        user = current_user(request)

        # Logged-out visitors can't post.
        if user is None:
            return render(
                request, "create_message.html",
                {"error": "You need to log in before you can post."},
                status_code=403,
            )

        if not message.strip():
            return render(
                request, "create_message.html",
                {"error": "Your message is empty."}, status_code=400,
            )

        with connect(request) as db:
            db.execute(
                "INSERT INTO messages (sender_id, message) VALUES (?, ?)",
                [user["id"], message],
            )

        # Redirect so refreshing Home doesn't post the message twice.
        return RedirectResponse("/", status_code=303)

    # ---------- Log out ----------
    @app.get("/logout")
    def logout(request: Request):
        token = request.cookies.get("session")
        if token in sessions:
            del sessions[token]
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie("session")
        return response

    return app


app = create_app()
