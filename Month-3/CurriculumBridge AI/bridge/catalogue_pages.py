"""Role-scoped catalogue views. No catalogue action changes learner plans."""
import json
from datetime import timedelta
import re
from urllib.parse import urlencode
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST
from .catalog_models import CatalogueEntry, CatalogueOutcome, CatalogueComparisonReview, CatalogueCuratorSuggestion, CAPABILITIES
from .catalogue import (import_entry, parse_json, review_entry, validate_entry, review_comparison,
                        revise_entry, entry_payload, review_absence, review_outcome, suggest_pair)
from .catalogue_comparison import comparison_rows
from .models import Profile
from .services import WorkflowError
from .views import role


def permitted(request):
    user_role = role(request.user)
    if user_role not in (Profile.Role.COORDINATOR, Profile.Role.TEACHER):
        raise PermissionDenied
    return user_role


def visible(user_role):
    qs = CatalogueEntry.objects.all()
    return qs if user_role == Profile.Role.COORDINATOR else qs.filter(is_current=True).exclude(review_status='rejected')


def coordinator_only(request):
    if permitted(request) != Profile.Role.COORDINATOR:
        raise PermissionDenied


def context(request, **kwargs):
    return dict(lang=request.session.get('language', 'en'), **kwargs)


@login_required
@never_cache
@require_http_methods(['GET'])
def catalogue(request):
    user_role = permitted(request)
    qs = visible(user_role).filter(is_current=True)
    fields = ('q', 'country', 'region', 'authority', 'programme', 'subject', 'local_stage',
              'stage_system', 'grade_year', 'language', 'edition', 'review_status', 'kind')
    filters = {k: request.GET.get(k, '').strip()[:120] for k in fields}
    if filters['q']:
        term = filters['q']
        qs = qs.filter(Q(programme__icontains=term) | Q(authority__icontains=term) |
                       Q(country__icontains=term) | Q(region__icontains=term) |
                       Q(subject__icontains=term) | Q(local_stage__icontains=term) | Q(edition__icontains=term))
    for k in fields[1:]:
        if filters[k] and k != 'grade_year':
            qs = qs.filter(**{k + '__iexact': filters[k]})
    error = ''
    if filters['grade_year']:
        value = filters['grade_year']
        if not value.isascii() or not value.isdigit() or len(value) > 2 or int(value) > 20:
            error = 'Enter a local stage number from 0 to 20.'
            qs = qs.none()
        else:
            qs = qs.filter(stage_start__lte=int(value), stage_end__gte=int(value))
    entries = list(qs.annotate(annotation_count=Count('outcomes')).order_by('country', 'region', 'programme', 'local_stage', 'edition'))
    return render(request, 'bridge/catalogue.html', context(request, entries=entries, filters=filters, error=error,
        kinds=CatalogueEntry.Kind.choices, statuses=CatalogueEntry.Review.choices,
        stage_systems=CatalogueEntry._meta.get_field('stage_system').choices,
        coordinator=user_role == Profile.Role.COORDINATOR))


@login_required
@never_cache
@require_http_methods(['GET'])
def detail(request, pk):
    user_role = permitted(request)
    entry = get_object_or_404(visible(user_role).prefetch_related('outcomes__annotation_review'), pk=pk)
    capabilities = [(k, entry.availability.get(k, 'unknown')) for k in CAPABILITIES]
    from .models import LearningOutcome
    coordinator = user_role == Profile.Role.COORDINATOR
    targets = LearningOutcome.objects.filter(concept__curriculum__synthetic=True).select_related(
        'concept__curriculum').order_by('concept__curriculum__board', 'concept__code', 'code') if coordinator else []
    return render(request, 'bridge/catalogue_detail.html', context(request, entry=entry, capabilities=capabilities,
        coordinator=coordinator, reference_targets=targets))


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def edit(request, pk=None):
    coordinator_only(request)
    entry = get_object_or_404(CatalogueEntry, pk=pk) if pk else None
    raw, preview, error = '', None, ''
    if request.method == 'POST':
        try:
            if entry:
                review_entry(entry.pk, request.POST.get('decision'), request.POST.get('note'), request.user)
                return redirect('catalogue-detail', pk=entry.pk)
            raw = request.POST.get('metadata', '')
            data = parse_json(raw)
            operation = request.POST.get('operation')
            if operation == 'preview':
                validate_entry(data, request.user)
                preview = json.dumps(data, ensure_ascii=False, indent=2)
            elif operation == 'import':
                entry = import_entry(data, request.user)
                return redirect('catalogue-detail', pk=entry.pk)
            else:
                raise WorkflowError('Choose preview or import.')
        except WorkflowError as exc:
            error = str(exc)
    return render(request, 'bridge/catalogue_edit.html', context(request, entry=entry, raw=raw,
        preview=preview, error=error))


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def revise(request, pk):
    coordinator_only(request)
    entry = get_object_or_404(CatalogueEntry, pk=pk, is_current=True)
    raw = json.dumps(entry_payload(entry), ensure_ascii=False, indent=2)
    error, preview = '', None
    if request.method == 'POST':
        raw = request.POST.get('metadata', '')
        try:
            data = parse_json(raw)
            if request.POST.get('operation') == 'preview':
                validate_entry(data, request.user)
                preview = json.dumps(data, ensure_ascii=False, indent=2)
            elif request.POST.get('operation') == 'save':
                updated = revise_entry(entry.pk, data, request.user)
                return redirect('catalogue-detail', pk=updated.pk)
            else:
                raise WorkflowError('Choose preview or save.')
        except WorkflowError as exc:
            error = str(exc)
    return render(request, 'bridge/catalogue_revise.html', context(request, entry=entry, raw=raw, error=error, preview=preview))


@login_required
@never_cache
@require_http_methods(['GET'])
def compare(request):
    user_role = permitted(request)
    qs = visible(user_role).filter(is_current=True).prefetch_related('outcomes__annotation_review')
    error, selected, rows, suggestions = '', [], [], []
    if request.GET:
        ids = [request.GET.get('left', ''), request.GET.get('right', '')]
        if not all(x.isascii() and x.isdigit() and len(x) <= 10 for x in ids) or ids[0] == ids[1]:
            error = 'Choose two different catalogue entries.'
        else:
            found = {str(e.pk): e for e in qs.filter(pk__in=ids)}
            if any(x not in found for x in ids):
                error = 'A selected entry is unavailable.'
            else:
                selected = [found[x] for x in ids]
                if selected[0].subject.casefold() != selected[1].subject.casefold():
                    error, selected = 'Choose entries for the same subject.', []
    if selected:
        left, right = selected
        rows = comparison_rows(left, right)
        reviews = {(r.left_id, r.right_id): r for r in CatalogueComparisonReview.objects.filter(
            left__entry__in=selected, right__entry__in=selected)}
        for a in left.outcomes.all():
            for b in right.outcomes.all():
                if a.language != b.language:
                    continue
                overlap = set(re.findall(r'[^\W\d_]+', a.summary.casefold())) & set(re.findall(r'[^\W\d_]+', b.summary.casefold()))
                pair = tuple(sorted((a.pk, b.pk)))
                if overlap or pair in reviews:
                    suggestions.append(dict(a=a, b=b, overlap=sorted(overlap), review=reviews.get(pair),
                        can_review=user_role == 'coordinator' and all(e.usable_for_review for e in selected)))
        suggestions.sort(key=lambda x: -len(x['overlap']))
    curated = []
    if selected:
        curated = list(CatalogueCuratorSuggestion.objects.filter(
            left__entry__in=selected, right__entry__in=selected).select_related('left__entry', 'right__entry', 'created_by'))
    sides = [(selected[0], selected[1], rows[0]), (selected[1], selected[0], rows[1])] if selected else []
    return render(request, 'bridge/catalogue_compare.html', context(request, entries=qs.order_by('subject', 'programme', 'local_stage'),
        selected=selected, error=error, suggestions=suggestions[:100], sides=sides, curated=curated,
        sparse=bool(selected and (any(len(group) < 2 for group in rows)
                     or not any(item['matches'] for item in rows[0]))),
        different_versions=bool(selected and selected[0].edition != selected[1].edition),
        can_suggest=bool(user_role == 'coordinator' and selected and all(e.review_status != 'rejected' for e in selected)),
        can_confirm=bool(user_role == 'coordinator' and selected and all(e.usable_for_review for e in selected)),
        can_record_absence=bool(user_role == 'coordinator' and selected and all(e.usable_for_review for e in selected))))


@login_required
@never_cache
@require_http_methods(['GET'])
def coverage(request):
    qs = visible(permitted(request)).filter(is_current=True)
    dimensions = []
    for field in ('country', 'region', 'kind', 'authority', 'programme', 'subject', 'local_stage', 'stage_system',
                  'language', 'edition', 'source_url', 'review_status', 'content_scope'):
        dimensions.append((field, list(qs.values(field).annotate(total=Count('id', distinct=True),
            with_outcomes=Count('id', filter=Q(outcomes__isnull=False), distinct=True)).order_by(field))))
    return render(request, 'bridge/catalogue_coverage.html', context(request, total=qs.count(),
        with_outcomes=qs.filter(outcomes__isnull=False).distinct().count(),
        reviewed_scope=qs.filter(content_scope='reviewed_scope', review_status='reviewed').count(),
        stale=qs.filter(checked_on__lt=timezone.localdate() - timedelta(days=365)).count(),
        outdated=qs.filter(effective_to__lt=timezone.localdate()).count(),
        dimensions=dimensions, capabilities=[(k, [(v, qs.filter(**{'availability__' + k: v}).count())
          for v in ('available', 'not_found', 'unknown')]) for k in CAPABILITIES]))


@login_required
@never_cache
@require_POST
def comparison_review(request):
    coordinator_only(request)
    try:
        ids = [request.POST.get(k, '') for k in ('left', 'right')]
        if not all(x.isascii() and x.isdigit() and len(x) <= 10 for x in ids) or ids[0] == ids[1]:
            raise WorkflowError('Choose two different catalogue entries.')
        outcome_fields = ('outcome', 'target') if request.POST.get('action') == 'absence' else ('left_outcome', 'right_outcome')
        if not all((value := request.POST.get(k, '')).isascii() and value.isdigit() and len(value) <= 10
                   for k in outcome_fields):
            raise WorkflowError('Choose valid outcome and entry identifiers.')
        if request.POST.get('action') == 'absence':
            source = CatalogueOutcome.objects.filter(pk=request.POST.get('outcome')).values_list('entry_id', flat=True).first()
            target = request.POST.get('target')
            if {str(source), str(target)} != set(ids):
                raise WorkflowError('The outcome and target must belong to the selected entries.')
            review_absence(request.POST.get('outcome'), request.POST.get('target'),
                           request.POST.get('locator'), request.POST.get('note'), request.user)
        else:
            pairs = list(CatalogueOutcome.objects.filter(pk__in=[
                request.POST.get('left_outcome'), request.POST.get('right_outcome')]).values_list('entry_id', flat=True))
            if {str(pk) for pk in pairs} != set(ids):
                raise WorkflowError('The outcomes must belong to the selected entries.')
            if request.POST.get('action') == 'suggest':
                suggest_pair(request.POST.get('left_outcome'), request.POST.get('right_outcome'),
                             request.POST.get('note'), request.user)
            else:
                review_comparison(request.POST.get('left_outcome'), request.POST.get('right_outcome'),
                                  request.POST.get('decision'), request.POST.get('note'), request.user)
        messages.success(request, 'Comparison review recorded.')
    except (WorkflowError, ValueError, TypeError, OverflowError) as exc:
        messages.error(request, str(exc))
    query = {k: request.POST.get(k, '') for k in ('left', 'right')}
    return redirect(reverse('catalogue-compare') + '?' + urlencode(query))



@login_required
@never_cache
@require_POST
def outcome_review(request, pk):
    coordinator_only(request)
    outcome = get_object_or_404(CatalogueOutcome, pk=pk)
    try:
        review_outcome(pk, request.POST.get('decision'), request.POST.get('note'), request.user)
        messages.success(request, 'Outcome review recorded.')
    except WorkflowError as exc:
        messages.error(request, str(exc))
    return redirect('catalogue-detail', pk=outcome.entry_id)
