from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from .catalogue_pages import coordinator_only
from .catalogue_references import decide_reference, propose_reference
from .catalog_models import CatalogueOutcome, CatalogueTeachingReference
from .services import WorkflowError


@login_required
@require_POST
def reference_action(request, pk):
    coordinator_only(request)
    annotation = get_object_or_404(CatalogueOutcome, pk=pk)
    try:
        if request.POST.get('action') == 'propose':
            propose_reference(pk, request.POST.get('outcome'), request.POST.get('note'), request.user)
        elif request.POST.get('action') == 'decide':
            ref = get_object_or_404(CatalogueTeachingReference, pk=request.POST.get('reference'), annotation=annotation)
            decide_reference(ref.pk, request.POST.get('decision'), request.POST.get('note'), request.user)
        else:
            raise WorkflowError('Choose a reference action.')
        messages.success(request, 'Reference saved.')
    except (WorkflowError, ValueError, TypeError):
        messages.error(request, 'Reference could not be saved. Check the source review and selection.')
    return redirect('catalogue-detail', pk=annotation.entry_id)
