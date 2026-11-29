import os
import sys
import logging
from logging.handlers import RotatingFileHandler
from flask import Flask, render_template, jsonify
from dotenv import load_dotenv

load_dotenv()


def create_app(config_class=None):
    # Fix Windows console encoding
    if sys.platform == 'win32':
        import codecs
        sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
        sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')

    # Tentukan lokasi folder templates secara eksplisit
    template_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'templates'))

    app = Flask(__name__, template_folder=template_dir,
                static_folder=os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'static')))

    if config_class:
        app.config.from_object(config_class)
    else:
        app.config.from_mapping(
            SECRET_KEY=os.getenv('SECRET_KEY', 'dev-key-change-in-prod'),
            MAX_CONTENT_LENGTH=int(os.getenv('MAX_VIDEO_SIZE_MB', 500)) * 1024 * 1024,
            UPLOAD_FOLDER=os.getenv('INPUT_FOLDER', 'static/uploads'),
            OUTPUT_FOLDER=os.getenv('OUTPUT_FOLDER', 'static/outputs'),
            MODEL_PATH=os.getenv('MODEL_PATH', 'static/models/best.pt'),
            MODEL_PATH_PASSING=os.getenv('MODEL_PATH_PASSING', 'static/models/passing.pt'),
            STUBS_FOLDER=os.getenv('STUBS_FOLDER', 'static/stubs'),
            DEFAULT_FPS=int(os.getenv('DEFAULT_FPS', 30)),
            SQLALCHEMY_DATABASE_URI=os.getenv('SQLALCHEMY_DATABASE_URI', 'postgresql://postgres:Lacto13acillus@localhost:5432/Football_analysis'),
            SQLALCHEMY_TRACK_MODIFICATIONS=os.getenv('SQLALCHEMY_TRACK_MODIFICATIONS', 'False') == 'True',
        )

    # Init extensions
    from app.utils.extensions import db
    db.init_app(app)

    # Try server-style config
    try:
        app.config.from_prefixed_env()
    except Exception:
        pass

    # Init JobStore if it has init method
    try:
        from app.models.job import JobStore
        if hasattr(JobStore, 'init'):
            JobStore.init()
    except Exception:
        pass

    for folder in ['static/uploads', 'static/outputs', 'static/outputs/passing',
                    'static/outputs/heading', 'static/stubs', 'static/stubs/passing',
                    'static/stubs/heading', 'logs']:
        os.makedirs(folder, exist_ok=True)

    # Register blueprints — heading & dribbling (existing)
    try:
        from app.routes.heading import heading_bp
        app.register_blueprint(heading_bp)
    except ImportError:
        pass

    try:
        from app.routes.dribbling import dribbling_bp
        app.register_blueprint(dribbling_bp)
    except ImportError:
        pass

    # Register passing blueprint (NEW)
    from app.routes.passing import passing_bp
    app.register_blueprint(passing_bp)

    # Register total_result blueprint (DB-backed results)
    from app.routes.total_result_routes import total_result_bp
    app.register_blueprint(total_result_bp)

    # Register player_result blueprint (DB-backed per-player results)
    from app.routes.player_result_routes import player_result_bp
    app.register_blueprint(player_result_bp)

    from app.routes.footprint import footprint_bp
    app.register_blueprint(footprint_bp)

    # Register history blueprint (history dashboard API)
    from app.routes.history import history_bp
    app.register_blueprint(history_bp)

    from app.routes.manual_count import manual_count_bp
    app.register_blueprint(manual_count_bp)

    from app.routes.youtube import youtube_bp
    app.register_blueprint(youtube_bp)

    from app.routes.strava import strava_bp
    app.register_blueprint(strava_bp)

    from app.routes.polar import polar_bp
    app.register_blueprint(polar_bp)
    
    from app.routes.whoop import whoop_bp
    app.register_blueprint(whoop_bp)
    
    from app.routes.huawei import huawei_bp
    app.register_blueprint(huawei_bp)

    # Import models agar SQLAlchemy mengenali tabel
    from app.models.total_result import TotalResult  # noqa: F401
    from app.models.player_result import PlayerResult  # noqa: F401
    from app.models.footprint import Footprint  # noqa: F401
    
    # Integrasi Wearable Models
    from app.models.athlete import Athlete  # noqa: F401
    from app.models.daily_metrics import DailyMetrics  # noqa: F401
    from app.models.activity_log import ActivityLog  # noqa: F401

    # Route utama (web UI)
    @app.route('/')
    def index():
        return render_template('index.html')

    @app.route('/history')
    def history():
        return render_template('history.html')
        
    @app.route('/integrations')
    def integrations():
        from app.models.athlete import Athlete
        from app.models.activity_log import ActivityLog
        athletes = Athlete.query.all()
        activities = ActivityLog.query.order_by(ActivityLog.start_time.desc()).all()
        return render_template('integrations.html', athletes=athletes, activities=activities)

    @app.route('/api/health')
    def health():
        return jsonify({'status': 'ok', 'service': 'football-training-api'}), 200

    # Logging
    if not os.path.exists('logs'):
        os.mkdir('logs')

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO if app.debug else logging.WARNING)
    console_handler.setFormatter(logging.Formatter('%(levelname)s [%(name)s] %(message)s'))

    file_handler = RotatingFileHandler('logs/app.log', maxBytes=10*1024*1024, backupCount=5)
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s [%(name)s] %(pathname)s:%(lineno)d - %(message)s'))

    app.logger.setLevel(logging.DEBUG if app.debug else logging.INFO)
    app.logger.addHandler(console_handler)
    app.logger.addHandler(file_handler)

    logging.getLogger('werkzeug').setLevel(logging.INFO)
    logging.getLogger('ultralytics').setLevel(logging.WARNING)

    app.logger.info("Flask app initialized successfully")
    return app