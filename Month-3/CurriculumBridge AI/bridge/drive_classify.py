"""Coordinator classification of private Drive metadata."""
from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, render, redirect
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from .models import LearningResource, DriveFileMetadata, ResourceReviewEvent
from .subjects import SUBJECTS
from .languages import LANGUAGES
from .resource_library import save_subject_tags
from .services import audit
from .views import role


class DriveClassificationForm(forms.Form):
    version = forms.CharField(required=False, widget=forms.HiddenInput)
    title = forms.CharField(max_length=200)
    kind = forms.ChoiceField(choices=LearningResource.Kind.choices)
    board = forms.CharField(max_length=100)
    programme = forms.CharField(max_length=100, required=False)
    jurisdiction = forms.CharField(max_length=100)
    grade = forms.CharField(max_length=40)
    subject = forms.ChoiceField(choices=[(k,v) for k,v in SUBJECTS.items() if k not in ('unspecified','multiple-subjects')])
    extra_subjects = forms.MultipleChoiceField(required=False,
        choices=[(k,v) for k,v in SUBJECTS.items() if k not in ('unspecified','multiple-subjects')])
    edition = forms.CharField(max_length=80)
    language = forms.ChoiceField(choices=[*LANGUAGES, ('und','Unknown'), ('mul','Multiple')])
    medium = forms.ChoiceField(choices=[*LANGUAGES, ('unknown','Unknown'), ('mul','Multiple')])
    summary = forms.CharField(max_length=1000, widget=forms.Textarea(attrs={'rows':3}))
    viewer_permission_ref = forms.CharField(max_length=500, required=False,
        help_text='Document permission to expose a viewer link to the intended audience. Leave blank for metadata only.')


@login_required
@require_http_methods(['GET','POST'])
def classify(request, pk):
    if role(request.user) != 'coordinator':
        raise PermissionDenied
    meta = get_object_or_404(DriveFileMetadata.objects.select_related('resource'), resource_id=pk)
    resource = meta.resource
    if resource.status != 'pending' or not meta.in_scope:
        raise PermissionDenied
    initial = {key:getattr(resource,key) for key in ('title','kind','board','programme','jurisdiction','grade','edition','language','medium','summary')}
    initial.update(meta.suggestions)
    initial['viewer_permission_ref'] = meta.viewer_permission_ref
    initial['version'] = meta.classified_at.isoformat() if meta.classified_at else ''
    form = DriveClassificationForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            meta = DriveFileMetadata.objects.select_for_update().select_related('resource').get(pk=meta.pk)
            resource = LearningResource.objects.select_for_update().get(pk=pk)
            if resource.status != 'pending' or not meta.in_scope:
                raise PermissionDenied
            data = form.cleaned_data
            current = meta.classified_at.isoformat() if meta.classified_at else ''
            if data['version'] != current:
                return HttpResponse('Classification changed. Reload before editing.', status=409)
            fields = ('title','kind','board','programme','jurisdiction','grade','subject','edition','language','medium','summary','status')
            before = {key:getattr(resource,key) for key in fields}
            for key in ('title','kind','board','programme','jurisdiction','grade','edition','language','medium','summary'):
                setattr(resource,key,data[key])
            resource.subject_id = data['subject']
            resource.subject = SUBJECTS[data['subject']]
            resource.rights_reference = data['viewer_permission_ref'] or 'Metadata only; viewer permission pending'
            resource.save()
            save_subject_tags(resource, set([data['subject'], *data['extra_subjects']]))
            meta.classified_by, meta.classified_at = request.user, timezone.now()
            meta.viewer_permission_ref, meta.viewer_allowed = data['viewer_permission_ref'], False
            meta.save()
            ResourceReviewEvent.objects.create(resource=resource, actor=request.user, before=before,
                after={key:getattr(resource,key) for key in fields}, note='Drive classification reviewed')
            audit(request.user, 'drive.classify', f'resource:{resource.pk}')
        return redirect('resource-library')
    return render(request, 'bridge/drive_classify.html', {'form':form, 'resource':resource, 'meta':meta})
