import re
from urllib.parse import urlsplit
from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.core.paginator import Paginator
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods
from django.conf import settings
from .models import LearningResource, ResourceSubject, ResourceReviewEvent
from .languages import LANGUAGES
from .subjects import SUBJECTS, subject_id
from .services import audit
from .views import role

OFFICIAL_LINK_HOSTS = {
    'ncert.nic.in','www.ncert.nic.in','cbseacademic.nic.in','www.cbse.gov.in',
    'www.textbookcorp.tn.gov.in','textbookcorp.tn.gov.in','scert.kerala.gov.in',
    'ebooks.ebalbharati.in','books.ebalbharati.in','cse.ap.gov.in','samagrashiksha.ap.gov.in',
    'scert.telangana.gov.in','banglarshiksha.wb.gov.in','sekha-scert.wb.gov.in',
    'rajeduboard.rajasthan.gov.in','rajshaladarpan.rajasthan.gov.in','textbooks.karnataka.gov.in',
    'gsstb.gujarat.gov.in','scert.odisha.gov.in','diksha.gov.in',
}

def safe_link(url):
    # Directory URLs must be explicitly reviewed by the operator. Never deep-link files.
    try:
        u = urlsplit(url)
        if (u.scheme != 'https' or u.hostname not in OFFICIAL_LINK_HOSTS or
                u.username or u.password or u.port or u.fragment or u.query):
            return False
        if u.path.lower().endswith(('.pdf','.epub','.zip','.doc','.docx','.ppt','.pptx')):
            return False
        if u.hostname in ('ncert.nic.in','www.ncert.nic.in') and u.path not in ('','/','/textbook.php'):
            return False
        return url in settings.CB_RESOURCE_DIRECTORY_URLS
    except ValueError:
        return False

class ResourceForm(forms.ModelForm):
    class Meta:
        model = LearningResource
        fields = ['title','kind','board','jurisdiction','grade','subject','edition','language','summary','source_url','rights_basis','rights_reference','medium','term','programme','publisher','checked_on','source_access','visibility']
        widgets = {'summary': forms.Textarea(attrs={'rows': 3})}
    extra_subjects = forms.CharField(required=False, help_text='For bundles, list subject names separated by commas.')
    source_access = forms.ChoiceField(choices=[('directory','Publisher directory'),('original','Original content'),('licensed','Licensed content')])
    language = forms.ChoiceField(choices=LANGUAGES)
    medium = forms.ChoiceField(choices=[('en-ta','English / Tamil'), *LANGUAGES])
    def clean(self):
        data = super().clean()
        sid = subject_id(data.get('subject', ''))
        if not sid:
            self.add_error('subject', 'Choose a supported subject or known alias.')
        extras = [subject_id(v.strip()) for v in data.get('extra_subjects', '').split(',') if v.strip()]
        if any(not code or code == 'multiple-subjects' for code in extras):
            self.add_error('extra_subjects', 'Use supported subject names.')
        if sid == 'multiple-subjects' and len(set(extras)) < 2:
            self.add_error('extra_subjects', 'A bundle requires at least two distinct subjects.')
        data['subject_codes'] = sorted(set(extras + ([sid] if sid and sid != 'multiple-subjects' else [])))
        url = data.get('source_url')
        if url and not safe_link(url):
            self.add_error('source_url', 'Use an approved official HTTPS link.')
        access = data.get('source_access')
        basis = data.get('rights_basis')
        if access == 'directory' and (basis != 'link' or not data.get('publisher') or not data.get('checked_on')):
            raise ValidationError('Directory records require publisher, check date and link-only rights.')
        if access == 'original' and basis != 'original' or access == 'licensed' and basis != 'permission':
            raise ValidationError('The access type must match the rights declaration.')
        if data.get('checked_on'):
            from django.utils import timezone
            if data['checked_on'] > timezone.localdate():
                self.add_error('checked_on', 'Check date cannot be in the future.')
        if data.get('rights_basis') == 'link' and not url:
            self.add_error('source_url', 'Link-only records require an approved source link.')
        return data

def save_subject_tags(obj, codes):
    obj.subjects.set(ResourceSubject.objects.filter(code__in=codes))


@login_required
@require_http_methods(['GET','POST'])
def library(request):
    r = role(request.user)
    if r not in ('coordinator','teacher','student'):
        raise PermissionDenied
    if request.method == 'POST':
        if r != 'coordinator':
            raise PermissionDenied
        form = ResourceForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    obj = form.save(commit=False)
                    obj.subject_id = subject_id(obj.subject)
                    obj.subject = SUBJECTS[obj.subject_id]
                    obj.created_by = request.user
                    obj.save()
                    save_subject_tags(obj, form.cleaned_data['subject_codes'])
                    audit(request.user, 'resource.submit', f'resource:{obj.pk}')
                return redirect('resource-library')
            except IntegrityError:
                form.add_error(None, 'This resource scope already exists.')
    else:
        form = ResourceForm()
    qs = LearningResource.objects.all()
    if r != 'coordinator':
        qs = qs.filter(status='approved', visibility='public')
    # Build suggestions only from records this user may see. Pending/private
    # metadata must never leak through a filter or a result count.
    library_total = qs.count()
    drive_only = request.GET.get('drive') == '1'
    ready = qs.filter(status='approved', visibility='public', source_access='drive',
        drive_metadata__in_scope=True, drive_metadata__viewer_allowed=True,
        drive_metadata__classified_at__isnull=False, reviewed_by__isnull=False,
        drive_metadata__file_id__regex=r'^[A-Za-z0-9_-]{10,128}$').exclude(
            drive_metadata__viewer_permission_ref='')
    drive_count = ready.count()
    if drive_only:
        qs = ready
    subjects_ta = {'கணிதம்':'Mathematics','தமிழ்':'Tamil','அறிவியல்':'Science',
                   'சமூக அறிவியல்':'Social Science','ஆங்கிலம்':'English','இந்தி':'Hindi'}
    facets = {}
    for field in ('board','jurisdiction','grade','edition','language','medium','term','programme'):
        facets[field] = [v for v in qs.order_by(field).values_list(field, flat=True).distinct()[:150] if v]
    subject_codes = set(qs.exclude(subject_id='').values_list('subject_id', flat=True))
    subject_codes.update(ResourceSubject.objects.filter(resources__in=qs).values_list('code', flat=True))
    facets['subject'] = [label for code, label in SUBJECTS.items() if code in subject_codes]
    # Search vocabulary is independent of catalogue availability.
    language_codes = dict(zip(('english','hindi','telugu','tamil','malayalam','kannada','bengali','marathi','gujarati'),
                              ('en','hi','te','ta','ml','kn','bn','mr','gu')))
    language_codes.update({name.casefold(): code for code, name in LANGUAGES})
    examples = dict(subject=SUBJECTS.values(), board=['Tamil Nadu', 'CBSE'],
        grade=['5','6','7'], language=dict(LANGUAGES), medium=dict(LANGUAGES),
        programme=['Supplementary practice'], jurisdiction=['India','Tamil Nadu'],
        edition=['Original 1'], term=['Term 1','Term 2','Term 3'])
    for key, values in examples.items():
        if not facets[key]:
            facets[key] = list(values)
    labels = {'edition':'Edition / year', 'jurisdiction':'Country / state', 'language':'Content language',
              'medium':'Teaching medium', 'term':'Term', 'programme':'Programme', 'subject':'Subject', 'grade':'Grade', 'board':'Board'}
    for key in ('kind','board','jurisdiction','grade','subject','edition','language','medium','term','programme','status'):
        if key == 'status' and r != 'coordinator':
            continue
        value = request.GET.get(key, '')[:100].strip()
        if value:
            if key in ('language','medium'):
                value = language_codes.get(value.casefold(), value)
            grade = re.fullmatch(r'(?:(?:class|grade|standard|std) *?)?([1-9]|1[0-2])', value, re.I)
            if key == 'grade' and grade:
                number = grade.group(1)
                qs = qs.filter(Q(grade=number) | Q(grade__iexact='Class '+number)
                    | Q(grade__iexact='Standard '+number) | Q(grade__iexact='Grade '+number)
                    | Q(grade__iexact='Std '+number))
            elif key == 'subject':
                sid = subject_id(subjects_ta.get(value, value))
                qs = qs.filter(Q(subjects__code=sid) | Q(subject_id=sid)).distinct() if sid else qs.none()
            elif key == 'medium':
                v = value.casefold()
                qs = qs.filter(Q(medium__iexact=v) | Q(medium__istartswith=v+',') |
                    Q(medium__iendswith=','+v) | Q(medium__icontains=','+v+','))
            else:
                qs = qs.filter(**{key + '__iexact': value})

    q = request.GET.get('q','')[:100].strip()
    for word in q.split()[:10]:
        search = (Q(title__icontains=word) | Q(summary__icontains=word) | Q(board__icontains=word)
                  | Q(subject__icontains=word) | Q(grade__icontains=word) | Q(edition__icontains=word)
                  | Q(programme__icontains=word) | Q(jurisdiction__icontains=word) | Q(language__icontains=word))
        if word.casefold() in language_codes:
            search |= Q(language__iexact=language_codes[word.casefold()])
        sid = subject_id(subjects_ta.get(word, word))
        if sid:
            search |= Q(subjects__code=sid) | Q(subject_id=sid)
        qs = qs.filter(search).distinct()
    page = Paginator(qs.select_related('source_evidence','drive_metadata').prefetch_related('subjects').order_by('title','pk'), 25).get_page(request.GET.get('page'))
    from .demo_materials import has_demo_material
    from .private_resources import has_pdf_reader
    for item in page:
        item.has_demo_material = has_demo_material(item)
        item.has_pdf_reader = has_pdf_reader(item)
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'bridge/resource_library.html', {'resources': page, 'page': page, 'page_query': params.urlencode(),
        'form': form, 'coordinator': r == 'coordinator', 'library_total': library_total,
        'drive_count': drive_count, 'drive_only': drive_only,
        'has_filters': drive_only or any(request.GET.get(k) for k in ('q','kind','subject','board','grade','language','programme','jurisdiction','edition','medium','term')),
        'filters': [{'key':k, 'value':request.GET.get(k,''), 'label':labels[k], 'options':facets[k]} for k in
        ('subject','board','grade','language','programme','jurisdiction','edition','medium','term')], 'kinds': LearningResource.Kind.choices,
        'storage_enabled': bool(settings.CB_STORAGE_URL and settings.CB_STORAGE_BUCKET and settings.CB_STORAGE_SIGNING_KEY), 'subjects': SUBJECTS, 'selected_kind': request.GET.get('kind',''), 'q': q, 'lang': request.session.get('language','en')})

@login_required
@require_http_methods(['POST'])
def resource_review(request, pk):
    if role(request.user) != 'coordinator':
        raise PermissionDenied
    with transaction.atomic():
        obj = get_object_or_404(LearningResource.objects.select_for_update(), pk=pk)
        decision = request.POST.get('decision')
        note = request.POST.get('note','').strip()
        if obj.status != 'pending' or decision not in ('approved','rejected') or not 1 <= len(note) <= 500:
            raise PermissionDenied
        if obj.created_by_id == request.user.id:
            raise PermissionDenied
        before = {'status': obj.status, 'visibility': obj.visibility, 'source_url': obj.source_url}
        if obj.source_access == 'drive':
            meta = obj.drive_metadata
            if decision == 'approved' and (not meta.in_scope or not meta.classified_at or not meta.classified_by_id or meta.classified_by_id == request.user.pk):
                raise PermissionDenied
            allow_viewer = request.POST.get('allow_drive_viewer') == '1'
            if allow_viewer and (decision != 'approved' or request.POST.get('visibility') != 'public' or not meta.viewer_permission_ref):
                raise PermissionDenied
            before['viewer_allowed'] = meta.viewer_allowed
            meta.viewer_allowed = allow_viewer
            meta.save(update_fields=['viewer_allowed'])
        directory_url = request.POST.get('directory_url','').strip()
        if directory_url:
            evidence = getattr(obj, 'source_evidence', None)
            if (decision != 'approved' or request.POST.get('visibility') != 'public' or
                    not evidence or evidence.private_url != directory_url or not safe_link(directory_url)):
                raise PermissionDenied
            obj.source_url = directory_url
        if decision == 'approved' and obj.source_url and not safe_link(obj.source_url):
            raise PermissionDenied
        if request.POST.get('visibility') == 'public' and decision == 'approved':
            obj.visibility = 'public'
        obj.status, obj.reviewed_by, obj.review_note = decision, request.user, note
        obj.save(update_fields=['status','reviewed_by','review_note','visibility','source_url'])
        ResourceReviewEvent.objects.create(resource=obj, actor=request.user, before=before,
            after={'status':obj.status, 'visibility':obj.visibility, 'source_url':obj.source_url, **({'viewer_allowed':meta.viewer_allowed} if obj.source_access == 'drive' else {})}, note=note)
        audit(request.user, 'resource.' + decision, f'resource:{obj.pk}')
    return redirect('resource-library')

from django.views.decorators.http import require_POST
from django.utils.http import url_has_allowed_host_and_scheme

@require_POST
def theme(request):
    if request.POST.get('theme') in ('light', 'dark'):
        request.session['theme'] = request.POST['theme']
    target = request.POST.get('next', '/')
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = '/'
    return redirect(target)
