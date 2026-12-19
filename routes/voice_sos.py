from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from models import db, EmergencyContact, HospitalDetail

voice_sos_bp = Blueprint('voice_sos', __name__)

@voice_sos_bp.route('/patient/voice-assistant')
@login_required
def voice_page():
    return render_template('patient/voice.html')

@voice_sos_bp.route('/patient/emergency', methods=['GET', 'POST'])
@login_required
def emergency_page():
    patient = current_user.patient_profile
    if not patient:
        flash('Only patient accounts can manage emergency contacts.', 'warning')
        return redirect(url_for('main.dashboard_redirect'))

    if request.method == 'POST':
        contact_name = request.form.get('contact_name', '').strip()
        relationship = request.form.get('relationship', '').strip()
        phone_number = request.form.get('phone_number', '').strip()

        if not contact_name or not relationship or not phone_number:
            flash('Please fill in all contact details.', 'danger')
            return redirect(url_for('voice_sos.emergency_page'))

        new_contact = EmergencyContact(
            patient_id=patient.id,
            contact_name=contact_name,
            relationship=relationship,
            phone_number=phone_number
        )
        db.session.add(new_contact)
        db.session.commit()
        flash('Emergency contact added successfully.', 'success')
        return redirect(url_for('voice_sos.emergency_page'))

    contacts = EmergencyContact.query.filter_by(patient_id=patient.id).all()
    hospital = HospitalDetail.query.first()
    return render_template('patient/emergency.html', contacts=contacts, hospital=hospital)

@voice_sos_bp.route('/patient/emergency/delete/<int:contact_id>', methods=['POST'])
@login_required
def delete_contact(contact_id):
    patient = current_user.patient_profile
    contact = EmergencyContact.query.get_or_404(contact_id)

    if not patient or contact.patient_id != patient.id:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('voice_sos.emergency_page'))

    db.session.delete(contact)
    db.session.commit()
    flash('Emergency contact removed.', 'info')
    return redirect(url_for('voice_sos.emergency_page'))