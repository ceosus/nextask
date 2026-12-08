import os
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from werkzeug.security import generate_password_hash

csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message_category = "info"


def create_app(test_config=None):
    project_root = Path(__file__).resolve().parent.parent
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder=str(project_root / "templates"),
        static_folder=str(project_root / "static"),
    )
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        MONGODB_URI=os.getenv("MONGODB_URI"),
        MONGODB_DATABASE=os.getenv("MONGODB_DATABASE", "nextask"),
        ADMIN_USERNAME=os.getenv("ADMIN_USERNAME"),
        ADMIN_PASSWORD=os.getenv("ADMIN_PASSWORD"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("VERCEL") == "1",
        REMEMBER_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set SECRET_KEY in your local .env file.")
    if not app.config["MONGODB_URI"]:
        raise RuntimeError("Set MONGODB_URI in your local .env file.")

    client = MongoClient(app.config["MONGODB_URI"])
    try:
        client.admin.command("ping")
    except PyMongoError:
        client.close()
        raise

    app.extensions["mongodb_client"] = client
    app.extensions["mongodb"] = client[app.config["MONGODB_DATABASE"]]
    csrf.init_app(app)
    login_manager.init_app(app)

    try:
        ensure_owner(app)
        ensure_indexes(app)
    except (PyMongoError, RuntimeError):
        client.close()
        raise

    from nextask.auth import auth
    from nextask.views import main

    app.register_blueprint(auth)
    app.register_blueprint(main)
    app.add_template_filter(format_money, "money")
    app.add_template_filter(format_date, "date_label")
    app.context_processor(lambda: {"current_year": datetime.now().year})
    return app


def ensure_owner(app):
    users = app.extensions["mongodb"].users
    if users.find_one({"_id": "owner"}) is not None:
        return

    username = app.config.get("ADMIN_USERNAME")
    password = app.config.get("ADMIN_PASSWORD")
    username = username.strip() if username else ""
    if not username or not password:
        raise RuntimeError(
            "The first run needs ADMIN_USERNAME and ADMIN_PASSWORD in .env. "
            "These are only used to create the initial account."
        )
    if len(password) < 12:
        raise RuntimeError("ADMIN_PASSWORD must contain at least 12 characters.")
    if len(username) > 80:
        raise RuntimeError("ADMIN_USERNAME must be 80 characters or fewer.")
    users.insert_one(
        {
            "_id": "owner",
            "username": username,
            "password_hash": generate_password_hash(password),
            "created_at": datetime.now(timezone.utc),
        }
    )


def ensure_indexes(app):
    db = app.extensions["mongodb"]
    db.users.create_index("username", unique=True)
    for collection, field in (
        ("transactions", "date"),
        ("events", "start"),
        ("notes", "updated_at"),
    ):
        db[collection].create_index(field)


def format_money(value, currency="USD"):
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return str(value or "")
    return f"{currency} {amount:,.2f}"


def format_date(value):
    if not value:
        return "No date"
    try:
        return datetime.fromisoformat(str(value)).strftime("%b %d, %Y").replace(" 0", " ")
    except (ValueError, TypeError):
        return str(value)
