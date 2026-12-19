"""Public pages: home, about and help."""
from flask import Blueprint, render_template

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def home():
    return render_template("home.html")


@main_bp.route("/about")
@main_bp.route("/help")
def about_help():
    return render_template("about_help.html")
