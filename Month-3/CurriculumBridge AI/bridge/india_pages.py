from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .india_models import IndiaAuthority, IndiaJurisdiction, IndiaSourceScope, IndiaBoardReference
from .models import Profile
from .views import role


@login_required
@never_cache
@require_GET
def india_catalogue(request):
    if role(request.user) not in (Profile.Role.TEACHER, Profile.Role.COORDINATOR):
        raise PermissionDenied
    query = request.GET.get('q', '').strip()[:100]
    code = request.GET.get('jurisdiction', '')
    authority_id = request.GET.get('authority', '')
    jurisdictions = list(IndiaJurisdiction.objects.annotate(
        listing_count=Count('listings', distinct=True),
        reference_count=Count('board_references', distinct=True),
        scope_count=Count('indiasourcescope', distinct=True),
        outcome_count=Count('indiasourcescope__catalogue_entry__outcomes', filter=Q(indiasourcescope__catalogue_entry__is_current=True), distinct=True)).order_by('kind', 'name'))
    selected = next((j for j in jurisdictions if j.code == code), None)
    authorities = IndiaAuthority.objects.all().order_by('level', 'name')
    regional = authorities.filter(listings__jurisdiction=selected).distinct() if selected else authorities.none()
    national = authorities.filter(level='national')
    scopes = IndiaSourceScope.objects.select_related('authority', 'jurisdiction', 'catalogue_entry')
    if query:
        scopes = scopes.filter(Q(authority__name__icontains=query) | Q(subject__icontains=query) |
            Q(local_stage__icontains=query) | Q(edition__icontains=query) | Q(language__icontains=query) |
            Q(jurisdiction__name__icontains=query))
    if query.casefold() in ('samacheer', 'samacheer kalvi'):
        scopes = IndiaSourceScope.objects.select_related('authority', 'jurisdiction', 'catalogue_entry').filter(
            notes__icontains='Samacheer Kalvi')
    if selected:
        scopes = scopes.filter(Q(jurisdiction=selected) | Q(jurisdiction__isnull=True))
    if authority_id.isascii() and authority_id.isdigit() and len(authority_id) < 12:
        scopes = scopes.filter(authority_id=int(authority_id))
    elif authority_id:
        scopes = scopes.none()
    return render(request, 'bridge/india_catalogue.html', {
        'lang': request.session.get('language', 'en'), 'jurisdictions': jurisdictions,
        'references': IndiaBoardReference.objects.filter(jurisdiction=selected).select_related('authority') if selected else [],
        'selected': selected, 'regional': regional, 'national': national, 'scopes': scopes,
        'authority_id': authority_id, 'authorities': authorities, 'query': query, 'state_count': 28, 'territory_count': 8,
        'listed_count': sum(bool(j.listing_count) for j in jurisdictions),
    })

from django.db import transaction
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from .india_models import IndiaScopeReview
from .services import audit


@login_required
@require_POST
@transaction.atomic
def review_india_scope(request, pk):
    if role(request.user) != Profile.Role.COORDINATOR:
        raise PermissionDenied
    scope = get_object_or_404(IndiaSourceScope.objects.select_for_update(), pk=pk)
    decision = request.POST.get('decision')
    note = request.POST.get('note', '').strip()
    if scope.review_status != 'pending' or decision not in ('reviewed', 'rejected') or not 1 <= len(note) <= 500:
        messages.error(request, 'Review could not be saved. Check the decision and note.')
        return redirect('india-catalogue')
    IndiaScopeReview.objects.create(scope=scope, reviewer=request.user, decision=decision, note=note)
    scope.review_status = decision
    scope.save(update_fields=['review_status'])
    audit(request.user, 'india.scope_review', f'india_scope:{scope.pk}')
    messages.success(request, 'Source review saved.')
    return redirect('india-catalogue')
