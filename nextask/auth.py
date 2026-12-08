from urllib.parse import urlsplit

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import UserMixin, current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from nextask import login_manager

auth = Blueprint("auth", __name__)


class Owner(UserMixin):
    def __init__(self, record):
        self.id = record["_id"]
        self.username = record["username"]


@login_manager.user_loader
def load_user(user_id):
    record = current_app.extensions["mongodb"].users.find_one({"_id": user_id})
    return Owner(record) if record else None


@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        record = current_app.extensions["mongodb"].users.find_one(
            {"_id": "owner", "username": username}
        )
        if record and check_password_hash(record["password_hash"], password):
            login_user(Owner(record), remember=False)
            next_url = request.args.get("next", "")
            if (
                next_url.startswith("/")
                and not next_url.startswith("//")
                and "\\" not in next_url
                and not urlsplit(next_url).netloc
            ):
                return redirect(next_url)
            return redirect(url_for("main.dashboard"))
        flash("That username or password did not match.", "error")
    return render_template("login.html")


@auth.post("/logout")
def logout():
    logout_user()
    flash("You are signed out.", "success")
    return redirect(url_for("auth.login"))


@auth.post("/settings/profile")
@login_required
def update_profile():
    username = request.form.get("username", "").strip()
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    users = current_app.extensions["mongodb"].users
    owner = users.find_one({"_id": "owner"})

    if not username or len(username) > 80:
        flash("Username must contain between 1 and 80 characters.", "error")
    elif not check_password_hash(owner["password_hash"], current_password):
        flash("Enter your current password to save profile changes.", "error")
    elif new_password and len(new_password) < 12:
        flash("Choose a new password with at least 12 characters.", "error")
    else:
        update = {"username": username}
        if new_password:
            update["password_hash"] = generate_password_hash(new_password)
        users.update_one({"_id": "owner"}, {"$set": update})
        flash("Profile updated.", "success")
    return redirect(url_for("main.settings"))
