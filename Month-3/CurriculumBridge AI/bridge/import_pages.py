from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

import json

from .knowledge_imports import execute_import, parse_payload, review_import, stage_import
from .models import CurriculumImportBatch
from .services import WorkflowError, audit
from .views import role


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def import_page(request, pk=None):
    if role(request.user) != 'coordinator':
        raise PermissionDenied
    batch = get_object_or_404(CurriculumImportBatch, pk=pk) if pk else None
    raw, error = '', ''
    if request.method == 'POST':
        try:
            if batch is None:
                raw = request.POST.get('metadata', '')
                try:
                    data = parse_payload(raw)
                except WorkflowError:
                    audit(request.user, 'curriculum.import.validation_failed', 'curriculum-import')
                    raise
                batch = stage_import(data, request.user)
            elif request.POST.get('operation') == 'review':
                review_import(batch.pk, request.user, request.POST.get('decision'), request.POST.get('note'))
            elif request.POST.get('operation') == 'import':
                execute_import(batch.pk, request.user)
            else:
                raise WorkflowError('Invalid import action')
            return redirect('curriculum-import-detail', pk=batch.pk)
        except WorkflowError as exc:
            error = str(exc)
            if batch:
                batch.refresh_from_db()
    source = batch.source_snapshot if batch else None
    return render(request, 'bridge/import_review.html', {
        'lang': request.session.get('language', 'en'), 'batch': batch, 'raw': raw, 'error': error,
        'source': source,
        'payload_json': json.dumps(batch.payload, ensure_ascii=False, indent=2) if batch else '',
        'batches': CurriculumImportBatch.objects.order_by('-id')[:50] if not batch else (),
    })
