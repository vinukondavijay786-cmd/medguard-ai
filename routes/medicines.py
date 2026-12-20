import os
import json
from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required
from PIL import Image
from models import Medicine
import google.generativeai as genai

medicines_bp = Blueprint("medicines", __name__, url_prefix="/medicines")


def get_gemini_model():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    genai.configure(api_key=api_key)
    return genai.GenerativeModel("gemini-2.5-flash")


def parse_ai_json(raw_text):
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = text.replace("```json", "").replace("```", "").strip()
    return json.loads(text)


@medicines_bp.route("/", methods=["GET", "POST"])
@login_required
def medicines_page():
    quick_medicines = Medicine.query.limit(6).all()
    query = ""
    result = None
    error = None

    if request.method == "POST":
        query = (request.form.get("query") or "").strip()
        if query:
            # 1. Check local database first
            db_med = Medicine.query.filter(Medicine.name.ilike(f"%{query}%")).first()
            if db_med:
                result = {
                    "name": db_med.name,
                    "source": "Database",
                    "uses": db_med.uses,
                    "side_effects": db_med.side_effects,
                    "safety_info": db_med.safety_info,
                    "interactions": db_med.interactions,
                    "how_to_use": "Take strictly as prescribed by your doctor or as directed on the label."
                }
            else:
                # 2. Fallback to Gemini AI for accurate medicine info
                model = get_gemini_model()
                if not model:
                    error = "Medicine not found in database and GEMINI_API_KEY is missing."
                else:
                    try:
                        prompt = f"""
You are a reliable medical information assistant. Provide clear, accurate, easy-to-understand educational details about the medicine: "{query}".
Respond ONLY with valid JSON (no markdown, no extra text) using these exact keys:
{{
  "name": "Full medicine name (generic/brand if applicable)",
  "uses": "Clear explanation of what it is commonly used for",
  "how_to_use": "General guidance on taking it safely (do NOT give a personalized prescription)",
  "side_effects": "Common and rare side effects",
  "safety_info": "Who should be careful, warnings, pregnancy/liver/kidney cautions",
  "interactions": "Important drug, food, or alcohol interactions"
}}
"""
                        resp = model.generate_content(prompt)
                        data = parse_ai_json(resp.text)
                        data["source"] = "AI Verified Info"
                        result = data
                    except Exception:
                        error = "Could not fetch details for this medicine. Please check the spelling and try again."

    return render_template(
        "patient/medicines.html",
        quick_medicines=quick_medicines,
        query=query,
        result=result,
        error=error
    )


@medicines_bp.route("/analyze-image", methods=["POST"])
@login_required
def analyze_medicine_image():
    if "image" not in request.files:
        return jsonify({"error": "No image uploaded."}), 400

    file = request.files["image"]
    if not file or file.filename == "":
        return jsonify({"error": "Please select a medicine image first."}), 400

    model = get_gemini_model()
    if not model:
        return jsonify({"error": "GEMINI_API_KEY is not configured on the server."}), 500

    try:
        img = Image.open(file.stream).convert("RGB")
        prompt = """
Carefully examine this image of a medicine (tablet strip, box, syrup bottle, or label).
Identify the exact medicine name/active ingredients printed on it.
If the image is unclear or not a medicine, clearly say so in the "name" field.
Respond ONLY with valid JSON (no markdown, no extra text) using these exact keys:
{
  "name": "Medicine name and strength printed on the pack",
  "uses": "What this medicine is commonly used for",
  "how_to_use": "General safe usage guidance (always advise consulting a doctor/pharmacist)",
  "side_effects": "Common and important side effects",
  "safety_info": "Warnings, precautions, and who should avoid it",
  "interactions": "Key drug, food, or alcohol interactions"
}
"""
        resp = model.generate_content([prompt, img])
        data = parse_ai_json(resp.text)
        data["source"] = "AI Image Scan"
        return jsonify(data)
    except Exception:
        return jsonify({"error": "Could not read this image. Please upload a clear, well-lit photo of the medicine label."}), 500