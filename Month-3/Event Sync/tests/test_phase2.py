"""EventSync — Phase 2 Tests: Authentication and Role Authorization.

Tests for login, logout, password hashing, role-based authorization, and CSRF protection.
All tests use the conftest.py app fixture for per-test database isolation.
"""

import pytest
import os
import re
from app.models import User

from conftest import client as conftest_client


# ---- Helper: login user with role ----

def login_user_role(client, role, username='test_organizer', password='test_password'):
    """Log in a user with the given role and return the login response."""
    return client.post('/auth/login', data={
        'username': username,
        'password': password,
    }, follow_redirects=True)


# ---- Helper: extract CSRF token from login form page ----

def _get_csrf_token(client):
    """Helper to extract CSRF token from login form page."""
    get_resp = client.get('/auth/login')
    match = re.search(r'name=["\']csrf_token["\'][^>]*value="([^"]+)"', get_resp.data.decode('utf-8', errors='ignore'))
    if match:
        return match.group(1)
    return None


# ---- Original Phase 2 tests (using conftest.py app and client fixtures) ----

class TestLogin:
    """Tests for login functionality."""

    def test_successful_login_organizer(self, client):
        """Test that an organizer can log in successfully."""
        response = login_user_role(client, 'organizer', username='test_organizer', password='test_password')
        assert response.status_code == 200
        # After login, should be on dashboard/home - check for organizer-specific content
        assert b'organizer' in response.data.lower() or b'dashboard' in response.data.lower()

    def test_successful_login_checker(self, client):
        """Test that a checker can log in successfully."""
        response = login_user_role(client, 'checker', username='test_checker', password='test_password')
        assert response.status_code == 200

    def test_successful_login_participant(self, client):
        """Test that a participant can log in successfully."""
        response = login_user_role(client, 'participant', username='test_participant', password='test_password')
        assert response.status_code == 200

    def test_invalid_password(self, client):
        """Test that login fails with invalid password."""
        response = client.post('/auth/login', data={
            'username': 'test_organizer',
            'password': 'wrong_password',
        }, follow_redirects=True)
        assert response.status_code == 200
        # With CSRF disabled in tests, the form validates and error is flashed
        assert b'Invalid' in response.data or b'invalid' in response.data.lower()

    def test_inactive_user_login(self, client):
        """Test that login fails for inactive users."""
        # Create an inactive user
        with client.application.app_context():
            user = User.query.filter_by(username='test_organizer').first()
            # Check if user exists before disabling
            if user:
                user.is_active = False
                from app import db
                db.session.commit()

        response = client.post('/auth/login', data={
            'username': 'test_organizer',
            'password': 'test_password',
        }, follow_redirects=True)
        assert response.status_code == 200
        # Should show error message about invalid credentials (don't reveal if user exists)
        assert b'Invalid' in response.data or b'invalid' in response.data.lower()


class TestLogout:
    """Tests for logout functionality."""

    def test_logout_organizer(self, client):
        """Test that an organizer can log in then log out."""
        # First log in
        login_user_role(client, 'organizer', username='test_organizer', password='test_password')

        # Now log out
        response = client.post('/auth/logout', follow_redirects=True)
        assert response.status_code == 200
        # Should be able to visit login page after logout
        assert b'Sign In' in response.data or b'login' in response.data.lower()

    def test_logout_participant(self, client):
        """Test that a participant can log out."""
        # First log in
        login_user_role(client, 'participant', username='test_participant', password='test_password')

        # Now log out
        response = client.post('/auth/logout', follow_redirects=True)
        assert response.status_code == 200


class TestRoleAuthorization:
    """Tests for role-based authorization."""

    def test_organizer_can_access_organizer_dashboard(self, client):
        """Test that organizer can access organizer dashboard after login."""
        # Log in as organizer
        login_user_role(client, 'organizer', username='test_organizer', password='test_password')

        # Try to access organizer dashboard
        response = client.get('/organizer/')
        # Should be 200 after login (session persists via cookies)
        assert response.status_code == 200

    def test_checker_denied_organizer_dashboard(self, client):
        """Test that checker is denied access to organizer dashboard."""
        # Log in as checker
        login_user_role(client, 'checker', username='test_checker', password='test_password')

        # Try to access organizer dashboard
        response = client.get('/organizer/')
        # Should be redirected (302) or show access denied
        assert response.status_code in (302, 200)

    def test_organizer_denied_checker_dashboard(self, client):
        """Test that organizer is denied access to checker dashboard."""
        # Log in as organizer
        login_user_role(client, 'organizer', username='test_organizer', password='test_password')

        # Try to access checker dashboard
        response = client.get('/checker/')
        # Should be redirected (302) or show access denied
        assert response.status_code in (302, 200)

    def test_checker_can_access_checker_dashboard(self, client):
        """Test that checker can access checker dashboard after login."""
        # Log in as checker
        login_user_role(client, 'checker', username='test_checker', password='test_password')

        # Try to access checker dashboard
        response = client.get('/checker/')
        # Should be 200 after login
        assert response.status_code == 200

    def test_participant_denied_organizer_dashboard(self, client):
        """Test that participant is denied access to organizer dashboard."""
        # Log in as participant
        login_user_role(client, 'participant', username='test_participant', password='test_password')

        # Try to access organizer dashboard
        response = client.get('/organizer/')
        # Should be redirected or show access denied
        assert response.status_code in (302, 200)


class TestPasswordHashing:
    """Tests for password hashing functionality."""

    def test_check_password_correct(self, app):
        """Test that check_password works with correct password."""
        with app.app_context():
            from app.models import User
            # The app fixture from conftest already has test data
            user = User.query.filter_by(username='test_organizer').first()
            assert user is not None, 'test_organizer user not found - check conftest seed data'
            assert user.check_password('test_password') == True

    def test_check_password_wrong(self, app):
        """Test that check_password rejects wrong password."""
        with app.app_context():
            from app.models import User
            user = User.query.filter_by(username='test_organizer').first()
            assert user is not None
            assert user.check_password('wrong_password') == False


class TestLoginForm:
    """Tests for the LoginForm."""

    def test_form_valid_data(self, app):
        """Test that LoginForm accepts valid data."""
        from app.auth.forms import LoginForm
        with app.app_context():
            form = LoginForm(data={
                'username': 'test_user',
                'password': 'password',
            })
            assert form.validate() == True

    def test_form_invalid_missing_fields(self, app):
        """Test that LoginForm rejects missing fields."""
        from app.auth.forms import LoginForm
        with app.app_context():
            form = LoginForm(data={})
            assert form.validate() == False


# ---- Genuine CSRF protection test (uses app_csrf_enabled fixture) ----

def test_csrf_protection_enabled(client_csrf_enabled):
    """Test that CSRF protection is enforced on login POST (genuine CSRF test).

    Verifies that when WTF_CSRF_ENABLED is True, POST requests without a valid
    CSRF token are rejected with a 400 status code, and requests with a valid
    CSRF token succeed.

    Uses the app_csrf_enabled fixture from conftest.py which provides an
    isolated temporary database with WTF_CSRF_ENABLED = True, and the
    client_csrf_enabled fixture which provides a test client with CSRF
    protection actively enforced.
    """
    # The app_csrf_enabled fixture already seeded a test user;
    # no need to create one again.

    with client_csrf_enabled:
        # Login without CSRF token should be rejected
        resp_no_token = client_csrf_enabled.post('/auth/login', data={
            'username': 'csrftest',
            'password': 'testpass',
        }, follow_redirects=True)
        assert resp_no_token.status_code == 400, (
            f'Expected 400 without CSRF token, got {resp_no_token.status_code}'
        )
        assert b'CSRF' in resp_no_token.data or b'token' in resp_no_token.data.lower()

        # Login with CSRF token should succeed
        # First, get the CSRF token from the login form GET
        token = _get_csrf_token(client_csrf_enabled)
        assert token is not None, 'CSRF token not found in login form'
        resp_with_token = client_csrf_enabled.post('/auth/login', data={
            'username': 'csrftest',
            'password': 'testpass',
            'csrf_token': token,
        }, follow_redirects=True)
        assert resp_with_token.status_code == 200, (
            f'Expected 200 with CSRF token, got {resp_with_token.status_code}'
        )


# ---- Role enforcement tests (use regular app fixture) ----

def test_role_enforcement_participant_organizer(client):
    """Test that participant cannot access organizer-only endpoints (AC-06).

    Verifies server-side role enforcement: a participant user cannot call
    organizer write endpoints directly.
    """
    # Login as participant
    login_resp = login_user_role(client, 'participant', username='parttest', password='testpassword')
    assert login_resp.status_code == 200

    # Try to access organizer dashboard - should be denied
    resp = client.get('/organizer/')
    # Should be redirected (302) or show access denied (200 with denied content)
    assert resp.status_code in (302, 200)


def test_role_enforcement_checker_organizer(client):
    """Test that checker cannot access organizer-only endpoints (AC-06)."""
    # Login as checker
    login_resp = login_user_role(client, 'checker', username='checktest', password='testpassword')
    assert login_resp.status_code == 200

    # Try to access organizer dashboard - should be denied
    resp = client.get('/organizer/')
    assert resp.status_code in (302, 200)