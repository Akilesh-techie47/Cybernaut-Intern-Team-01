import uuid
from .languages import LANGUAGES, LANGUAGE_CODES
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache
from .models import (AssessmentResult, BridgePlan, Concept, ConceptMapping, Curriculum, LearnerProfile, Prerequisite, Profile, Transfer)
from .services import (WorkflowError, add_prerequisite, audit, create_assessment, decide_plan, decide_prerequisite, gap_report, import_curriculum, preview_plan, propose_mapping, propose_matches, provision_learner, review_mapping, revision, save_plan, submit_answers, update_learner_language)
from .views import role, visible_transfers
from .reporting import concept_rows, coordinator_progress, transfer_progress
from .knowledge import available_curricula, comparison_details, matching_explanation


def language_context(request):
    return {'lang': request.session.get('language', 'en'), 'languages': LANGUAGES}


@require_POST
def language(request):
    if request.POST.get('language') in LANGUAGE_CODES:
        request.session['language'] = request.POST['language']
    target = request.POST.get('next', '')
    if target.startswith('/') and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect('dashboard')


def require_role(user, expected):
    if role(user) != expected:
        raise PermissionDenied


@login_required
@never_cache
def dashboard(request):
    user_role = role(request.user)
    from django.db.models import OuterRef, Subquery
    cases = visible_transfers(request.user).order_by('-id')
    plan_status = BridgePlan.objects.filter(transfer_id=OuterRef('pk')).order_by('-version')
    if user_role == Profile.Role.STUDENT:
        plan_status = plan_status.filter(status='approved')
    cases = cases.annotate(ui_plan_status=Subquery(plan_status.values('status')[:1]))
    context = {'role': user_role, 'transfers': cases}
    if user_role in (Profile.Role.TEACHER, Profile.Role.STUDENT):
        context['case_metrics'] = {
            'total': cases.count(),
            'approved': cases.filter(ui_plan_status='approved').count(),
            'draft': cases.filter(ui_plan_status='draft').count() if user_role == Profile.Role.TEACHER else 0,
        }
        query = request.GET.get('q', '')[:100].strip()
        state = request.GET.get('state', '')
        allowed = ('approved', 'none') if user_role == Profile.Role.STUDENT else ('approved', 'draft', 'rejected', 'none')
        if query:
            cases = cases.filter(Q(learner__synthetic_id__icontains=query) |
                Q(learner__receiving__board__icontains=query) | Q(learner__previous__board__icontains=query))
        if state in allowed:
            cases = cases.filter(ui_plan_status__isnull=True) if state == 'none' else cases.filter(ui_plan_status=state)
        context.update(transfers=cases, case_query=query, case_state=state if state in allowed else '')
    if user_role == Profile.Role.TEACHER:
        context['available'] = LearnerProfile.objects.filter(teacher=request.user, transfers__isnull=True)
        context['learners'] = LearnerProfile.objects.filter(teacher=request.user).order_by('synthetic_id')
        context['curricula'] = available_curricula().order_by('board', 'grade')
    if user_role == Profile.Role.COORDINATOR:
        from .models import CurriculumSource, MappingCorrection
        context['sources'] = CurriculumSource.objects.order_by('issuer')
        context['corrections'] = MappingCorrection.objects.select_related('mapping', 'target').order_by('-id')[:100]
        context['report'] = coordinator_progress(Transfer.objects.all())
        context['concept_rows'] = concept_rows(context['report'])
        context.update(curricula=Curriculum.objects.order_by('board', 'grade'), concepts=Concept.objects.select_related('curriculum').order_by('curriculum_id', 'code'), mappings=ConceptMapping.objects.select_related('source', 'target').order_by('-id')[:100], edges=Prerequisite.objects.select_related('before', 'after').order_by('id')[:100])
        for mapping in context['mappings']:
            mapping.explanation = matching_explanation(mapping.evidence)
        from .models import AuditEvent
        context['audit'] = AuditEvent.objects.order_by('-id')[:50]
    return render(request, 'bridge/dashboard.html', context)


@login_required
@never_cache
def transfer_page(request, pk):
    t = get_object_or_404(visible_transfers(request.user), pk=pk)
    user_role = role(request.user)
    plans = t.plans.order_by('-version').prefetch_related('items__concept')
    if user_role == Profile.Role.STUDENT:
        plans = plans.filter(status='approved')[:1]
    assessment = t.assessments.order_by('-id').first()
    history = AssessmentResult.objects.filter(assessment__transfer=t).annotate(total=Count('responses'), correct=Count('responses', filter=Q(responses__correct=True), distinct=True)).order_by('-id')
    context = {'transfer': t, 'journey_curricula': [t.learner.previous, t.learner.receiving], 'role': user_role, 'plans': plans, 'assessment': assessment, 'history': history, 'revision': revision(t, user_role == Profile.Role.TEACHER), 'submission_key': uuid.uuid4()}
    if user_role == Profile.Role.TEACHER:
        context['report'] = transfer_progress(t)
        context['concept_rows'] = concept_rows(context['report'])
        context.update(concepts=t.learner.receiving.concepts.order_by('code'), gaps=gap_report(t), edges=Prerequisite.objects.filter(before__curriculum=t.learner.receiving, after__curriculum=t.learner.receiving).exclude(status='rejected').select_related('before', 'after'), latest_version=t.plans.order_by('-version').values_list('version', flat=True).first() or 0)
        context['comparisons'] = comparison_details(t)
        context['context_sources'] = Concept.objects.filter(curriculum__in=available_curricula()).exclude(
            curriculum__subject__iexact=t.learner.receiving.subject).select_related('curriculum').order_by('id')[:500]
        context['context_notes'] = t.interdisciplinary_notes.select_related('source','target').order_by('-id')
        context['prior_concepts'] = t.learner.previous.concepts.prefetch_related('outcomes').order_by('code')
        context['coverage_history'] = t.coverage_reviews.select_related('target', 'target_outcome', 'source', 'reviewer').order_by('-id')
        context['all_edges'] = Prerequisite.objects.filter(before__curriculum=t.learner.receiving).select_related('before', 'after')
    return render(request, 'bridge/transfer.html', context)


@login_required
@require_POST
@never_cache
def action(request):
    data, user = request.POST, request.user
    kind = data.get('action')
    pk = data.get('transfer_id')
    destination = 'dashboard'
    args = []
    try:
        if kind in ('create_transfer', 'preview', 'draft', 'save_preview', 'edit', 'edit_items', 'decide', 'assessment', 'edge_decision', 'learner_create', 'learner_language', 'correction', 'coverage_review', 'context_propose', 'context_review'):
            require_role(user, Profile.Role.TEACHER)
        elif kind in ('import', 'propose', 'manual_mapping', 'mapping', 'edge', 'source', 'publish', 'annotate', 'resolve'):
            require_role(user, Profile.Role.COORDINATOR)
        elif kind == 'answers':
            require_role(user, Profile.Role.STUDENT)
        else:
            raise PermissionDenied
        t = None
        if kind in ('preview', 'draft', 'save_preview', 'edit', 'edit_items', 'decide', 'assessment', 'answers', 'edge_decision', 'correction', 'coverage_review', 'context_propose', 'context_review'):
            t = get_object_or_404(visible_transfers(user), pk=pk)
            destination, args = 'transfer-page', [t.id]
        if kind == 'learner_create':
            learner = provision_learner(user, data.get('synthetic_id'), data.get('previous'), data.get('receiving'), data.get('language'))
            return render(request, 'bridge/learner_created.html', {'username': learner.user.username})
        elif kind == 'source':
            from .knowledge import register_source
            register_source(data, user)
        elif kind == 'publish':
            from .knowledge import publish_curriculum
            get_object_or_404(Curriculum, pk=int(data['curriculum_id']))
            publish_curriculum(int(data['curriculum_id']), user)
        elif kind == 'annotate':
            from .knowledge import annotate_mapping
            get_object_or_404(ConceptMapping, pk=int(data['mapping_id']))
            annotate_mapping(int(data['mapping_id']), user, data.get('relation'), data.get('rationale'), data.get('evidence'),
                             data.get('source_outcome') or None, data.get('target_outcome') or None)
        elif kind == 'resolve':
            from .knowledge import resolve_correction
            from .models import MappingCorrection
            get_object_or_404(MappingCorrection, pk=int(data['correction_id']))
            resolve_correction(int(data['correction_id']), user, data.get('decision'))
        elif kind == 'correction':
            from .knowledge import request_correction
            request_correction(t, int(data['mapping_id']), int(data['target_id']), data.get('reason'), user)
        elif kind == 'coverage_review':
            from .transfer_coverage import review_coverage
            review_coverage(t.pk, user, data)
        elif kind == 'learner_language':
            learner = get_object_or_404(LearnerProfile, pk=int(data['learner_id']), teacher=user)
            update_learner_language(learner.id, user, data.get('language'))
        elif kind == 'create_transfer':
            from .transitions import create_transition
            learner = get_object_or_404(LearnerProfile, synthetic_id=data.get('student'), teacher=user)
            t = create_transition(learner.pk, user, data.get('journey', 'unspecified'), data.get('journey_note', ''))
        elif kind == 'preview':
            preview = preview_plan(t)
            concepts = {c.id: c for c in t.learner.receiving.concepts.all()}
            for item in preview['items']:
                item['concept'] = concepts[item['id']]
            version = t.plans.order_by('-version').values_list('version', flat=True).first() or 0
            unconfirmed = Prerequisite.objects.filter(before__curriculum=t.learner.receiving).exclude(
                status='verified').select_related('before', 'after')
            return render(request, 'bridge/preview.html', {'transfer': t, 'items': preview['items'],
                'version': version, 'unconfirmed': unconfirmed})
        elif kind == 'save_preview':
            ids = [int(v) for v in data.getlist('concept_id')]
            save_plan(t.id, user, ids, int(data['version']))
        elif kind == 'draft':
            preview = preview_plan(t)
            save_plan(t.id, user, [item['id'] for item in preview['items']], int(data['version']))
        elif kind == 'edit':
            ids = [int(v.strip()) for v in data.get('concept_ids', '').split(',') if v.strip()]
            save_plan(t.id, user, ids, int(data['version']))
        elif kind == 'edit_items':
            positions = data.getlist('position')
            selected = set(data.getlist('include'))
            rows = [(int(cid), int(pos)) for cid, pos in zip(data.getlist('concept_id'), positions)
                    if cid in selected]
            if (len(positions) != len(data.getlist('concept_id')) or len(rows) != len(selected)
                    or any(not 1 <= pos <= 500 for _, pos in rows)
                    or len({pos for _, pos in rows}) != len(rows)):
                raise WorkflowError('Choose unique plan positions')
            note = data.get('note', '').strip()
            if not note:
                raise WorkflowError('Provide a plan review note')
            save_plan(t.id, user, [cid for cid, _ in sorted(rows, key=lambda row: row[1])],
                      int(data['version']), note)
        elif kind == 'decide':
            plan = get_object_or_404(BridgePlan, pk=data.get('plan_id'), transfer=t)
            decide_plan(plan.id, user, data.get('decision'))
        elif kind == 'context_propose':
            from .interdisciplinary import propose_note
            propose_note(t, user, int(data['source']), int(data['target']), data.get('rationale',''))
        elif kind == 'context_review':
            from .interdisciplinary import review_note
            review_note(t, user, int(data['note_id']), data.get('decision'), data.get('rationale',''))
        elif kind == 'edge_decision':
            edge = get_object_or_404(Prerequisite, pk=int(data['edge_id']), before__curriculum=t.learner.receiving)
            decide_prerequisite(edge.id, user, data.get('decision'))
        elif kind == 'assessment':
            rows = []
            for concept, en, ta, answer in zip(data.getlist('concept'), data.getlist('prompt_en'), data.getlist('prompt_ta'), data.getlist('answer')):
                if any([en.strip(), ta.strip(), answer.strip()]):
                    rows.append({'concept_id': int(concept), 'prompt_en': en.strip(), 'prompt_ta': ta.strip(), 'answer': answer.strip()})
            create_assessment(t.id, user, rows)
        elif kind == 'answers':
            answers = {key[7:]: value for key, value in data.items() if key.startswith('answer_')}
            submit_answers(t.id, user, answers, data.getlist('flag'), data.get('assessment_id'), data.get('submission_key'))
        elif kind == 'import':
            import_curriculum(request.FILES.get('file'), data.get('board'), data.get('version'), data.get('grade'), user)
        elif kind == 'propose':
            source = get_object_or_404(Concept, pk=int(data['source']))
            curriculum = get_object_or_404(Curriculum, pk=int(data['curriculum']))
            propose_matches(source, curriculum, user)
        elif kind == 'mapping':
            get_object_or_404(ConceptMapping, pk=int(data['mapping_id']))
            review_mapping(int(data['mapping_id']), user, data.get('decision'))
        elif kind == 'manual_mapping':
            source, target = int(data['source']), int(data['target'])
            if Concept.objects.filter(pk__in=[source, target]).count() != 2:
                raise WorkflowError('Choose two concepts')
            propose_mapping(source, target, user)
        elif kind == 'edge':
            before, after = int(data['before']), int(data['after'])
            if Concept.objects.filter(pk__in=[before, after]).count() != 2:
                raise WorkflowError('Choose two different concepts')
            add_prerequisite(before, after, user, data.get('evidence', ''))
        messages.success(request, 'Saved')
    except (WorkflowError, ValueError, KeyError, TypeError, ConceptMapping.DoesNotExist, Concept.DoesNotExist) as exc:
        messages.error(request, str(exc) if isinstance(exc, WorkflowError) else 'Check the form values')
    return redirect(destination, *args)


@login_required
@never_cache
def gap_print(request, pk):
    if role(request.user) != 'teacher':
        raise PermissionDenied
    transfer = get_object_or_404(visible_transfers(request.user), pk=pk)
    language = request.GET.get('lang', request.session.get('language', 'en'))
    language = language if language in ('en', 'ta') else 'en'
    rows = gap_report(transfer)
    return render(request, 'bridge/gap_print.html', {'transfer': transfer, 'lang': language,
        'rows': rows[:6], 'remaining': max(0, len(rows)-6)})


@login_required
@never_cache
def student_journey(request):
    require_role(request.user, Profile.Role.STUDENT)
    from .services import gap_report
    journeys = []
    for transfer in visible_transfers(request.user):
        plan = transfer.plans.filter(status='approved').order_by('-version').first()
        if not plan:
            journeys.append({'transfer': transfer, 'steps': [], 'approved': False})
            continue
        evidence = {row['id']: row['evidence_status'] for row in gap_report(transfer, include_coverage=False)}
        steps = [{'concept': item.concept, 'status': evidence.get(item.concept_id, 'untested'),
                  'reason': item.reason} for item in plan.items.select_related('concept').order_by('position')]
        next_step = next((step for step in steps if step['status'] != 'secure'), None)
        if next_step:
            next_step['is_next'] = True
        journeys.append({'transfer': transfer, 'steps': steps, 'approved': True,
            'secure': sum(step['status'] == 'secure' for step in steps), 'total': len(steps)})
    return render(request, 'bridge/student_journey.html', {'journeys': journeys})
