import os
import uuid
from dotenv import load_dotenv
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, send_file
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from pypdf import PdfReader
from google import genai
from google.genai import types
from models import db, MedicalReport

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
load_dotenv(os.path.join(BASE_DIR, '.env'), override=True)

reports_bp = Blueprint('reports', __name__)

ALLOWED_EXTENSIONS = {'pdf'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

REPORT_SYSTEM_INSTRUCTION = (
    "You are MEDGUARD AI, an expert medical report explainer. "
    "Analyze the provided lab/medical report text and provide a clear, well-structured summary in simple English:\n"
    "1. Key Medical Values Found\n"
    "2. Values Outside Normal Reference Ranges (clearly highlight them if any)\n"
    "3. Simple Explanation of Medical Terms\n"
    "4. General Wellness Note\n"
    "Always include a short disclaimer: 'This summary is for educational purposes only and is not a medical diagnosis. "
    "Please consult a qualified doctor to interpret these results.'"
)

@reports_bp.route('/patient/reports', methods=['GET', 'POST'])
@login_required
def reports_page():
    patient = current_user.patient_profile
    if not patient:
        flash('Only patient accounts can access the Medical Report Analyzer.', 'warning')
        return redirect(url_for('main.dashboard_redirect'))

    if request.method == 'POST':
        report_title = request.form.get('report_title', '').strip() or 'Medical Report'
        file = request.files.get('report_file')

        if not file or file.filename == '':
            flash('Please select a PDF file to upload.', 'danger')
            return redirect(url_for('reports.reports_page'))

        if not allowed_file(file.filename):
            flash('Invalid file format. Please upload a PDF file only.', 'danger')
            return redirect(url_for('reports.reports_page'))

        safe_name = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{safe_name}"
        file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
        file.save(file_path)

        extracted_text = ""
        try:
            reader = PdfReader(file_path)
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    extracted_text += text + "\n"
        except Exception as e:
            flash(f'Could not read the PDF file: {str(e)}', 'danger')
            return redirect(url_for('reports.reports_page'))

        if not extracted_text.strip():
            ai_summary = (
                "No readable text was found in this PDF. It may be a scanned image. "
                "Please upload a text-based PDF report."
            )
        else:
            load_dotenv(os.path.join(BASE_DIR, '.env'), override=True)
            api_key = os.getenv('GEMINI_API_KEY', '').strip()

            if not api_key or api_key == 'your_actual_gemini_api_key_here':
                ai_summary = "AI API key is not configured yet. Please add GEMINI_API_KEY in your .env file."
            else:
                try:
                    client = genai.Client(api_key=api_key)
                    response = client.models.generate_content(
                        model='gemini-3.5-flash-lite',
                        contents=f"Analyze this medical report:\n\n{extracted_text[:8000]}",
                        config=types.GenerateContentConfig(
                            system_instruction=REPORT_SYSTEM_INSTRUCTION,
                            temperature=0.3,
                        )
                    )
                    ai_summary = response.text
                except Exception as e:
                    ai_summary = f"AI analysis could not be completed right now: {str(e)}"

        new_report = MedicalReport(
            patient_id=patient.id,
            report_title=report_title,
            file_path=unique_filename,
            extracted_text=extracted_text[:5000],
            ai_summary=ai_summary
        )
        db.session.add(new_report)
        db.session.commit()

        flash('Medical report uploaded and analyzed successfully!', 'success')
        return redirect(url_for('reports.reports_page'))

    reports = MedicalReport.query.filter_by(patient_id=patient.id).order_by(MedicalReport.uploaded_at.desc()).all()
    return render_template('patient/reports.html', reports=reports)


@reports_bp.route('/patient/report-file/<int:report_id>')
@login_required
def view_report_file(report_id):
    patient = current_user.patient_profile
    if not patient:
        flash('Only patient accounts can access this file.', 'warning')
        return redirect(url_for('main.dashboard_redirect'))

    report = MedicalReport.query.get_or_404(report_id)
    if report.patient_id != patient.id:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('reports.reports_page'))

    raw_path = (report.file_path or '').strip()
    if not raw_path:
        flash('No file attached to this report.', 'warning')
        return redirect(url_for('reports.reports_page'))

    filename = os.path.basename(raw_path.replace('\\', '/'))
    candidates = [
        raw_path,
        os.path.join(current_app.config.get('UPLOAD_FOLDER', 'uploads'), filename),
        os.path.join(os.getcwd(), raw_path.lstrip('/\\')),
        os.path.join(os.getcwd(), 'uploads', filename),
        os.path.join(os.getcwd(), 'static', 'uploads', filename),
    ]
    found_path = next((p for p in candidates if os.path.isfile(p)), None)
    if not found_path:
        flash('Report file not found on server.', 'danger')
        return redirect(url_for('reports.reports_page'))

    as_download = request.args.get('download') == '1'
    return send_file(found_path, as_attachment=as_download)


@reports_bp.route('/patient/delete-report/<int:report_id>', methods=['POST'])
@login_required
def delete_report(report_id):
    patient = current_user.patient_profile
    if not patient:
        flash('Only patient accounts can delete reports.', 'warning')
        return redirect(url_for('main.dashboard_redirect'))

    report = MedicalReport.query.get_or_404(report_id)
    if report.patient_id != patient.id:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('reports.reports_page'))

    raw_path = (report.file_path or '').strip()
    if raw_path:
        filename = os.path.basename(raw_path.replace('\\', '/'))
        for p in [
            raw_path,
            os.path.join(current_app.config.get('UPLOAD_FOLDER', 'uploads'), filename),
            os.path.join(os.getcwd(), raw_path.lstrip('/\\')),
            os.path.join(os.getcwd(), 'uploads', filename),
            os.path.join(os.getcwd(), 'static', 'uploads', filename),
        ]:
            if os.path.isfile(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    db.session.delete(report)
    db.session.commit()
    flash('Report deleted successfully.', 'success')
    return redirect(url_for('reports.reports_page'))