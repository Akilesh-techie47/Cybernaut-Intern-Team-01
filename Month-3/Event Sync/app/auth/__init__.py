"""
EventSync — Auth Blueprint.

Handles login, logout, and access-denied routes.
"""

from flask import Blueprint, current_app, render_template, redirect, url_for, flash, request, abort
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models import User
from .forms import LoginForm

auth = Blueprint('auth', __name__)


@auth.route('/login', methods=['GET', 'POST'])
def login():
    """Role-aware login page."""
    if current_user.is_authenticated:
        # Already logged in, redirect based on role
        if current_user.role == 'organizer':
            return redirect(url_for('organizer.dashboard'))
        elif current_user.role == 'checker':
            return redirect(url_for('checker.dashboard'))
        elif current_user.role == 'participant':
            return redirect(url_for('participant.dashboard'))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        # Check if user exists, password is correct, and account is active
        if user and user.check_password(form.password.data) and user.is_active:
            login_user(user, form.remember.data)
            flash(f'Welcome back, {user.username}!', 'success')

            # Redirect based on role
            if user.role == 'organizer':
                return redirect(url_for('organizer.dashboard'))
            elif user.role == 'checker':
                return redirect(url_for('checker.dashboard'))
            elif user.role == 'participant':
                return redirect(url_for('participant.dashboard'))
        else:
            # Generic failure message - don't reveal if user exists
            flash('Invalid username or password.', 'danger')

    return render_template(
        'auth/login.html',
        form=form,
        current_user=current_user,
        show_demo_hints=current_app.config.get('SHOW_DEMO_HINTS', True),
    )


@auth.route('/logout', methods=['POST'])
@login_required
def logout():
    """Logout the current user."""
    user_name = current_user.username
    logout_user()
    flash(f'You have been logged out, {user_name}.', 'info')
    return redirect(url_for('auth.login'))


@auth.route('/denied')
def denied():
    """Permission-denied page."""
    return render_template('auth/denied.html', current_user=current_user)