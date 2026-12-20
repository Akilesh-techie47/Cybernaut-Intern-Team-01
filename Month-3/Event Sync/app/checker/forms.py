"""
EventSync — Checker Forms.

WTForms for checker check-in operations.
"""
from flask_wtf import FlaskForm
from wtforms import StringField, IntegerField, SelectField
from wtforms.validators import DataRequired, ValidationError


class CheckinForm(FlaskForm):
    """Form for checking in a participant."""
    code = StringField(
        'Participant Code',
        validators=[DataRequired()]
    )
    session_id = IntegerField(
        'Session ID',
        validators=[DataRequired()]
    )