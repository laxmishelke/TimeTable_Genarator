from flask import Flask, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from config import Config

db = SQLAlchemy()
login_manager = LoginManager()

SUBJECT_COLORS = [
    '#6366f1','#8b5cf6','#06b6d4','#10b981','#f59e0b',
    '#ef4444','#ec4899','#14b8a6','#f97316','#84cc16'
]


def create_app(config_class=Config):
    print("[APP] Creating Flask instance...")
    app = Flask(__name__)
    print("[APP] Loading config...")
    app.config.from_object(config_class)

    print("[APP] Initializing database...")
    db.init_app(app)

    print("[APP] Initializing login manager...")
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    # ...
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'warning'

    # Custom Jinja2 filter
    @app.template_filter('subject_color')
    def subject_color_filter(index):
        return SUBJECT_COLORS[(int(index) - 1) % len(SUBJECT_COLORS)]

    print("[APP] Registering blueprints...")
    from app.auth import auth_bp
    from app.admin import admin_bp
    from app.teacher import teacher_bp
    from app.student import student_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(teacher_bp)
    app.register_blueprint(student_bp)
    print("[APP] Blueprints registered.")

    @app.route('/')
    def index():
        return redirect(url_for('auth.login'))

    return app
