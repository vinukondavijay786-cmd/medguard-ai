import os
from dotenv import load_dotenv
from flask import Blueprint, render_template, request
from flask_login import login_required
from google import genai
from google.genai import types
from models import Medicine

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
load_dotenv(os.path.join(BASE_DIR, '.env'), override=True)

medicines_bp = Blueprint('medicines', __name__)

MEDICINE_SYSTEM_INSTRUCTION = (
    "You are MEDGUARD AI, a reliable medicine information assistant. "
    "When given a medicine name, provide clear, structured educational information in simple English:\n"
    "1. Common Uses\n"
    "2. Common Side Effects\n"
    "3. Key Safety Information & Precautions\n"
    "4. Known Drug/Food Interactions\n"
    "Important safety rule: Never prescribe exact dosages for an individual or tell a user to start/stop "
    "a prescription medicine. Always end with a brief reminder to consult a doctor or pharmacist."
)

@medicines_bp.route('/patient/medicines', methods=['GET', 'POST'])
@login_required
def medicines_page():
    search_query = ""
    result_text = None
    found_in_db = None

    if request.method == 'POST':
        search_query = request.form.get('medicine_name', '').strip()
        if search_query:
            found_in_db = Medicine.query.filter(Medicine.name.ilike(f'%{search_query}%')).first()

            if not found_in_db:
                load_dotenv(os.path.join(BASE_DIR, '.env'), override=True)
                api_key = os.getenv('GEMINI_API_KEY', '').strip()

                if not api_key or api_key == 'your_actual_gemini_api_key_here':
                    result_text = "AI API key is not configured yet. Please add GEMINI_API_KEY in your .env file."
                else:
                    try:
                        client = genai.Client(api_key=api_key)
                        response = client.models.generate_content(
                            model='gemini-3.5-flash-lite',
                            contents=f"Provide structured educational information about the medicine: {search_query}",
                            config=types.GenerateContentConfig(
                                system_instruction=MEDICINE_SYSTEM_INSTRUCTION,
                                temperature=0.3,
                            )
                        )
                        result_text = response.text
                    except Exception as e:
                        result_text = f"Unable to fetch medicine details right now: {str(e)}"

    common_medicines = Medicine.query.limit(6).all()
    return render_template(
        'patient/medicines.html',
        search_query=search_query,
        found_in_db=found_in_db,
        result_text=result_text,
        common_medicines=common_medicines
    )