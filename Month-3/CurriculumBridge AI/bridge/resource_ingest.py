"""Validated metadata import. Files and copyrighted content are never ingested."""
import json
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from .models import LearningResource
from .resource_library import ResourceForm, save_subject_tags
from .subjects import SUBJECTS, subject_id
from .services import audit
from .views import role

FIELDS = set(ResourceForm.Meta.fields) | {"extra_subjects"}
IDENTITY = ('title','board','grade','subject','edition','language')


def validate_rows(raw, lock=False):
    if len(raw.encode('utf-8')) > 128000:
        raise ValueError('Metadata exceeds 128 KB.')
    rows = json.loads(raw)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
        raise ValueError('Provide 1–100 metadata records.')
    prepared, seen = [], set()
    for n, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) - FIELDS or any(not isinstance(v, str) for v in row.values()):
            raise ValueError(f'Row {n}: unknown fields or invalid values.')
        row = dict(row)
        sid = subject_id(row.get('subject', ''))
        if not sid:
            raise ValueError(f'Row {n}: unknown subject.')
        row['subject'] = SUBJECTS[sid]
        key = tuple(row.get(k, '').strip().casefold() for k in IDENTITY)
        if key in seen:
            raise ValueError(f'Row {n}: duplicate scope in import.')
        seen.add(key)
        lookup = {k + '__iexact': row.get(k, '').strip() for k in IDENTITY}
        qs = LearningResource.objects.select_for_update() if lock else LearningResource.objects.all()
        matches = list(qs.filter(**lookup)[:2])
        if len(matches) > 1:
            raise ValueError(f'Row {n}: ambiguous existing scope.')
        existing = matches[0] if matches else None
        previous = {k: getattr(existing, k) for k in ResourceForm.Meta.fields} if existing else None
        previous_tags = set(existing.subjects.values_list('code', flat=True)) if existing else set()
        form = ResourceForm(row, instance=existing)
        if not form.is_valid():
            raise ValueError(f'Row {n}: {form.errors.as_text()}')
        values = {k: form.cleaned_data.get(k) for k in ResourceForm.Meta.fields}
        if previous and (any(previous[k] != v for k, v in values.items()) or previous_tags != set(form.cleaned_data['subject_codes'])):
            raise ValueError(f'Row {n}: existing scope has different metadata; review separately.')
        prepared.append((form, existing, sid))
    return prepared


@login_required
@require_http_methods(['GET','POST'])
def ingest(request):
    if role(request.user) != 'coordinator':
        raise PermissionDenied
    raw, result, error = '', None, ''
    if request.method == 'POST':
        raw = request.POST.get('metadata', '')
        action = request.POST.get('action')
        try:
            if action not in ('preview','commit'):
                raise ValueError('Choose preview or import.')
            with transaction.atomic():
                prepared = validate_rows(raw, lock=action == 'commit')
                result = [dict(title=f.cleaned_data['title'], exists=old is not None) for f, old, _ in prepared]
                if action == 'commit':
                    for form, existing, sid in prepared:
                        if existing:
                            continue
                        obj = form.save(commit=False)
                        obj.subject_id = sid
                        obj.subject = SUBJECTS[sid]
                        obj.created_by = request.user
                        obj.save()
                        save_subject_tags(obj, form.cleaned_data['subject_codes'])
                        audit(request.user, 'resource.submit', f'resource:{obj.pk}')
                    audit(request.user, 'resource.import', f'count:{len(prepared)}')
                    return redirect('resource-library')
        except (ValueError, IntegrityError) as exc:
            error = str(exc) if isinstance(exc, ValueError) else 'Conflicting scope; retry the preview.'
    return render(request, 'bridge/resource_ingest.html', {'raw': raw, 'result': result, 'error': error})
