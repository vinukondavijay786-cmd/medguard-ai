from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from models import Appointment, MedicalReport

doctor_bp = Blueprint('doctor', __name__, url_prefix='/doctor')

def is_doctor():
    return current_user.is_authenticated and current_user.role == 'doctor' and current_user.doctor_profile is not None

@doctor_bp.route('/appointments')
@login_required
def appointments_page():
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    appointments = Appointment.query.filter_by(doctor_id=doctor.id).order_by(Appointment.appointment_date.desc()).all()
    return render_template('doctor/appointments.html', appointments=appointments)

@doctor_bp.route('/patients')
@login_required
def patients_page():
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    appointments = Appointment.query.filter_by(doctor_id=doctor.id).order_by(Appointment.appointment_date.desc()).all()
    return render_template('doctor/patients.html', appointments=appointments)

@doctor_bp.route('/reports')
@login_required
def reports_page():
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    patient_ids = {appt.patient_id for appt in Appointment.query.filter_by(doctor_id=doctor.id).all()}
    reports = MedicalReport.query.filter(MedicalReport.patient_id.in_(patient_ids)).order_by(MedicalReport.uploaded_at.desc()).all() if patient_ids else []
    return render_template('doctor/reports.html', reports=reports)