from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from models import db, HospitalDetail, Patient, Billing

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

def is_admin():
    return current_user.is_authenticated and current_user.role == 'admin'

@admin_bp.route('/hospital', methods=['GET', 'POST'])
@login_required
def hospital_management():
    if not is_admin():
        flash('Access restricted to administrators only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    hospital = HospitalDetail.query.first()
    if not hospital:
        hospital = HospitalDetail()
        db.session.add(hospital)
        db.session.commit()

    if request.method == 'POST':
        hospital.name = request.form.get('name', hospital.name).strip()
        hospital.address = request.form.get('address', hospital.address).strip()
        hospital.phone = request.form.get('phone', hospital.phone).strip()
        hospital.total_beds = int(request.form.get('total_beds', hospital.total_beds))
        hospital.available_beds = int(request.form.get('available_beds', hospital.available_beds))
        hospital.icu_available = int(request.form.get('icu_available', hospital.icu_available))
        db.session.commit()
        flash('Hospital details updated successfully.', 'success')
        return redirect(url_for('admin.hospital_management'))

    return render_template('admin/hospital.html', hospital=hospital)

@admin_bp.route('/billing', methods=['GET', 'POST'])
@login_required
def billing_management():
    if not is_admin():
        flash('Access restricted to administrators only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    if request.method == 'POST':
        patient_id = request.form.get('patient_id')
        description = request.form.get('description', '').strip()
        amount = request.form.get('amount')

        if not patient_id or not description or not amount:
            flash('Please fill in all billing fields.', 'danger')
            return redirect(url_for('admin.billing_management'))

        new_bill = Billing(
            patient_id=int(patient_id),
            description=description,
            amount=float(amount),
            status='Pending'
        )
        db.session.add(new_bill)
        db.session.commit()
        flash('Invoice created successfully.', 'success')
        return redirect(url_for('admin.billing_management'))

    patients = Patient.query.all()
    bills = Billing.query.order_by(Billing.created_at.desc()).all()
    return render_template('admin/billing.html', patients=patients, bills=bills)

@admin_bp.route('/billing/toggle/<int:bill_id>', methods=['POST'])
@login_required
def toggle_bill_status(bill_id):
    if not is_admin():
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    bill = Billing.query.get_or_404(bill_id)
    bill.status = 'Paid' if bill.status == 'Pending' else 'Pending'
    db.session.commit()
    flash(f'Invoice #{bill.id} marked as {bill.status}.', 'info')
    return redirect(url_for('admin.billing_management'))