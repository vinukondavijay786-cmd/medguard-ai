import os
from dotenv import load_dotenv
from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required
from google import genai
from google.genai import types

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
load_dotenv(os.path.join(BASE_DIR, '.env'), override=True)

chat_bp = Blueprint('chat', __name__)

EMERGENCY_KEYWORDS = [
    'chest pain', 'heart attack', 'cant breathe', "can't breathe",
    'breathing difficulty', 'unconscious', 'severe bleeding', 'stroke', 'seizure'
]

SYSTEM_INSTRUCTION = (
    "You are MEDGUARD AI, a helpful and knowledgeable healthcare information assistant. "
    "Answer general health, wellness, symptom awareness, nutrition, and medical terminology questions "
    "clearly in simple English. "
    "Always be empathetic, concise, and structured with short bullet points when helpful. "
    "Important safety rule: Never claim to give a confirmed medical diagnosis or prescribe specific "
    "medication dosages. Remind users to consult a qualified doctor for serious or persistent concerns."
)

@chat_bp.route('/patient/chatbot')
@login_required
def chatbot_page():
    return render_template('patient/chatbot.html')

@chat_bp.route('/api/chat', methods=['POST'])
@login_required
def chat_api():
    data = request.get_json() or {}
    user_message = data.get('message', '').strip()

    if not user_message:
        return jsonify({'error': 'Please enter a message.'}), 400

    # 1. Immediate emergency keyword check
    lower_msg = user_message.lower()
    if any(keyword in lower_msg for keyword in EMERGENCY_KEYWORDS):
        return jsonify({
            'reply': (
                "⚠️ EMERGENCY ALERT: Your message mentions symptoms that may require immediate "
                "medical attention. Please call 108 (Ambulance) or 112 immediately, or go to the "
                "nearest hospital emergency room."
            ),
            'is_emergency': True
        })

    # 2. Gemini AI API call
    load_dotenv(os.path.join(BASE_DIR, '.env'), override=True)
    api_key = os.getenv('GEMINI_API_KEY', '').strip()

    if not api_key or api_key == 'your_actual_gemini_api_key_here':
        return jsonify({
            'reply': 'AI API key is not configured yet. Please add GEMINI_API_KEY in your .env file.',
            'is_emergency': False
        })

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model='gemini-3.5-flash-lite',
            contents=user_message,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.5,
            )
        )
        return jsonify({'reply': response.text, 'is_emergency': False})
    except Exception as e:
        return jsonify({'reply': f'Unable to reach AI service right now. Error: {str(e)}', 'is_emergency': False}), 500