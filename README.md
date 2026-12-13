# Campus Board

A message board where members of our campus community post updates and read what others have shared.

**Live site:** https://campus-board-qqt4.onrender.com

(The site is on Render's free plan, so it may take about a minute to wake up.)

## Features to grade

### Required (25 points)
- Home feed, newest first (5)
- Sign up (5)
- Log in (5)
- Post a message (5)
- Log out (5)

### Features I chose (15 points + 4 bonus)
- **Search** (5): the Search link in the menu finds posts using SQL `LIKE`. Shows "No posts matched" when nothing is found.
- **Pagination** (5): Home shows 50 posts per page with Next and Previous links, using SQL `LIMIT` and `OFFSET`. There are 123 posts, so there are three pages.
- **Profiles** (5): click any author's name to see their recent posts and a short description. Only the owner sees the form to edit their description, and the server checks this too.
- **Edit and delete posts** (5, bonus): members see Edit and Delete on their own posts. Edited posts are marked "(edited)". The server checks that you wrote a post before it lets you change or delete it.

### Tests (5 points)
`test_app.py` covers sign up / log in / post, rejected requests, and SQL injection. Each test uses its own temporary database.

**Bug for the demo:** in `app.py`, inside `create_message()`, change `[user["id"], message],` to `[user["id"], "wrong text"],`. Then `test_sign_up_log_in_and_post` fails. Undo the change and it passes again.

### Hosting (3 points)
Hosted on Render at the link above.

## Commands

Run these from the `twitter-clone` folder with your Python environment active.

Install dependencies:

```
python -m pip install -r requirements.txt
```

Set up the database (creates `social.db` from `schema.sql` if it's missing, and adds 120 sample posts so pagination has three pages):

```
python seed_posts.py
```

Run the server, then open http://127.0.0.1:8000/:

```
python -m uvicorn app:app --reload
```

Run the tests (each test uses its own temporary database, so `social.db` is never changed):

```
python -m pytest
```

## Sample data after a Render reset

Render's free plan erases the database when the site sleeps, restarts, or redeploys. Nothing needs to be done by hand to get the demo data back:

- `schema.sql` recreates the sample accounts (quail, wren, finch, roman) and three starter posts.
- Render's start command runs `python seed_posts.py` before starting the server, which adds the 120 sample posts again.

Render start command:

```
python seed_posts.py && python -m uvicorn app:app --host 0.0.0.0 --port $PORT
```

Sample login for the demo: username `wren`, password `thistle`.