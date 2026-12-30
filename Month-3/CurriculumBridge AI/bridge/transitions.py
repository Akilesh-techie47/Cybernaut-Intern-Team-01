"""Declared transition types. Local year labels are never converted across systems."""
from django.db import transaction
from .models import LearnerProfile, Profile, Transfer
from .services import WorkflowError, audit
from .knowledge import require_role


@transaction.atomic
def create_transition(learner_id, actor, journey='unspecified', note=''):
    require_role(actor, Profile.Role.TEACHER)
    learner = LearnerProfile.objects.select_for_update().select_related('previous', 'receiving').filter(
        pk=learner_id, teacher=actor).first()
    if not learner:
        raise WorkflowError('Assigned learner required')
    if Transfer.objects.filter(learner=learner).exists():
        raise WorkflowError('Transfer already exists')
    old, new = learner.previous, learner.receiving
    if old.pk == new.pk or old.subject.casefold() != new.subject.casefold():
        raise WorkflowError('Choose different curricula in the same subject')
    if journey not in Transfer.Journey.values or not isinstance(note, str) or len(note.strip()) > 500:
        raise WorkflowError('Choose a valid journey and short rationale')
    if journey != Transfer.Journey.UNSPECIFIED and not note.strip():
        raise WorkflowError('Provide a journey rationale')
    same_system = (old.board == new.board and old.jurisdiction == new.jurisdiction
                   and old.programme == new.programme)
    if journey == Transfer.Journey.PROGRESSION:
        if not same_system or not old.local_year or not new.local_year or old.local_year == new.local_year:
            raise WorkflowError('Progression requires distinct local years in the same system')
    if journey == Transfer.Journey.PROGRESSION and old.grade is not None and new.grade is not None and new.grade <= old.grade:
        raise WorkflowError('Progression requires an increasing local grade')
    if journey == Transfer.Journey.SAME_CLASS and same_system and old.local_year != new.local_year:
        raise WorkflowError('Same-system class transfers require the same local year')
    if journey == Transfer.Journey.COMBINED and (not old.jurisdiction or not new.jurisdiction
                                                  or old.jurisdiction == new.jurisdiction):
        raise WorkflowError('Combined journeys require distinct recorded jurisdictions')
    transfer = Transfer.objects.create(learner=learner, created_by=actor, journey=journey, journey_note=note.strip())
    audit(actor, 'transfer.create', f'transfer:{transfer.pk}')
    return transfer


def curriculum_context(curriculum):
    return {'board': curriculum.board, 'programme': curriculum.programme, 'jurisdiction': curriculum.jurisdiction,
            'version': curriculum.version, 'local_year': curriculum.local_year, 'grade': curriculum.grade,
            'language': curriculum.language, 'subject': curriculum.subject}
