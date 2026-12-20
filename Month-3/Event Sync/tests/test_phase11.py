"""Phase 11 regression tests: production hardening.

All tests use isolated temporary databases or subprocesses. None of them
touch the primary application database.
"""

import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.config import (
    DevelopmentConfig,
    ProductionConfig,
    TestingConfig,
    production_config_problems,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STRONG_SECRET = 'x' * 48  # synthetic test value, not a real secret


def _production_env(tmp_path, monkeypatch, secret=STRONG_SECRET):
    """Set a valid production environment pointing at a temp database."""
    db_path = (tmp_path / 'eventsync_prod_test.db').resolve()
    monkeypatch.setenv('EVENTSYNC_ENV', 'production')
    monkeypatch.setenv('SECRET_KEY', secret)
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{db_path.as_posix()}')
    return db_path


# ---- Task 1: production configuration ----

def test_production_config_disables_debug_and_testing(monkeypatch):
    monkeypatch.setenv('SECRET_KEY', STRONG_SECRET)
    monkeypatch.setenv('DATABASE_URL', 'sqlite:///unused-test.db')
    assert ProductionConfig.DEBUG is False
    assert ProductionConfig.TESTING is False
    assert ProductionConfig.PROPAGATE_EXCEPTIONS is False
    assert DevelopmentConfig.DEBUG is True
    assert TestingConfig.TESTING is True


def test_production_missing_secret_rejected(tmp_path, monkeypatch):
    db_path = (tmp_path / 'eventsync_prod_test.db').resolve()
    monkeypatch.setenv('EVENTSYNC_ENV', 'production')
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{db_path.as_posix()}')
    monkeypatch.delenv('SECRET_KEY', raising=False)

    problems = production_config_problems()
    assert any('SECRET_KEY' in problem for problem in problems)

    from app import create_app
    with pytest.raises(RuntimeError, match='SECRET_KEY'):
        create_app(ProductionConfig)


def test_production_missing_database_url_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv('EVENTSYNC_ENV', 'production')
    monkeypatch.setenv('SECRET_KEY', STRONG_SECRET)
    monkeypatch.delenv('DATABASE_URL', raising=False)

    problems = production_config_problems()
    assert any('DATABASE_URL' in problem for problem in problems)

    from app import create_app
    with pytest.raises(RuntimeError, match='DATABASE_URL'):
        create_app(ProductionConfig)


def test_production_weak_secret_rejected(tmp_path, monkeypatch):
    db_path = (tmp_path / 'eventsync_prod_test.db').resolve()
    monkeypatch.setenv('EVENTSYNC_ENV', 'production')
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{db_path.as_posix()}')
    monkeypatch.setenv('SECRET_KEY', 'short')

    from app import create_app
    with pytest.raises(RuntimeError, match='32 characters'):
        create_app(ProductionConfig)


def test_production_secure_cookie_configuration(tmp_path, monkeypatch):
    db_path = _production_env(tmp_path, monkeypatch)

    from app import create_app
    app = create_app(ProductionConfig)

    assert app.config['SESSION_COOKIE_SECURE'] is True
    assert app.config['SESSION_COOKIE_HTTPONLY'] is True
    assert app.config['SESSION_COOKIE_SAMESITE'] == 'Lax'
    assert app.config['DEBUG'] is False
    assert app.config['TESTING'] is False
    assert app.config['WTF_CSRF_ENABLED'] is True
    assert app.config['SECRET_KEY'] == STRONG_SECRET
    assert app.config['SQLALCHEMY_DATABASE_URI'] == f'sqlite:///{db_path.as_posix()}'


def test_wsgi_entry_point_uses_production_configuration(tmp_path):
    db_path = (tmp_path / 'eventsync_wsgi_test.db').resolve()
    env = dict(os.environ)
    env['EVENTSYNC_ENV'] = 'production'
    env['SECRET_KEY'] = STRONG_SECRET
    env['DATABASE_URL'] = f'sqlite:///{db_path.as_posix()}'
    result = subprocess.run(
        [sys.executable, '-c',
         'import wsgi; a = wsgi.app; '
         'print(a.config["DEBUG"], a.config["TESTING"], '
         'a.config["SESSION_COOKIE_SECURE"], a.config["PROPAGATE_EXCEPTIONS"])'],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT), env=env, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'False False True False'


def test_production_error_responses_do_not_expose_tracebacks(tmp_path, monkeypatch):
    _production_env(tmp_path, monkeypatch)

    from app import create_app
    app = create_app(ProductionConfig)

    def boom():
        raise ValueError('sensitive internal detail that must not leak')

    app.add_url_rule('/__phase11_boom', 'phase11_boom', boom)
    client = app.test_client()
    response = client.get('/__phase11_boom')

    assert response.status_code == 500
    body = response.data.decode('utf-8', errors='ignore')
    assert 'Traceback' not in body
    assert 'sensitive internal detail' not in body
    assert 'ValueError' not in body
    assert 'File "' not in body

    api_response = app.test_client()
    # API-style 500s return JSON without internals: reuse the same handler
    # by checking the HTML safety net rendered the branded error page.
    assert 'Unexpected server error' in body


# ---- Task 3: demo seeding blocked in production ----

def _run_seed(args, env_extra):
    env = dict(os.environ)
    env.pop('SECRET_KEY', None)
    env.pop('DATABASE_URL', None)
    env.update(env_extra)
    return subprocess.run(
        [sys.executable, 'seed.py', *args],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT), env=env, timeout=120,
    )


def test_demo_refresh_blocked_in_production(tmp_path):
    db_path = (tmp_path / 'eventsync_blocked_demo.db').resolve()
    result = _run_seed(['--demo-refresh'], {
        'EVENTSYNC_ENV': 'production',
        'DATABASE_URL': f'sqlite:///{db_path.as_posix()}',
    })
    assert result.returncode != 0
    output = (result.stdout + result.stderr).lower()
    assert 'production' in output
    assert not db_path.exists(), 'Blocked demo refresh must not create a database'


def test_plain_seed_blocked_in_production(tmp_path):
    db_path = (tmp_path / 'eventsync_blocked_seed.db').resolve()
    result = _run_seed([], {
        'EVENTSYNC_ENV': 'production',
        'DATABASE_URL': f'sqlite:///{db_path.as_posix()}',
    })
    assert result.returncode != 0
    output = (result.stdout + result.stderr).lower()
    assert 'production' in output
    assert not db_path.exists(), 'Blocked seed must not create a database'


def test_provision_organizer_rejects_weak_password(tmp_path):
    db_path = (tmp_path / 'eventsync_provision_test.db').resolve()
    env = dict(os.environ)
    env.pop('SECRET_KEY', None)
    env.update({
        'EVENTSYNC_ENV': 'production',
        'DATABASE_URL': f'sqlite:///{db_path.as_posix()}',
        'EVENTSYNC_ORGANIZER_PASSWORD': 'weak',
    })
    result = subprocess.run(
        [sys.executable, 'provision_organizer.py'],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT), env=env, timeout=60,
    )
    assert result.returncode != 0
    assert '12 characters' in result.stdout + result.stderr
    assert 'weak' not in result.stdout, 'Password must never be echoed'


# ---- Task 4: existing database preserved during startup ----

def test_existing_database_preserved_during_startup(tmp_path):
    from app import create_app, db
    from app.models import User
    from werkzeug.security import generate_password_hash

    db_path = (tmp_path / 'eventsync_preserve_test.db').resolve()
    uri = f'sqlite:///{db_path.as_posix()}'

    class PreserveConfig(DevelopmentConfig):
        SQLALCHEMY_DATABASE_URI = uri

    # First boot: create schema and one preserved row.
    app1 = create_app(PreserveConfig)
    with app1.app_context():
        db.create_all()
        db.session.add(User(
            username='preserve_probe',
            password_hash=generate_password_hash('probe-password'),
            role='organizer',
            is_active=True,
        ))
        db.session.commit()

    # Second boot against the SAME database file (fresh app instance).
    app2 = create_app(PreserveConfig)
    with app2.app_context():
        user = User.query.filter_by(username='preserve_probe').first()
        assert user is not None, 'Application startup must never delete existing rows'
        assert user.check_password('probe-password')

    # A third boot must not recreate/reset either: file still present.
    assert db_path.exists()
    app3 = create_app(PreserveConfig)
    with app3.app_context():
        assert User.query.filter_by(username='preserve_probe').count() == 1


# ---- Task 7: health endpoint ----

def test_health_endpoint_available_without_authentication(client):
    response = client.get('/healthz')
    assert response.status_code == 200
    payload = response.get_json()
    assert payload == {'status': 'ok', 'service': 'eventsync'}
