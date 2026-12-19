from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from models import db, Doctor, Appointment, User

appointments_bp = Blueprint('appointments', __name__)

@appointments_bp.route('/patient/appointments', methods=['GET', 'POST'])
@login_required
def patient_appointments():
    patient = current_user.patient_profile
    if not patient:
        flash('Only patient accounts can book appointments.', 'warning')
        return redirect(url_for('main.dashboard_redirect'))

    if request.method == 'POST':
        doctor_id = request.form.get('doctor_id')
        appointment_date = request.form.get('appointment_date', '').strip()
        time_slot = request.form.get('time_slot', '').strip()
        reason = request.form.get('reason', '').strip()

        if not doctor_id or not appointment_date or not time_slot:
            flash('Please select a doctor, date, and time slot.', 'danger')
            return redirect(url_for('appointments.patient_appointments'))

        new_appt = Appointment(
            patient_id=patient.id,
            doctor_id=int(doctor_id),
            appointment_date=appointment_date,
            time_slot=time_slot,
            reason=reason or 'General Consultation',
            status='Scheduled'
        )
        db.session.add(new_appt)
        db.session.commit()
        flash('Appointment booked successfully!', 'success')
        return redirect(url_for('appointments.patient_appointments'))

    doctors = Doctor.query.all()
    my_appointments = Appointment.query.filter_by(patient_id=patient.id).order_by(Appointment.created_at.desc()).all()
    return render_template('patient/appointments.html', doctors=doctors, appointments=my_appointments)

@appointments_bp.route('/patient/appointments/cancel/<int:appt_id>', methods=['POST'])
@login_required
def cancel_appointment(appt_id):
    patient = current_user.patient_profile
    appt = Appointment.query.get_or_404(appt_id)

    if not patient or appt.patient_id != patient.id:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('appointments.patient_appointments'))

    appt.status = 'Cancelled'
    db.session.commit()
    flash('Appointment cancelled.', 'info')
    return redirect(url_for('appointments.patient_appointments'))

@appointments_bp.route('/doctor/appointments/update/<int:appt_id>', methods=['POST'])
@login_required
def doctor_update_status(appt_id):
    doctor = current_user.doctor_profile
    appt = Appointment.query.get_or_404(appt_id)

    if not doctor or appt.doctor_id != doctor.id:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('main.doctor_dashboard'))

    new_status = request.form.get('status', 'Scheduled')
    notes = request.form.get('notes', '').strip()
    appt.status = new_status
    if notes:
        appt.notes = notes
    db.session.commit()
    flash('Appointment updated successfully.', 'success')
    return redirect(url_for('main.doctor_dashboard'))