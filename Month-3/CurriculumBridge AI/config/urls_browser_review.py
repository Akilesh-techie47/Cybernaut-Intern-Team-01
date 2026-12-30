"""Development-only viewport harness for isolated synthetic review."""
from django.http import HttpResponse
from django.urls import path
from .settings import BASE_DIR
from .urls import urlpatterns as app_patterns


def viewport_review(request):
    return HttpResponse((BASE_DIR / 'scripts' / 'viewport_review.html').read_text(encoding='utf-8'))


urlpatterns = [path('viewport-review', viewport_review), *app_patterns]
