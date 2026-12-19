from functools import wraps
from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from models import Patient, Doctor, Appointment, MedicalReport, HospitalDetail

main_bp = Blueprint('main', __name__)

def role_required(role):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role != role:
                flash('You do not have permission to access that page.', 'danger')
                return redirect(url_for('main.dashboard_redirect'))
            return f(*args, **kwargs)
        return wrapped
    return decorator

@main_bp.route('/dashboard')
@login_required
def dashboard_redirect():
    if current_user.role == 'doctor':
        return redirect(url_for('main.doctor_dashboard'))
    elif current_user.role == 'admin':
        return redirect(url_for('main.admin_dashboard'))
    return redirect(url_for('main.patient_dashboard'))

@main_bp.route('/patient/dashboard')
@login_required
@role_required('patient')
def patient_dashboard():
    patient = current_user.patient_profile
    appointments = Appointment.query.filter_by(patient_id=patient.id).all() if patient else []
    reports = MedicalReport.query.filter_by(patient_id=patient.id).all() if patient else []
    return render_template('patient/dashboard.html', appointments=appointments, reports=reports)

@main_bp.route('/doctor/dashboard')
@login_required
@role_required('doctor')
def doctor_dashboard():
    doctor = current_user.doctor_profile
    appointments = Appointment.query.filter_by(doctor_id=doctor.id).all() if doctor else []
    return render_template('doctor/dashboard.html', appointments=appointments)

@main_bp.route('/admin/dashboard')
@login_required
@role_required('admin')
def admin_dashboard():
    total_patients = Patient.query.count()
    total_doctors = Doctor.query.count()
    total_appointments = Appointment.query.count()
    hospital = HospitalDetail.query.first()
    return render_template(
        'admin/dashboard.html',
        total_patients=total_patients,
        total_doctors=total_doctors,
        total_appointments=total_appointments,
        hospital=hospital
    )