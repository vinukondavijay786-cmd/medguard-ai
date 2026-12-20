import os
import json
import re
from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required
from PIL import Image
from models import Medicine
import google.generativeai as genai

medicines_bp = Blueprint("medicines", __name__, url_prefix="/medicines")

MODEL_CANDIDATES = [
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
]


def configure_gemini():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return False
    genai.configure(api_key=api_key)
    return True


def parse_ai_json(raw_text):
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty AI response")
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def call_gemini_json(contents):
    if not configure_gemini():
        raise RuntimeError("GEMINI_API_KEY is not configured")

    last_error = None
    for model_name in MODEL_CANDIDATES:
        try:
            model = genai.GenerativeModel(
                model_name,
                generation_config={"response_mime_type": "application/json"},
            )
            resp = model.generate_content(contents)
            return parse_ai_json(resp.text)
        except Exception as e:
            last_error = e
            print(f"[Medicines AI] {model_name} failed:", e)
            continue

    raise last_error or RuntimeError("All AI models failed")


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
            # 1. Local database check first
            db_med = Medicine.query.filter(Medicine.name.ilike(f"%{query}%")).first()
            if db_med:
                result = {
                    "name": db_med.name,
                    "source": "Database",
                    "uses": db_med.uses,
                    "how_to_use": "Take strictly as prescribed by your doctor or as directed on the label.",
                    "side_effects": db_med.side_effects,
                    "safety_info": db_med.safety_info,
                    "interactions": db_med.interactions,
                }
            else:
                # 2. Gemini AI lookup for any real medicine (including Indian brands like Dolo 650)
                prompt = f"""
You are a reliable medical information assistant.
Check whether "{query}" is a real medicine, tablet, syrup, ointment, or well-known pharmaceutical brand (including Indian brand names like Dolo 650, Crocin, Azithral, Pan 40, etc.).

Respond ONLY with valid JSON using these exact keys:
{{
  "found": true,
  "name": "Full medicine name and active ingredient",
  "uses": "Clear explanation of what it is commonly used for",
  "how_to_use": "General safe usage guidance (do NOT give a personalized prescription)",
  "side_effects": "Common and important side effects",
  "safety_info": "Warnings, precautions, pregnancy/liver/kidney cautions",
  "interactions": "Important drug, food, or alcohol interactions"
}}

If "{query}" is NOT a real medicine or is gibberish/unknown, return:
{{
  "found": false,
  "name": "",
  "uses": "",
  "how_to_use": "",
  "side_effects": "",
  "safety_info": "",
  "interactions": ""
}}
"""
                try:
                    data = call_gemini_json(prompt)
                    if not data.get("found"):
                        error = f'Medicine "{query}" not found. Please check the spelling and try again.'
                    else:
                        data["source"] = "AI Verified Info"
                        result = data
                except Exception as e:
                    print("[Medicines Search Error]:", e)
                    error = "Could not connect to AI service right now. Please check GEMINI_API_KEY and try again."

    return render_template(
        "patient/medicines.html",
        quick_medicines=quick_medicines,
        query=query,
        result=result,
        error=error,
    )


@medicines_bp.route("/analyze-image", methods=["POST"])
@login_required
def analyze_medicine_image():
    if "image" not in request.files:
        return jsonify({"error": "No image uploaded."}), 400

    file = request.files["image"]
    if not file or file.filename == "":
        return jsonify({"error": "Please select a medicine image first."}), 400

    try:
        img = Image.open(file.stream).convert("RGB")
        prompt = """
Carefully examine this image. Determine if it shows a real medicine (tablet strip, box, syrup bottle, ointment tube, or prescription label).
If it IS a medicine and you can identify it, respond ONLY with valid JSON:
{
  "found": true,
  "name": "Medicine name, brand, and strength printed on the pack",
  "uses": "What this medicine is commonly used for",
  "how_to_use": "General safe usage guidance (always advise consulting a doctor/pharmacist)",
  "side_effects": "Common and important side effects",
  "safety_info": "Warnings, precautions, and who should avoid it",
  "interactions": "Key drug, food, or alcohol interactions"
}

If the image is NOT a medicine or the label is completely unreadable, return:
{
  "found": false,
  "name": "",
  "uses": "",
  "how_to_use": "",
  "side_effects": "",
  "safety_info": "",
  "interactions": ""
}
"""
        data = call_gemini_json([prompt, img])
        if not data.get("found"):
            return jsonify({"error": "Medicine not found in this image. Please upload a clear photo of the medicine label."}), 404

        data["source"] = "AI Image Scan"
        return jsonify(data)
    except Exception as e:
        print("[Medicines Image Error]:", e)
        return jsonify({"error": "Could not analyze image right now. Please try again."}), 500