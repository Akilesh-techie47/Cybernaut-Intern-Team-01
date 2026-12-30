from django.utils import translation
from .languages import LANGUAGE_CODES


class SessionLanguageMiddleware:
    """Use the explicit session preference, without guessing a learner's language."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        code = request.session.get('language', 'en')
        if code not in LANGUAGE_CODES:
            code = 'en'
        request.LANGUAGE_CODE = code
        with translation.override(code):
            return self.get_response(request)

from django.contrib.auth.views import LoginView


class LocalizedLoginView(LoginView):
    def form_valid(self, form):
        response = super().form_valid(form)
        user = self.request.user
        if 'language' not in self.request.session and getattr(getattr(user, 'profile', None), 'role', '') == 'student':
            code = getattr(getattr(user, 'learnerprofile', None), 'language', 'en')
            self.request.session['language'] = code if code in LANGUAGE_CODES else 'en'
        return response
