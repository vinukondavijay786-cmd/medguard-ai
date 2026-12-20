import io
import os
import re
import json
import uuid
from datetime import datetime
from xml.sax.saxutils import escape

from flask import Blueprint, render_template, redirect, url_for, flash, request, send_file
from flask_login import login_required, current_user
from models import db, Appointment, MedicalReport

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        HRFlowable,
        Table,
        TableStyle,
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

doctor_bp = Blueprint('doctor', __name__, url_prefix='/doctor')

UPLOAD_DIR = os.path.join(os.getcwd(), 'uploads')
os.makedirs(UPLOAD_DIR, exist_ok=True)


def is_doctor():
    return (
        current_user.is_authenticated
        and current_user.role == 'doctor'
        and current_user.doctor_profile is not None
    )


def get_active_appointments(doctor_id):
    all_appts = (
        Appointment.query.filter_by(doctor_id=doctor_id)
        .order_by(Appointment.appointment_date.desc())
        .all()
    )
    return [
        a for a in all_appts
        if (getattr(a, 'status', '') or '').lower() not in ('cancelled', 'rejected')
    ]


@doctor_bp.route('/appointments')
@login_required
def appointments_page():
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    appointments = (
        Appointment.query.filter_by(doctor_id=doctor.id)
        .order_by(Appointment.appointment_date.desc())
        .all()
    )
    return render_template('doctor/appointments.html', appointments=appointments)


@doctor_bp.route('/patients')
@login_required
def patients_page():
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    appointments = get_active_appointments(doctor.id)
    return render_template('doctor/patients.html', appointments=appointments)


@doctor_bp.route('/reports')
@login_required
def reports_page():
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    active_appts = get_active_appointments(doctor.id)
    patient_ids = {appt.patient_id for appt in active_appts}

    reports = (
        MedicalReport.query.filter(MedicalReport.patient_id.in_(patient_ids))
        .order_by(MedicalReport.uploaded_at.desc())
        .all()
        if patient_ids
        else []
    )
    return render_template('doctor/reports.html', reports=reports)


@doctor_bp.route('/report-file/<int:report_id>')
@login_required
def view_report_file(report_id):
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    report = MedicalReport.query.get_or_404(report_id)

    active_appts = get_active_appointments(doctor.id)
    if report.patient_id not in {a.patient_id for a in active_appts}:
        flash('No active appointment found with this patient.', 'danger')
        return redirect(url_for('doctor.reports_page'))

    raw_path = (report.file_path or '').strip()
    if not raw_path:
        flash('No file attached to this report.', 'warning')
        return redirect(url_for('doctor.reports_page'))

    filename = os.path.basename(raw_path.replace('\\', '/'))
    candidates = [
        raw_path,
        os.path.join(os.getcwd(), raw_path.lstrip('/\\')),
        os.path.join(UPLOAD_DIR, filename),
        os.path.join(os.getcwd(), 'static', 'uploads', filename),
    ]
    found_path = next((p for p in candidates if os.path.isfile(p)), None)
    if not found_path:
        flash('Report file not found on server.', 'danger')
        return redirect(url_for('doctor.reports_page'))

    as_download = request.args.get('download') == '1'
    return send_file(found_path, as_attachment=as_download)


@doctor_bp.route('/delete-report/<int:report_id>', methods=['POST'])
@login_required
def delete_report(report_id):
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    report = MedicalReport.query.get_or_404(report_id)

    active_appts = get_active_appointments(doctor.id)
    if report.patient_id not in {a.patient_id for a in active_appts}:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('doctor.reports_page'))

    raw_path = (report.file_path or '').strip()
    if raw_path:
        filename = os.path.basename(raw_path.replace('\\', '/'))
        paths_to_check = [
            raw_path,
            os.path.join(os.getcwd(), raw_path.lstrip('/\\')),
            os.path.join(UPLOAD_DIR, filename),
            os.path.join(os.getcwd(), 'static', 'uploads', filename),
        ]
        for p in paths_to_check:
            if os.path.isfile(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    db.session.delete(report)
    db.session.commit()
    flash('Report deleted successfully.', 'success')
    return redirect(url_for('doctor.reports_page'))


@doctor_bp.route('/generate-report', methods=['GET', 'POST'])
@login_required
def generate_ai_report():
    if not is_doctor():
        flash('Access restricted to doctors only.', 'danger')
        return redirect(url_for('main.dashboard_redirect'))

    doctor = current_user.doctor_profile
    active_appts = get_active_appointments(doctor.id)

    seen = set()
    appointed_patients = []
    for appt in active_appts:
        if appt.patient_id not in seen and appt.patient:
            seen.add(appt.patient_id)
            appointed_patients.append(appt.patient)

    if request.method == 'POST':
        if not REPORTLAB_AVAILABLE:
            flash('PDF generator (reportlab) is not installed on the server.', 'danger')
            return redirect(url_for('doctor.generate_ai_report'))

        selected_patient_id = request.form.get('patient_id', type=int)
        patient_name = (request.form.get('patient_name') or 'Patient').strip()
        age = (request.form.get('age') or 'N/A').strip()
        record_id = (
            request.form.get('record_id')
            or f"MG-{datetime.now().strftime('%Y%m%d%H%M')}"
        ).strip()
        reason = (request.form.get('reason') or '').strip()
        bp = (request.form.get('bp') or '').strip()
        pulse = (request.form.get('pulse') or '').strip()
        temp = (request.form.get('temp') or '').strip()
        spo2 = (request.form.get('spo2') or '').strip()
        notes = (request.form.get('notes') or '').strip()

        ai_data = {
            'reason_summary': reason or 'Routine outpatient consultation.',
            'observations_note': notes or 'Patient examined during consultation.',
            'assessment': 'Clinical evaluation documented. Further review if symptoms persist.',
            'followup_plan': [
                'Maintain regular sleep, hydration, and symptom tracking.',
                'Follow up with a clinician if symptoms persist or worsen.',
                'Seek urgent medical care for sudden severe or worsening symptoms.',
            ],
        }

        api_key = os.getenv('GEMINI_API_KEY')
        if GENAI_AVAILABLE and api_key:
            try:
                genai.configure(api_key=api_key)
                prompt = f"""
You are a clinical documentation assistant. Convert these doctor consultation notes into a clean, concise outpatient clinical report.
Patient: {patient_name}, Age: {age}
Reason for visit: {reason}
Vitals: BP {bp}, Pulse {pulse}, Temp {temp}, SpO2 {spo2}
Doctor notes: {notes}

Respond ONLY with valid JSON:
{{
  "reason_summary": "One crisp sentence summarizing reason for visit.",
  "observations_note": "Brief clinical observation sentence based on doctor notes.",
  "assessment": "Clear clinical assessment summary.",
  "followup_plan": ["bullet 1", "bullet 2", "bullet 3"]
}}
"""
                model = genai.GenerativeModel(
                    'gemini-3.5-flash-lite',
                    generation_config={'response_mime_type': 'application/json'},
                )
                raw = (model.generate_content(prompt).text or '').strip()
                if raw.startswith('```'):
                    raw = re.sub(
                        r'^```(?:json)?\s*|\s*```$', '', raw, flags=re.IGNORECASE
                    ).strip()
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    ai_data.update({k: v for k, v in parsed.items() if v})
            except Exception as e:
                print('[AI Report Generator Error]:', e)

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=45,
            rightMargin=45,
            topMargin=45,
            bottomMargin=45,
        )
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            'Title',
            parent=styles['Heading1'],
            fontSize=18,
            textColor=colors.HexColor('#1d4ed8'),
            spaceAfter=2,
        )
        sub_style = ParagraphStyle(
            'Sub',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#64748b'),
            spaceAfter=14,
        )
        sec_style = ParagraphStyle(
            'Sec',
            parent=styles['Heading2'],
            fontSize=11,
            textColor=colors.HexColor('#0f172a'),
            spaceBefore=12,
            spaceAfter=6,
        )
        body_style = ParagraphStyle(
            'Body',
            parent=styles['Normal'],
            fontSize=10.5,
            textColor=colors.HexColor('#1e293b'),
            leading=15,
        )
        note_style = ParagraphStyle(
            'Note',
            parent=styles['Normal'],
            fontSize=8.5,
            textColor=colors.HexColor('#64748b'),
            spaceBefore=20,
        )

        story = [
            Paragraph('CLINICAL REPORT', title_style),
            Paragraph('Outpatient consultation | Generated by MEDGUARD AI', sub_style),
            HRFlowable(
                width='100%',
                thickness=1,
                color=colors.HexColor('#cbd5e1'),
                spaceAfter=12,
            ),
            Paragraph('PATIENT DETAILS', sec_style),
        ]

        details_table = Table(
            [
                [
                    Paragraph(f'<b>Patient:</b> {escape(patient_name)}', body_style),
                    Paragraph(
                        f"<b>Report date:</b> {datetime.now().strftime('%d %b %Y')}",
                        body_style,
                    ),
                ],
                [
                    Paragraph(f'<b>Age:</b> {escape(age)} years', body_style),
                    Paragraph(f'<b>Record ID:</b> {escape(record_id)}', body_style),
                ],
            ],
            colWidths=[250, 250],
        )
        details_table.setStyle(
            TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
                ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
                ('PADDING', (0, 0), (-1, -1), 8),
            ])
        )
        story.append(details_table)

        story.append(Paragraph('REASON FOR VISIT', sec_style))
        story.append(Paragraph(escape(str(ai_data['reason_summary'])), body_style))

        story.append(Paragraph('CLINICAL OBSERVATIONS', sec_style))
        obs_lines = []
        if bp:
            obs_lines.append(f'<b>Blood pressure:</b> {escape(bp)} mmHg')
        if pulse:
            obs_lines.append(f'<b>Pulse:</b> {escape(pulse)} bpm')
        if temp:
            obs_lines.append(f'<b>Temperature:</b> {escape(temp)}')
        if spo2:
            obs_lines.append(f'<b>Oxygen saturation:</b> {escape(spo2)}%')
        if obs_lines:
            story.append(Paragraph('<br/>'.join(obs_lines), body_style))
            story.append(Spacer(1, 6))
        story.append(Paragraph(escape(str(ai_data['observations_note'])), body_style))

        story.append(Paragraph('ASSESSMENT', sec_style))
        story.append(Paragraph(escape(str(ai_data['assessment'])), body_style))

        story.append(Paragraph('FOLLOW-UP PLAN', sec_style))
        plan_items = ai_data.get('followup_plan', [])
        if isinstance(plan_items, list):
            for item in plan_items:
                story.append(Paragraph(f'• {escape(str(item))}', body_style))
        else:
            story.append(Paragraph(escape(str(plan_items)), body_style))

        story.append(
            Paragraph(
                'AI-assisted clinical report draft. Please review and verify with a licensed clinician before issuing.',
                note_style,
            )
        )

        doc.build(story)
        pdf_bytes = buffer.getvalue()
        safe_name = re.sub(r'[^a-zA-Z0-9_-]', '_', patient_name)
        saved_filename = f"{uuid.uuid4().hex}_{safe_name}_clinical_report.pdf"
        saved_path = os.path.join(UPLOAD_DIR, saved_filename)

        with open(saved_path, 'wb') as f:
            f.write(pdf_bytes)

        if selected_patient_id and selected_patient_id in seen:
            summary_text = (
                f"Clinical Report by Dr. {current_user.full_name}\n"
                f"Reason: {ai_data['reason_summary']}\n"
                f"Assessment: {ai_data['assessment']}\n"
                f"Follow-up: "
                + "; ".join(
                    plan_items if isinstance(plan_items, list) else [str(plan_items)]
                )
            )
            new_report = MedicalReport(
                patient_id=selected_patient_id,
                report_title=f"Clinical Report - {patient_name}",
                file_path=os.path.join('uploads', saved_filename).replace('\\', '/'),
                ai_summary=summary_text,
            )
            db.session.add(new_report)
            db.session.commit()
            flash(f"Report saved and sent to {patient_name}'s portal!", 'success')

        return send_file(
            io.BytesIO(pdf_bytes),
            as_attachment=True,
            download_name=f'{safe_name}_clinical_report.pdf',
            mimetype='application/pdf',
        )

    return render_template('doctor/generate_report.html', appointed_patients=appointed_patients)