"""
EventSync — Flask Application Factory.

Creates and configures the Flask app with extensions, blueprints,
and core settings. See EventSync_MASTER_DEVELOPMENT.md for full spec.
"""

from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request

import os

from .config import (
    Config,
    DevelopmentConfig,
    ProductionConfig,
    TestingConfig,
    production_config_problems,
)
from .extensions import db, login_manager, init_extensions


def resolve_config(config_object=None):
    """Pick the configuration class for this process.

    An explicit config object (used by tests and tooling) always wins.
    Otherwise ``EVENTSYNC_ENV`` selects development (default), testing or
    production configuration.
    """
    if config_object is not None:
        return config_object
    env = (os.environ.get('EVENTSYNC_ENV') or 'development').strip().lower()
    if env == 'production':
        return ProductionConfig
    if env == 'testing':
        return TestingConfig
    return DevelopmentConfig


def create_app(config_object=None):
    """Application factory: create and configure the Flask application."""
    app = Flask(__name__, template_folder='../templates', static_folder='static')
    app.config.from_object(resolve_config(config_object))

    # Fail fast on incomplete production configuration. Never substitute a
    # development secret or an implicit database location. Load both values
    # from the live process environment at creation time.
    if resolve_config(config_object) is ProductionConfig:
        problems = production_config_problems()
        if problems:
            raise RuntimeError(
                'Refusing to start EventSync in production mode: ' + ' '.join(problems)
            )
        app.config['SECRET_KEY'] = os.environ['SECRET_KEY']
        app.config['SQLALCHEMY_DATABASE_URI'] = os.environ['DATABASE_URL']

    # Initialize extensions with the app
    init_extensions(app)

    # Register blueprints
    register_blueprints(app)

    # Configure login manager
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'info'

    # Add template globals for the current year and project info
    app.jinja_env.globals['current_year'] = datetime.now(timezone.utc).year
    app.jinja_env.globals['project_name'] = 'EventSync'

    # Presentation-only template filters (never mutate data)
    register_template_filters(app)

    # Public landing page and friendly error pages
    register_public_routes(app)

    return app


def register_blueprints(app):
    """Register all application blueprints."""
    # Auth blueprint (login/logout)
    from .auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/auth')

    # Organizer blueprint
    from .organizer import organizer as organizer_blueprint
    app.register_blueprint(organizer_blueprint, url_prefix='/organizer')

    # Checker blueprint
    from .checker import checker as checker_blueprint
    app.register_blueprint(checker_blueprint, url_prefix='/checker')

    # Participant blueprint
    from .participant import participant as participant_blueprint
    app.register_blueprint(participant_blueprint, url_prefix='/participant')

    # API blueprint (live summary endpoint)
    from .api import api as api_blueprint
    app.register_blueprint(api_blueprint, url_prefix='/api')

    return app


def register_template_filters(app):
    """Register read-only datetime filters used by the redesigned UI."""

    def _as_utc_naive(value):
        if value is None:
            return None
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def _fmt(value, fmt):
        dt = _as_utc_naive(value)
        if dt is None:
            return '—'
        return dt.strftime(fmt)

    @app.template_filter('fmt_dt')
    def fmt_dt(value):
        return _fmt(value, '%b %d, %Y · %H:%M') + (' UTC' if value is not None else '')

    @app.template_filter('fmt_date')
    def fmt_date(value):
        return _fmt(value, '%b %d, %Y')

    @app.template_filter('fmt_time')
    def fmt_time(value):
        return _fmt(value, '%H:%M')

    @app.template_filter('fmt_datetime_input')
    def fmt_datetime_input(value):
        return _fmt(value, '%Y-%m-%dT%H:%M')

    @app.template_filter('initials')
    def initials(value):
        text = (value or '').strip()
        if not text:
            return 'ES'
        parts = [p for p in text.replace('_', ' ').replace('-', ' ').split() if p]
        if not parts:
            return text[:2].upper()
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()


def register_public_routes(app):
    """Register the public landing page, health check and error handlers."""

    @app.route('/')
    def index():
        """Public landing page. Authenticated users get a workspace link."""
        return render_template('landing.html')

    @app.route('/healthz')
    def healthz():
        """Lightweight health check for load balancers and hosting platforms."""
        return jsonify({'status': 'ok', 'service': 'eventsync'}), 200

    @app.errorhandler(404)
    def not_found(error):  # pragma: no cover - rendered through request cycle
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Resource not found'}), 404
        return render_template('errors/404.html'), 404

    # Production safety net: never expose tracebacks or internal exceptions.
    # Registered only outside testing so pytest keeps its normal behavior.
    if not app.config.get('TESTING'):
        @app.errorhandler(500)
        def internal_server_error(error):  # pragma: no cover - exercised via test client
            app.logger.exception('Unhandled server error')
            if request.path.startswith('/api/'):
                return jsonify({'error': 'Internal server error'}), 500
            return render_template('errors/500.html'), 500
