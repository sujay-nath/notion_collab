import os
import uuid
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_from_directory, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import or_

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "replace-this-secret-key-before-deployment")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(BASE_DIR, "workspace.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "info"

workspace_members = db.Table(
    "workspace_members",
    db.Column("workspace_id", db.Integer, db.ForeignKey("workspace.id"), primary_key=True),
    db.Column("user_id", db.Integer, db.ForeignKey("user.id"), primary_key=True),
)

def now():
    return datetime.utcnow()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    owned_workspaces = db.relationship("Workspace", backref="owner", lazy=True)
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Workspace(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(300), default="")
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    members = db.relationship("User", secondary=workspace_members, backref=db.backref("workspaces", lazy="dynamic"))
    pages = db.relationship("Page", backref="workspace", cascade="all, delete-orphan", lazy=True)
    tasks = db.relationship("Task", backref="workspace", cascade="all, delete-orphan", lazy=True)

class Page(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, default="Untitled")
    content = db.Column(db.Text, default="")
    workspace_id = db.Column(db.Integer, db.ForeignKey("workspace.id"), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now)
    author = db.relationship("User")

class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default="")
    status = db.Column(db.String(20), default="Pending")
    due_date = db.Column(db.String(20), default="")
    workspace_id = db.Column(db.Integer, db.ForeignKey("workspace.id"), nullable=False)
    creator_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    assignee_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=now)
    creator = db.relationship("User", foreign_keys=[creator_id])
    assignee = db.relationship("User", foreign_keys=[assignee_id])

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.Text, nullable=False)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    user = db.relationship("User")
    task = db.relationship("Task", backref=db.backref("comments", cascade="all, delete-orphan", lazy=True))

class Attachment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    original_name = db.Column(db.String(255), nullable=False)
    stored_name = db.Column(db.String(255), nullable=False, unique=True)
    workspace_id = db.Column(db.Integer, db.ForeignKey("workspace.id"), nullable=False)
    uploader_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=now)
    uploader = db.relationship("User")
    workspace = db.relationship("Workspace", backref=db.backref("attachments", cascade="all, delete-orphan", lazy=True))

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    message = db.Column(db.String(300), nullable=False)
    link = db.Column(db.String(300), default="#")
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=now)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def member_required(fn):
    @wraps(fn)
    def wrapper(workspace_id, *args, **kwargs):
        workspace = db.session.get(Workspace, workspace_id)
        if not workspace or (current_user.id != workspace.owner_id and current_user not in workspace.members):
            abort(404)
        return fn(workspace_id, *args, **kwargs)
    return wrapper

def notify(user_id, message, link):
    if user_id and user_id != current_user.id:
        db.session.add(Notification(user_id=user_id, message=message, link=link))

@app.context_processor
def inject_globals():
    unread = 0
    if current_user.is_authenticated:
        unread = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    return {"unread_notifications": unread}

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, a valid email and a password of at least 8 characters.", "error")
        elif User.query.filter_by(email=email).first():
            flash("An account with that email already exists.", "error")
        else:
            user = User(name=name, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            ws = Workspace(name=f"{name}'s workspace", owner_id=user.id, description="Your private space")
            ws.members.append(user)
            db.session.add(ws)
            db.session.commit()
            flash("Welcome! Your workspace is ready.", "success")
            return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user, remember=True)
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("auth.html", mode="login")

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    workspaces = Workspace.query.filter(or_(Workspace.owner_id == current_user.id, Workspace.members.any(id=current_user.id))).order_by(Workspace.created_at.desc()).all()
    tasks = Task.query.filter(or_(Task.assignee_id == current_user.id, Task.creator_id == current_user.id)).order_by(Task.created_at.desc()).limit(8).all()
    return render_template("dashboard.html", workspaces=workspaces, tasks=tasks)

@app.route("/workspace/create", methods=["POST"])
@login_required
def create_workspace():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Workspace name is required.", "error")
        return redirect(url_for("dashboard"))
    ws = Workspace(name=name, description=request.form.get("description", "").strip(), owner_id=current_user.id)
    ws.members.append(current_user)
    db.session.add(ws)
    db.session.commit()
    flash("Workspace created.", "success")
    return redirect(url_for("workspace_view", workspace_id=ws.id))

@app.route("/workspace/<int:workspace_id>")
@login_required
@member_required
def workspace_view(workspace_id):
    ws = db.session.get(Workspace, workspace_id)
    pages = Page.query.filter_by(workspace_id=ws.id).order_by(Page.updated_at.desc()).all()
    tasks = Task.query.filter_by(workspace_id=ws.id).order_by(Task.created_at.desc()).all()
    return render_template("workspace.html", ws=ws, pages=pages, tasks=tasks)

@app.route("/workspace/<int:workspace_id>/invite", methods=["POST"])
@login_required
@member_required
def invite_member(workspace_id):
    ws = db.session.get(Workspace, workspace_id)
    if current_user.id != ws.owner_id:
        abort(403)
    email = request.form.get("email", "").strip().lower()
    user = User.query.filter_by(email=email).first()
    if not user:
        flash("No account found for that email. Ask them to register first.", "error")
    elif user in ws.members:
        flash("That person is already a workspace member.", "info")
    else:
        ws.members.append(user)
        notify(user.id, f"You were added to {ws.name}.", url_for("workspace_view", workspace_id=ws.id))
        db.session.commit()
        flash(f"{user.name} was added to the workspace.", "success")
    return redirect(url_for("workspace_view", workspace_id=ws.id))

@app.route("/workspace/<int:workspace_id>/page/new", methods=["POST"])
@login_required
@member_required
def create_page(workspace_id):
    title = request.form.get("title", "").strip() or "Untitled"
    page = Page(title=title, content="", workspace_id=workspace_id, author_id=current_user.id)
    db.session.add(page)
    db.session.commit()
    return redirect(url_for("edit_page", page_id=page.id))

@app.route("/page/<int:page_id>")
@login_required
def edit_page(page_id):
    page = db.session.get(Page, page_id)
    if not page:
        abort(404)
    ws = page.workspace
    if current_user.id != ws.owner_id and current_user not in ws.members:
        abort(404)
    return render_template("page.html", page=page, ws=ws)

@app.route("/page/<int:page_id>/save", methods=["POST"])
@login_required
def save_page(page_id):
    page = db.session.get(Page, page_id)
    if not page:
        abort(404)
    ws = page.workspace
    if current_user.id != ws.owner_id and current_user not in ws.members:
        abort(404)
    data = request.get_json(silent=True) or {}
    page.title = (data.get("title") or "Untitled").strip()[:200]
    page.content = data.get("content", "")
    page.updated_at = now()
    db.session.commit()
    return jsonify({"ok": True, "saved_at": page.updated_at.strftime("%H:%M:%S")})

@app.route("/workspace/<int:workspace_id>/task/create", methods=["POST"])
@login_required
@member_required
def create_task(workspace_id):
    title = request.form.get("title", "").strip()
    if not title:
        flash("Task title is required.", "error")
        return redirect(url_for("workspace_view", workspace_id=workspace_id))
    assignee_id = request.form.get("assignee_id", type=int)
    ws = db.session.get(Workspace, workspace_id)
    if assignee_id and not any(m.id == assignee_id for m in ws.members):
        assignee_id = None
    task = Task(title=title, description=request.form.get("description", "").strip(),
                due_date=request.form.get("due_date", ""), workspace_id=ws.id,
                creator_id=current_user.id, assignee_id=assignee_id)
    db.session.add(task)
    db.session.flush()
    if assignee_id:
        notify(assignee_id, f"New task assigned: {title}", url_for("task_view", task_id=task.id))
    db.session.commit()
    flash("Task created.", "success")
    return redirect(url_for("workspace_view", workspace_id=workspace_id))

@app.route("/task/<int:task_id>")
@login_required
def task_view(task_id):
    task = db.session.get(Task, task_id)
    if not task:
        abort(404)
    ws = task.workspace
    if current_user.id != ws.owner_id and current_user not in ws.members:
        abort(404)
    return render_template("task.html", task=task, ws=ws)

@app.route("/task/<int:task_id>/status", methods=["POST"])
@login_required
def update_task_status(task_id):
    task = db.session.get(Task, task_id)
    if not task:
        abort(404)
    ws = task.workspace
    if current_user.id != ws.owner_id and current_user not in ws.members:
        abort(404)
    status = request.form.get("status")
    if status not in ["Pending", "In progress", "Completed"]:
        abort(400)
    task.status = status
    if task.creator_id != current_user.id:
        notify(task.creator_id, f"{current_user.name} updated '{task.title}' to {status}.", url_for("task_view", task_id=task.id))
    db.session.commit()
    flash("Task status updated.", "success")
    return redirect(url_for("task_view", task_id=task.id))

@app.route("/task/<int:task_id>/comment", methods=["POST"])
@login_required
def add_comment(task_id):
    task = db.session.get(Task, task_id)
    if not task:
        abort(404)
    ws = task.workspace
    if current_user.id != ws.owner_id and current_user not in ws.members:
        abort(404)
    body = request.form.get("body", "").strip()
    if body:
        db.session.add(Comment(body=body, task_id=task.id, user_id=current_user.id))
        recipient = task.creator_id if current_user.id == task.assignee_id else task.assignee_id
        notify(recipient, f"New comment on '{task.title}'.", url_for("task_view", task_id=task.id))
        db.session.commit()
    return redirect(url_for("task_view", task_id=task.id))

@app.route("/workspace/<int:workspace_id>/upload", methods=["POST"])
@login_required
@member_required
def upload_file(workspace_id):
    file = request.files.get("file")
    if not file or not file.filename:
        flash("Choose a file first.", "error")
        return redirect(url_for("workspace_view", workspace_id=workspace_id))
    safe = secure_filename(file.filename)
    stored = f"{uuid.uuid4().hex}_{safe}"
    file.save(os.path.join(app.config["UPLOAD_FOLDER"], stored))
    attachment = Attachment(original_name=safe, stored_name=stored, workspace_id=workspace_id, uploader_id=current_user.id)
    db.session.add(attachment)
    db.session.commit()
    flash("File uploaded and shared with workspace members.", "success")
    return redirect(url_for("workspace_view", workspace_id=workspace_id))

@app.route("/attachment/<int:attachment_id>")
@login_required
def download_attachment(attachment_id):
    item = db.session.get(Attachment, attachment_id)
    if not item:
        abort(404)
    ws = item.workspace
    if current_user.id != ws.owner_id and current_user not in ws.members:
        abort(404)
    return send_from_directory(app.config["UPLOAD_FOLDER"], item.stored_name, as_attachment=True, download_name=item.original_name)

@app.route("/notifications")
@login_required
def notifications():
    items = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(50).all()
    for item in items:
        item.is_read = True
    db.session.commit()
    return render_template("notifications.html", items=items)

@app.errorhandler(413)
def too_large(_):
    flash("File is too large. Maximum upload size is 20 MB.", "error")
    return redirect(request.referrer or url_for("dashboard"))

with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)
