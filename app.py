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
    
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_app(database_path="social.db"):

    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.database_path = Path(database_path).resolve()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")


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

    def add_readable_times(rows):
        messages = []
        for row in rows:
            message = dict(row)
            when = datetime.fromisoformat(str(message["created_at"]))
            message["readable_time"] = when.strftime("%B %d, %Y at %I:%M %p")
            messages.append(message)
        return messages

    @app.get("/health")
    def health():
        return {"status": "ready"}

    # Home page
    @app.get("/")
    def home(request: Request):
        per_page = 50

        page_text = request.query_params.get("page", "1")
        if page_text.isdigit() and int(page_text) >= 1:
            page = int(page_text)
        else:
            page = 1

        offset = (page - 1) * per_page

        with connect(request) as db:
            rows = db.execute("""
                SELECT messages.id, messages.message, messages.created_at,
                    messages.edited, users.id AS user_id, users.username, users.age
                FROM messages
                JOIN users ON messages.sender_id = users.id
                ORDER BY messages.created_at DESC, messages.id DESC
                LIMIT ? OFFSET ?
            """, [per_page, offset]).fetchall()
            total = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]

        messages = add_readable_times(rows)
        return render(request, "index.html", {
            "messages": messages,
            "page": page,
            "has_previous": page > 1,
            "has_next": offset + per_page < total,
        })

    # Search
    @app.get("/search")
    def search(request: Request):
        query = request.query_params.get("q", "").strip()

        messages = []
        if query:
            pattern = "%" + query + "%"
            with connect(request) as db:
                rows = db.execute("""
                    SELECT messages.id, messages.message, messages.created_at,
                        messages.edited, users.id AS user_id, users.username, users.age
                    FROM messages
                    JOIN users ON messages.sender_id = users.id
                    WHERE messages.message LIKE ?
                    ORDER BY messages.created_at DESC, messages.id DESC
                """, [pattern]).fetchall()
            messages = add_readable_times(rows)

        return render(request, "search.html", {"query": query, "messages": messages})
   
    # Profiles
    @app.get("/profile/{user_id}")
    def profile(request: Request, user_id: int):
        with connect(request) as db:
            person = db.execute(
                "SELECT id, username FROM users WHERE id = ?", [user_id]
            ).fetchone()
            if person is None:
                return render(request, "profile.html", {"person": None}, status_code=404)

            row = db.execute(
                "SELECT description FROM profiles WHERE user_id = ?", [user_id]
            ).fetchone()
            description = row["description"] if row else ""

            rows = db.execute("""
                SELECT messages.id, messages.message, messages.created_at,
                    messages.edited, users.id AS user_id, users.username, users.age
                FROM messages
                JOIN users ON messages.sender_id = users.id
                WHERE messages.sender_id = ?
                ORDER BY messages.created_at DESC, messages.id DESC
                LIMIT 20
            """, [user_id]).fetchall()

        viewer = current_user(request)
        is_owner = viewer is not None and viewer["id"] == person["id"]

        return render(request, "profile.html", {
            "person": person,
            "description": description,
            "messages": add_readable_times(rows),
            "is_owner": is_owner,
        })

    @app.post("/profile/{user_id}")
    def edit_description(request: Request, user_id: int, description: str = Form("")):
        viewer = current_user(request)

        if viewer is None or viewer["id"] != user_id:
            return render(
                request, "profile.html",
                {"person": None, "error": "You can only edit your own profile."},
                status_code=403,
            )

        with connect(request) as db:
            db.execute(
                "INSERT OR REPLACE INTO profiles (user_id, description) VALUES (?, ?)",
                [user_id, description.strip()],
            )

        return RedirectResponse(f"/profile/{user_id}", status_code=303)

    def get_own_message(request, message_id):
        """Return the message if the signed-in member wrote it, otherwise None."""
        user = current_user(request)
        if user is None:
            return None
        with connect(request) as db:
            return db.execute(
                "SELECT id, message FROM messages WHERE id = ? AND sender_id = ?",
                [message_id, user["id"]],
            ).fetchone()

    @app.get("/edit_message/{message_id}")
    def edit_message_form(request: Request, message_id: int):
        post = get_own_message(request, message_id)
        if post is None:
            return render(request, "edit_message.html",
                          {"error": "You can only edit your own posts."}, status_code=403)
        return render(request, "edit_message.html", {"post": post})

    @app.post("/edit_message/{message_id}")
    def edit_message(request: Request, message_id: int, message: str = Form("")):
        post = get_own_message(request, message_id)
        if post is None:
            return render(request, "edit_message.html",
                          {"error": "You can only edit your own posts."}, status_code=403)
        if not message.strip():
            return render(request, "edit_message.html",
                          {"post": post, "error": "Your message is empty."}, status_code=400)

        with connect(request) as db:
            db.execute(
                "UPDATE messages SET message = ?, edited = 1 WHERE id = ?",
                [message, message_id],
            )
        return RedirectResponse("/", status_code=303)

    @app.post("/delete_message/{message_id}")
    def delete_message(request: Request, message_id: int):
        post = get_own_message(request, message_id)
        if post is None:
            return render(request, "edit_message.html",
                        {"error": "You can only delete your own posts."}, status_code=403)

        with connect(request) as db:
            db.execute("DELETE FROM messages WHERE id = ?", [message_id])
        return RedirectResponse("/", status_code=303)
    
    # Sign up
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

        
        return RedirectResponse("/login?created=1", status_code=303)

    # Log in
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

    # Post a message
    @app.get("/create_message")
    def create_message_form(request: Request):
        return render(request, "create_message.html")

    @app.post("/create_message")
    def create_message(request: Request, message: str = Form("")):
        user = current_user(request)

        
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

        
        return RedirectResponse("/", status_code=303)

    # Log out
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
