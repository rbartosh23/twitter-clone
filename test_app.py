from fastapi.testclient import TestClient
from app import create_app


def sign_up(client, username, password):
    return client.post(
        "/create_user",
        data={"username": username, "password": password, "confirm": password},
    )

def log_in(client, username, password):
    return client.post("/login", data={"username": username, "password": password})

def test_sign_up_log_in_and_post(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "tester", "secret123")
        log_in(client, "tester", "secret123")
        client.post("/create_message", data={"message": "Hello from my test!"})

        feed = client.get("/").text
        first_post = feed.split("<article")[1]
        assert "Hello from my test!" in first_post
        assert "tester" in first_post

def test_wrong_password_stays_logged_out(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "tester", "secret123")
        response = log_in(client, "tester", "wrong-password")

        assert "Login failed" in response.text
        home = client.get("/").text
        assert "Log out" not in home
        assert "Log in" in home

def test_logged_out_post_never_reaches_feed(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        response = client.post("/create_message", data={"message": "Sneaky post"})

        assert response.status_code == 403
        assert "Sneaky post" not in client.get("/").text

def test_sql_injection_fails(tmp_path):
    app = create_app(tmp_path / "test.db")
    with TestClient(app) as client:
        sign_up(client, "tester", "secret123")

        log_in(client, "tester' --", "anything")
        log_in(client, "tester", "' OR '1'='1")
        assert "Log out" not in client.get("/").text

        log_in(client, "tester", "secret123")
        assert "Log out" in client.get("/").text
        