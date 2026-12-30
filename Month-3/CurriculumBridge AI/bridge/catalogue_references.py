"""Illustrative source references for synthetic teaching outcomes."""
from django.db import transaction
from django.utils import timezone

from .catalog_models import CatalogueEntry, CatalogueOutcome, CatalogueTeachingReference
from .knowledge import require_role
from .models import Curriculum, LearningOutcome, Profile
from .services import WorkflowError, audit


def valid_id(value):
    if isinstance(value, bool) or not str(value).isascii() or not str(value).isdigit() or len(str(value)) > 18:
        raise WorkflowError('Choose a valid reference.')
    return int(value)


def note_text(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 500:
        raise WorkflowError('Provide a reference rationale.')
    return value.strip()


@transaction.atomic
def propose_reference(annotation_id, outcome_id, note, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    note = note_text(note)
    outcome = LearningOutcome.objects.select_related('concept__curriculum').filter(pk=valid_id(outcome_id)).first()
    if not outcome or not outcome.concept.curriculum.synthetic:
        raise WorkflowError('Choose an outcome in a synthetic curriculum.')
    Curriculum.objects.select_for_update().get(pk=outcome.concept.curriculum_id)
    annotation = CatalogueOutcome.objects.select_related('entry').filter(pk=valid_id(annotation_id)).first()
    if not annotation or not annotation.entry.is_current or annotation.entry.review_status == 'rejected' or annotation.review_state == 'rejected':
        raise WorkflowError('Choose a current non-rejected annotation.')
    if annotation.entry.subject.casefold() != outcome.concept.curriculum.subject.casefold():
        raise WorkflowError('Choose a reference in the same subject.')
    ref, created = CatalogueTeachingReference.objects.get_or_create(
        outcome=outcome, annotation=annotation, defaults={'proposed_by': actor, 'rationale': note})
    if not created:
        raise WorkflowError('This reference already exists.')
    audit(actor, 'catalogue.reference.propose', f'catalogue-reference:{ref.pk}')
    return ref


@transaction.atomic
def decide_reference(pk, decision, note, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    note = note_text(note)
    ref = CatalogueTeachingReference.objects.select_related('outcome__concept').filter(pk=valid_id(pk)).first()
    if not ref:
        raise WorkflowError('Reference not found.')
    Curriculum.objects.select_for_update().get(pk=ref.outcome.concept.curriculum_id)
    ref = CatalogueTeachingReference.objects.select_for_update().get(pk=ref.pk)
    annotation = CatalogueOutcome.objects.select_related('entry').get(pk=ref.annotation_id)
    if ref.status != 'pending' or decision not in ('reviewed', 'rejected'):
        raise WorkflowError('Only pending references can be reviewed.')
    if decision == 'reviewed' and (not annotation.entry.usable_for_review or annotation.review_state != 'reviewed'):
        raise WorkflowError('Review the current source entry and annotation first.')
    ref.status, ref.review_note, ref.reviewer, ref.reviewed_at = decision, note, actor, timezone.now()
    ref.save(update_fields=['status', 'review_note', 'reviewer', 'reviewed_at'])
    audit(actor, 'catalogue.reference.' + decision, f'catalogue-reference:{ref.pk}')
    return ref


def references_for(concept):
    rows = CatalogueTeachingReference.objects.filter(outcome__concept=concept).select_related(
        'outcome', 'annotation__entry', 'reviewer')
    result = []
    for ref in rows:
        annotation, entry = ref.annotation, ref.annotation.entry
        current = entry.usable_for_review and annotation.review_state == 'reviewed'
        result.append({'id': ref.pk, 'outcome_code': ref.outcome.code, 'summary': annotation.summary,
            'locator': annotation.locator, 'source_url': entry.source_url, 'edition': entry.edition,
            'authority': entry.authority, 'checked_on': entry.checked_on.isoformat(),
            'annotation_status': annotation.review_state, 'status': ref.status,
            'current': current, 'rationale': ref.rationale})
    return result
