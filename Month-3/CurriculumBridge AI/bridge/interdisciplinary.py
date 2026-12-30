"""Contextual cross-subject notes never establish equivalence or plan edges."""
from django.db import transaction, IntegrityError
from django.utils import timezone
from .knowledge import available_curricula, require_role
from .models import Concept, InterdisciplinaryNote, Profile, Transfer
from .services import WorkflowError, audit
from .subjects import subject_id


def canonical(text):
    return subject_id(text) or text.casefold().strip()


@transaction.atomic
def propose_note(transfer, actor, source_id, target_id, rationale):
    require_role(actor, Profile.Role.TEACHER)
    transfer = Transfer.objects.select_for_update().filter(pk=transfer.pk, learner__teacher=actor).first()
    if not transfer:
        raise WorkflowError('Assigned transfer required')
    source = Concept.objects.filter(pk=source_id, curriculum__in=available_curricula()).select_related('curriculum').first()
    target = Concept.objects.filter(pk=target_id, curriculum=transfer.learner.receiving).select_related('curriculum').first()
    if not source or not target or canonical(source.curriculum.subject) == canonical(target.curriculum.subject):
        raise WorkflowError('Choose a different subject and a receiving concept')
    if not isinstance(rationale, str) or not 1 <= len(rationale.strip()) <= 1000:
        raise WorkflowError('Provide a short contextual rationale')
    try:
        with transaction.atomic():
            note = InterdisciplinaryNote.objects.create(transfer=transfer, source=source, target=target,
                proposed_by=actor, rationale=rationale.strip())
    except IntegrityError as exc:
        raise WorkflowError('This contextual note already exists') from exc
    audit(actor, 'interdisciplinary.propose', f'note:{note.pk}')
    return note


@transaction.atomic
def review_note(transfer, actor, note_id, decision, rationale):
    require_role(actor, Profile.Role.TEACHER)
    note = InterdisciplinaryNote.objects.select_for_update().filter(pk=note_id, transfer=transfer,
        transfer__learner__teacher=actor).first()
    if not note or note.status != 'pending' or decision not in ('accepted','rejected'):
        raise WorkflowError('Pending assigned contextual note required')
    if not isinstance(rationale, str) or not 1 <= len(rationale.strip()) <= 500:
        raise WorkflowError('Provide a review reason')
    note.status, note.reviewed_by, note.review_note, note.reviewed_at = decision, actor, rationale.strip(), timezone.now()
    note.save(update_fields=['status','reviewed_by','review_note','reviewed_at'])
    audit(actor, 'interdisciplinary.' + decision, f'note:{note.pk}')
    return note
