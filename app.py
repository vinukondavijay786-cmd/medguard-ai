import os
from dotenv import load_dotenv

load_dotenv()

from flask import Flask, redirect, url_for
from flask_login import LoginManager, current_user
from config import Config
from models import db, User, HospitalDetail, Medicine
from routes.auth import auth_bp
from routes.main import main_bp
from routes.chat import chat_bp
from routes.reports import reports_bp
from routes.appointments import appointments_bp
from routes.medicines import medicines_bp
from routes.voice_sos import voice_sos_bp
from routes.admin import admin_bp
from routes.doctor import doctor_bp
from routes.hospitals import hospitals as hospitals_bp

def seed_medicines():
    if Medicine.query.count() == 0:
        samples = [
            Medicine(
                name='Paracetamol (Acetaminophen)',
                uses='Commonly used for mild to moderate pain relief (headaches, body aches) and reducing fever.',
                side_effects='Generally well-tolerated; rare side effects include nausea or allergic skin rash.',
                safety_info='Avoid exceeding the recommended daily limit, as high doses can cause severe liver damage. Avoid alcohol while taking it.',
                interactions='Check combination cold/flu medicines to avoid accidental double dosing with acetaminophen.'
            ),
            Medicine(
                name='Cetirizine',
                uses='An antihistamine used to relieve allergy symptoms such as sneezing, runny nose, and itchy eyes.',
                side_effects='Mild drowsiness, dry mouth, fatigue, or headache.',
                safety_info='Use caution when driving or operating machinery if it causes sleepiness.',
                interactions='May increase drowsiness when combined with alcohol or sedative medications.'
            ),
            Medicine(
                name='Ibuprofen',
                uses='A nonsteroidal anti-inflammatory drug (NSAID) used for pain, inflammation, swelling, and fever.',
                side_effects='Stomach upset, heartburn, nausea, or dizziness.',
                safety_info='Usually taken with food or milk to protect the stomach lining. Consult a doctor if you have kidney or stomach ulcer history.',
                interactions='Avoid combining with other NSAIDs (like aspirin or naproxen) unless directed by a doctor.'
            )
        ]
        db.session.add_all(samples)
        db.session.commit()

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(os.path.join(app.root_path, 'instance'), exist_ok=True)

    db.init_app(app)

    login_manager = LoginManager()
    login_manager.login_view = 'auth.login'
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(appointments_bp)
    app.register_blueprint(medicines_bp)
    app.register_blueprint(voice_sos_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(doctor_bp)
    app.register_blueprint(hospitals_bp)

    with app.app_context():
        db.create_all()
        if not HospitalDetail.query.first():
            db.session.add(HospitalDetail())
            db.session.commit()
        seed_medicines()

    @app.route('/')
    def home():
        if current_user.is_authenticated:
            return redirect(url_for('main.dashboard_redirect'))
        return redirect(url_for('auth.login'))

    return app

# Exposed at top level for Gunicorn on Render
app = create_app()

if __name__ == '__main__':
    app.run(debug=True)