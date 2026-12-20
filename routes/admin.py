from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from models import User

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

def is_admin():
    return current_user.is_authenticated and current_user.role == 'admin'

@admin_bp.route('/doctors')
@login_required
def doctors_page():
    if not is_admin():
        flash('Access restricted to administrators only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctors = (
        User.query.filter_by(role='doctor')
        .order_by(User.id.desc())
        .all()
    )
    return render_template('admin/doctors.html', doctors=doctors)

@admin_bp.route('/patients')
@login_required
def patients_page():
    if not is_admin():
        flash('Access restricted to administrators only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    patients = (
        User.query.filter_by(role='patient')
        .order_by(User.id.desc())
        .all()
    )
    return render_template('admin/patients.html', patients=patients)