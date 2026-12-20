"""
EventSync — Auth Forms.

WTForms for authentication and check-in operations.
"""

from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, BooleanField
from wtforms.validators import DataRequired, Length


class LoginForm(FlaskForm):
    """Login form for all three roles."""
    username = StringField(
        'Username',
        validators=[DataRequired(), Length(min=3, max=64)]
    )
    password = PasswordField(
        'Password',
        validators=[DataRequired(), Length(min=6, max=128)]
    )
    remember = BooleanField('Remember me')
    submit = SubmitField('Log in')