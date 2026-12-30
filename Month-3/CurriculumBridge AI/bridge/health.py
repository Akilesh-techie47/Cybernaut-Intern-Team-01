from django.db import DatabaseError
from django.http import JsonResponse, HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import Curriculum
from .services import WorkflowError, call_ml


@never_cache
@require_GET
def live(request):
    return JsonResponse({'status': 'ok'})


@never_cache
@require_GET
def ready(request):
    try:
        Curriculum.objects.exists()
        if call_ml('/health') != {'status': 'ok'}:
            raise WorkflowError('Invalid service response')
    except (DatabaseError, WorkflowError):
        return JsonResponse({'status': 'unavailable'}, status=503)
    return JsonResponse({'status': 'ok'})


@require_GET
def favicon(request):
    # Browsers may request this fallback even when the SVG icon is declared.
    return HttpResponse(status=204)
