"""Transfer-scoped coverage interpretations. Reviews never rewrite shared mappings."""
from collections import defaultdict

from django.db import transaction

from .models import (ConceptMapping, Profile, Transfer,
                     TransferCoverageReview)
from .services import WorkflowError, audit


def coverage_rows(transfer):
    previous, receiving = transfer.learner.previous, transfer.learner.receiving
    mappings = defaultdict(list)
    for mapping in ConceptMapping.objects.filter(source__curriculum=previous, target__curriculum=receiving
            ).select_related('source__curriculum__source', 'source_outcome__source', 'target_outcome'):
        mappings[mapping.target_id].append(mapping)
    reviews = {}
    for review in transfer.coverage_reviews.select_related(
            'source__curriculum__source', 'source_outcome__source', 'target_outcome', 'mapping'
            ).order_by('id'):
        reviews[(review.target_id, review.target_outcome_id)] = review
    result = {}
    for concept in receiving.concepts.prefetch_related('outcomes__source').order_by('code'):
        rows = []
        for outcome in list(concept.outcomes.all()) or [None]:
            oid = outcome.pk if outcome else None
            candidates = [m for m in mappings[concept.pk] if m.target_outcome_id in (None, oid)]
            review = reviews.get((concept.pk, oid))
            classification, reason = 'uncertain', 'No reviewed outcome comparison is available.'
            if review:
                classification = 'uncertain' if review.classification == 'rejected' else review.classification
                reason = review.rationale
            else:
                verified = [m for m in candidates if m.status == 'verified' and m.confidence == 'review'
                            and (m.target_outcome_id == oid if outcome else m.target_outcome_id is None)]
                kinds = {('shared' if m.relation == 'unknown' and not outcome and previous.synthetic
                          and receiving.synthetic else m.relation) for m in verified}
                known = kinds & {'shared', 'earlier', 'later'}
                if len(known) == 1 and len(kinds) == 1:
                    classification = known.pop()
                    reason = 'Reviewed comparison of the prior and receiving curriculum.'
            rows.append({'outcome_id': oid, 'code': outcome.code if outcome else concept.code,
                         'summary_en': outcome.summary_en if outcome else concept.title_en,
                         'summary_ta': outcome.summary_ta if outcome else concept.title_ta,
                         'locator': outcome.locator if outcome else '',
                         'source_url': outcome.source.url if outcome else (receiving.source.url if receiving.source_id else ''),
                         'classification': classification, 'reason': reason,
                         'review': {'id': review.pk, 'reviewer_id': review.reviewer_id,
                                    'created_at': review.created_at.isoformat(),
                                    'source_title': review.source.title_en if review.source_id else '',
                                    'source_title_ta': review.source.title_ta if review.source_id else '',
                                    'source_version': previous.version,
                                    'source_locator': review.source_outcome.locator if review.source_outcome_id else '',
                                    'source_url': review.source_outcome.source.url if review.source_outcome_id else
                                    (previous.source.url if previous.source_id else '')} if review else None,
                         'candidates': [{'id': m.pk, 'source_id': m.source_id, 'title': m.source.title_en,
                                         'title_ta': m.source.title_ta, 'version': previous.version,
                                         'source_url': m.source_outcome.source.url if m.source_outcome_id else
                                         (previous.source.url if previous.source_id else ''),
                                         'status': m.status, 'relation': m.relation, 'confidence': m.confidence,
                                         'score': m.score, 'source_outcome_id': m.source_outcome_id,
                                         'target_outcome_id': m.target_outcome_id, 'rationale': m.rationale}
                                        for m in candidates]})
        result[concept.pk] = rows
    return result


@transaction.atomic
def review_coverage(transfer_id, actor, data):
    from .models import Concept
    if not Profile.objects.filter(user=actor, role=Profile.Role.TEACHER).exists():
        raise WorkflowError('Teacher role required')
    transfer = Transfer.objects.select_for_update().filter(pk=transfer_id, learner__teacher=actor).first()
    if not transfer:
        raise WorkflowError('Transfer not found')
    classification, rationale = data.get('classification'), data.get('rationale')
    if classification not in ('shared', 'missing', 'earlier', 'later', 'uncertain', 'rejected'):
        raise WorkflowError('Choose a coverage classification')
    if not isinstance(rationale, str) or not 1 <= len(rationale.strip()) <= 500:
        raise WorkflowError('Provide a review rationale')
    def identifier(key, required=False):
        value = data.get(key)
        if value in (None, '') and not required:
            return None
        if (isinstance(value, bool) or len(str(value)) > 18 or not str(value).isascii()
                or not str(value).isdecimal()):
            raise WorkflowError('Choose valid curriculum references')
        return int(value)
    target_id = identifier('target_id', True)
    target = Concept.objects.filter(pk=target_id, curriculum_id=transfer.learner.receiving_id).first()
    if not target:
        raise WorkflowError('Choose a receiving concept for this transfer')
    oid = identifier('target_outcome_id')
    if (target.outcomes.exists() and not oid) or (oid and not target.outcomes.filter(pk=oid).exists()):
        raise WorkflowError('Choose an outcome of the receiving concept')
    sid, soid, mid = identifier('source_id'), identifier('source_outcome_id'), identifier('mapping_id')
    source = Concept.objects.filter(pk=sid, curriculum_id=transfer.learner.previous_id).first() if sid else None
    if sid and not source or soid and (not source or not source.outcomes.filter(pk=soid).exists()):
        raise WorkflowError('Choose references from the prior curriculum')
    mapping = ConceptMapping.objects.filter(pk=mid, target=target,
        source__curriculum_id=transfer.learner.previous_id).first() if mid else None
    if mid and (not mapping or (sid and mapping.source_id != sid)
                or (mapping.target_outcome_id and mapping.target_outcome_id != oid)):
        raise WorkflowError('Choose a mapping for this transfer outcome')
    if classification in ('shared', 'earlier', 'later') and (not source or (oid and not soid)):
        raise WorkflowError('Select the prior concept and matching outcome')
    if classification == 'missing' and (transfer.learner.previous.coverage != 'complete' or sid or soid or mid):
        raise WorkflowError('Missing requires complete prior coverage and no source match')
    if classification == 'rejected' and not mapping:
        raise WorkflowError('Choose a mapping to reject')
    review = TransferCoverageReview.objects.create(transfer=transfer, target=target, target_outcome_id=oid,
        source=source, source_outcome_id=soid, mapping=mapping, classification=classification,
        rationale=rationale.strip(), reviewer=actor)
    audit(actor, 'transfer.coverage.' + classification, f'coverage-review:{review.pk}')
    return review
