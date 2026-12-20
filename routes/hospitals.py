from flask import Blueprint, render_template
from flask_login import login_required

hospitals_bp = Blueprint("hospitals", __name__, url_prefix="/hospitals")


@hospitals_bp.route("/")
@login_required
def nearby_hospitals():
    return render_template("patient/hospitals.html")