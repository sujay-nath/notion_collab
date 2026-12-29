# Mosaic — collaborative workspace

A Notion-inspired team workspace built with Flask, SQLite, HTML, CSS and vanilla JavaScript.

## Features
- User registration, login and logout with Werkzeug password hashing and Flask-Login.
- Personal and shared workspaces.
- Workspace owner can add existing registered users by email.
- Shared pages with automatic saving.
- Tasks with assignees, due dates and status updates.
- Task discussion/comments and notifications.
- Workspace file uploads and permission-checked downloads (20 MB limit).

## Run locally (Windows)

```powershell
# 1. Open this folder in VS Code terminal
py -m venv venv

# 2. Activate virtual environment
.\venv\Scripts\Activate.ps1

# If PowerShell blocks activation, run:
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the server
python app.py
```

Open http://127.0.0.1:5000

## Run locally (macOS/Linux)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

## Test collaboration
1. Register User A.
2. Create a workspace.
3. Register User B in a different browser/private window.
4. From User A, open the workspace and invite User B using the exact registered email.
5. User A creates a page, task or uploads a file.
6. User B opens the same workspace, reads the page/file, updates task status and comments.
7. User A can see task updates and notifications after refreshing.

## Important security and deployment notes
This is a runnable local MVP, not a production-hardened Notion replacement.
- Before deployment, set a long random `SECRET_KEY` environment variable.
- Set `debug=False` and run behind a production WSGI server such as Waitress or Gunicorn.
- Add HTTPS, CSRF protection to every state-changing form, rate limiting, email verification, password reset, audit logging and malware scanning before public use.
- SQLite is suitable for local development and a small demo. Use PostgreSQL for a multi-user production deployment.
- Uploaded files are private to workspace members through the download route. Back up the `uploads/` folder and `workspace.db`.
- Page edits are saved automatically, but simultaneous edits are last-write-wins; this MVP does not implement Google-Docs-style live co-editing or conflict merging.
- Invitees must already have registered accounts. Email invitation delivery is not configured.
