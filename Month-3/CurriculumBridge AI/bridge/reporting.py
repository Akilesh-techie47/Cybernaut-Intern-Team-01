"""Progress summaries derived from existing evidence and approved plans."""
from collections import Counter

from .services import gap_report

STATUSES = ('secure', 'practice', 'untested', 'review')
LABELS = ('secure', 'practice', 'untested', 'review')


def concept_rows(report):
    return [(label, report['concepts'][label]) for label in LABELS]


def transfer_progress(transfer):
    concepts = gap_report(transfer, include_coverage=False)
    counts = Counter(c['evidence_status'] for c in concepts)
    assessment = transfer.assessments.order_by('-id').first()
    result = assessment.results.order_by('-created_at', '-id').first() if assessment else None
    question_count = assessment.questions.count() if assessment else 0
    answered = result.responses.count() if result else 0
    plan = transfer.plans.filter(status='approved').order_by('-version').first()
    plan_ids = set(plan.items.values_list('concept_id', flat=True)) if plan else set()
    secure_ids = {c['id'] for c in concepts if c['evidence_status'] == 'secure'}
    return {
        'diagnostic': {'questions': question_count, 'answered': answered, 'completed': bool(question_count and answered == question_count)},
        'concepts': {'total': len(concepts), **{s: counts[s] for s in STATUSES}},
        'approved_plan': None if not plan else {
            'version': plan.version, 'total': len(plan_ids), 'secure': len(plan_ids & secure_ids),
        },
    }


def coordinator_progress(transfers):
    summaries = [transfer_progress(t) for t in transfers]
    plans = [s['approved_plan'] for s in summaries if s['approved_plan'] is not None]
    return {
        'transfers': len(summaries),
        'diagnostic_completed': sum(s['diagnostic']['completed'] for s in summaries),
        'diagnostic_available': sum(s['diagnostic']['questions'] > 0 for s in summaries),
        'concepts': {'total': sum(s['concepts']['total'] for s in summaries),
                     **{k: sum(s['concepts'][k] for s in summaries) for k in STATUSES}},
        'approved_plans': len(plans),
        'approved_plan': {'total': sum(p['total'] for p in plans), 'secure': sum(p['secure'] for p in plans)},
    }
