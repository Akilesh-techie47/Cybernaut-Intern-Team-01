"""Evidence-based comparison of two specific catalogue revisions."""
from django.db.models import Q
from .catalog_models import CatalogueAbsenceReview, CatalogueComparisonReview


def comparison_rows(left, right):
    sides = [list(left.outcomes.all()), list(right.outcomes.all())]
    shared = {}
    if left.usable_for_review and right.usable_for_review:
        reviews = CatalogueComparisonReview.objects.filter(decision='verified').filter(
            Q(relation='shared') | Q(confirmation__isnull=False)).filter(
            left__entry__in=[left, right], right__entry__in=[left, right])
        lookup_outcomes = {o.pk: o for group in sides for o in group}
        ids = set(lookup_outcomes)
        for review in reviews:
            if (review.left_id in ids and review.right_id in ids
                    and lookup_outcomes[review.left_id].review_state != 'rejected'
                    and lookup_outcomes[review.right_id].review_state != 'rejected'):
                shared[review.left_id] = shared.get(review.left_id, []) + [review.right_id]
                shared[review.right_id] = shared.get(review.right_id, []) + [review.left_id]
    lookup = {o.pk: o for group in sides for o in group}
    shifted = set()
    # Sequence is meaningful only as relative order of two one-to-one reviewed pairs.
    pairs = [(o, lookup[shared[o.pk][0]]) for o in sides[0]
             if len(shared.get(o.pk, [])) == 1 and len(shared.get(shared[o.pk][0], [])) == 1]
    for a, b in pairs:
        for c, d in pairs:
            if (all(o.sequence is not None and o.sequence_evidence for o in (a, b, c, d))
                    and (a.sequence - c.sequence) * (b.sequence - d.sequence) < 0):
                shifted.update((a.pk, b.pk, c.pk, d.pk))
    result = []
    for group, target in zip(sides, (right, left)):
        absences = {}
        if target.usable_for_review and target.content_scope == 'reviewed_scope':
            absences = {r.outcome_id: r for r in CatalogueAbsenceReview.objects.filter(
                outcome_id__in=[o.pk for o in group], target=target)}
        rows = []
        for outcome in group:
            status = ('rejected' if outcome.review_state == 'rejected' else
                      'differently_sequenced' if outcome.pk in shifted else
                      'shared' if outcome.pk in shared else
                      'unique' if outcome.pk in absences and all(e.usable_for_review for e in (left, right))
                      else 'unverified')
            rows.append(dict(outcome=outcome, status=status, absence=absences.get(outcome.pk),
                             matches=[lookup[pk] for pk in shared.get(outcome.pk, [])]))
        result.append(rows)
    return result
