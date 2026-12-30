from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from .models import Profile
from .india_models import IndiaAuthority, IndiaBoardListing, IndiaJurisdiction
from .india_registry_data import REGIONAL, STATES, TERRITORIES
from . import pages

class LearnerRegistration(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ('username',)

    def clean(self):
        data = super().clean()
        if data.get('password2'):
            from django.contrib.auth.password_validation import (
                MinimumLengthValidator, CommonPasswordValidator,
                NumericPasswordValidator, UserAttributeSimilarityValidator)
            validate_password(data['password2'], self.instance, [
                MinimumLengthValidator(12), CommonPasswordValidator(),
                NumericPasswordValidator(), UserAttributeSimilarityValidator()])
        return data

def limited(request):
    # Local cache throttle. Configure a shared cache at deployment for multiple workers.
    key = 'registration:' + request.META.get('REMOTE_ADDR', 'unknown')
    if cache.add(key, 1, 300):
        return False
    try:
        return cache.incr(key) > 8
    except ValueError:
        return True

@never_cache
@require_http_methods(['GET'])
def home(request):
    if request.user.is_authenticated:
        return pages.dashboard(request)
    return render(request, 'bridge/welcome.html', pages.language_context(request))

@never_cache
@require_http_methods(['GET', 'POST'])
def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = LearnerRegistration(request.POST or None)
    message = ''
    if request.method == 'POST':
        if limited(request):
            message = 'Too many attempts. Please try again in a few minutes.'
        elif form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save(commit=False)
                    user.is_staff = user.is_superuser = False
                    user.save()
                    Profile.objects.create(user=user, role=Profile.Role.STUDENT)
                return redirect('registration-done')
            except IntegrityError:
                message = 'Could not create the account. Try another username.'
        else:
            message = 'Could not create the account. Check your username and password requirements.'
    return render(request, 'bridge/register.html', {**pages.language_context(request),
        'form':form, 'registration_error':message})

@never_cache
@require_http_methods(['GET'])
def registration_done(request):
    return render(request, 'bridge/registration_done.html', pages.language_context(request))

@never_cache
@require_http_methods(['GET', 'POST'])
def guest_activity(request):
    answer = request.POST.get('answer') if request.method == 'POST' else None
    valid = answer in ('a', 'b', 'c')
    if valid:
        request.session['guest_activity_done'] = True
    return render(request, 'bridge/guest_activity.html', {**pages.language_context(request),
        'completed':valid, 'correct':answer == 'b', 'invalid':request.method == 'POST' and not valid})


@login_required
@never_cache
@require_http_methods(['GET'])
def student_demo(request):
    jurisdictions = list(IndiaJurisdiction.objects.order_by('name').values('pk', 'name'))
    using_reference_directory = not jurisdictions
    if using_reference_directory:
        jurisdictions = [{'pk': code, 'name': name} for code, name in
                         sorted((*STATES, *TERRITORIES), key=lambda entry: entry[1])]
    code = request.GET.get('jurisdiction', '')
    selected = next((item for item in jurisdictions if item['pk'] == code), None)
    regional = []
    if selected:
        if using_reference_directory:
            regional = [
                {'name': name, 'url': 'https://www.education.gov.in/sites/upload_files/mhrd/files/List_School_Boards.pdf'}
                for name in REGIONAL.get(code, ())
            ]
        else:
            regional = [
                {'name': listing.authority.name, 'url': listing.source_url}
                for listing in IndiaBoardListing.objects.filter(jurisdiction_id=code)
                .select_related('authority').order_by('authority__name')
            ]
    national = [
        {'name': authority.name, 'url': authority.evidence_url}
        for authority in IndiaAuthority.objects.filter(level='national', kind='board').order_by('name')
    ] or [
        {'name': 'CBSE', 'url': 'https://www.cbse.gov.in/'},
        {'name': 'CISCE', 'url': 'https://cisce.org/'},
        {'name': 'NIOS', 'url': 'https://www.nios.ac.in/'},
    ]
    return render(request, 'bridge/student_demo.html', {
        **pages.language_context(request),
        'jurisdictions': jurisdictions,
        'selected': selected,
        'regional': regional,
        'national': national,
        'using_reference_directory': using_reference_directory,
    })
