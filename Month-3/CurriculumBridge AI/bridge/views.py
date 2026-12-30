import json
from collections.abc import Mapping
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from rest_framework.response import Response as ApiResponse
from rest_framework.exceptions import ParseError
from rest_framework.views import APIView as RestAPIView
from .models import Assessment, AssessmentResult, AuditEvent, LearnerProfile, Profile, Response, Transfer
from .services import (SubmissionConflict, WorkflowError, add_prerequisite, decide_plan, decide_prerequisite, gap_report, import_curriculum, preview_plan, propose_mapping, propose_matches, provision_learner, review_mapping, revision, save_plan, submit_answers, update_learner_language)
from .models import BridgePlan, Concept, ConceptMapping, Curriculum, Prerequisite
from .reporting import coordinator_progress, transfer_progress


class APIView(RestAPIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method in ('POST', 'PUT', 'PATCH') and not isinstance(request.data, Mapping):
            raise ParseError('Expected an object')


@ensure_csrf_cookie
@require_GET
def csrf(request):
    return JsonResponse({'csrfToken': get_token(request)})


@require_POST
def sign_in(request):
    try:
        body = json.loads(request.body)
        user = authenticate(request, username=body.get('username'), password=body.get('password'))
    except (ValueError, AttributeError, TypeError):
        return JsonResponse({'detail': 'Invalid request'}, status=400)
    if not user or not hasattr(user, 'profile'):
        return JsonResponse({'detail': 'Invalid sign in'}, status=401)
    login(request, user)
    if 'language' not in request.session and user.profile.role == Profile.Role.STUDENT:
        request.session['language'] = getattr(getattr(user, 'learnerprofile', None), 'language', 'en')
    return JsonResponse({'role': user.profile.role, 'username': user.username})


@require_POST
def sign_out(request):
    logout(request)
    return JsonResponse({'ok': True})


def role(user):
    return user.profile.role if hasattr(user, 'profile') else None


def visible_transfers(user):
    qs = Transfer.objects.select_related('learner', 'learner__previous', 'learner__receiving')
    if role(user) == Profile.Role.TEACHER:
        return qs.filter(learner__teacher=user)
    if role(user) == Profile.Role.STUDENT:
        return qs.filter(learner__user=user)
    return qs.none()


def transfer_data(t, include_note=False):
    from .transitions import curriculum_context
    return {'journey': t.journey, 'journey_note': t.journey_note if include_note else '',
            'previous_context': curriculum_context(t.learner.previous),
            'receiving_context': curriculum_context(t.learner.receiving), 'id': t.id, 'student': t.learner.synthetic_id, 'grade': t.learner.grade,
            'local_year': t.learner.receiving.local_year, 'language': t.learner.language,
            'previous': t.learner.previous.board, 'receiving': t.learner.receiving.board}


class Me(APIView):
    def get(self, request):
        return ApiResponse({'username': request.user.username, 'role': role(request.user)})


class Transfers(APIView):
    def get(self, request):
        return ApiResponse([transfer_data(t, role(request.user) == Profile.Role.TEACHER) for t in visible_transfers(request.user).order_by('id')])

    def post(self, request):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        from .transitions import create_transition
        learner = LearnerProfile.objects.filter(synthetic_id=request.data.get('student'), teacher=request.user).first()
        if not learner:
            return ApiResponse({'detail': 'Learner not found'}, status=404)
        try:
            t = create_transition(learner.pk, request.user, request.data.get('journey', 'unspecified'),
                                  request.data.get('journey_note', ''))
        except WorkflowError as exc:
            return ApiResponse({'detail': str(exc)}, status=409 if str(exc) == 'Transfer already exists' else 400)
        return ApiResponse(transfer_data(t, True), status=201)


class Gaps(APIView):
    def get(self, request, pk):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        t = visible_transfers(request.user).filter(pk=pk).first()
        if not t:
            return ApiResponse({'detail': 'Not found'}, status=404)
        return ApiResponse({'transfer': transfer_data(t, True), 'concepts': gap_report(t)})


class Diagnostic(APIView):
    def get(self, request, pk):
        t = visible_transfers(request.user).filter(pk=pk).first()
        if not t:
            return ApiResponse({'detail': 'Not found'}, status=404)
        assessment = t.assessments.order_by('-id').first()
        if not assessment:
            return ApiResponse({'questions': []})
        return ApiResponse({'id': assessment.id, 'questions': list(assessment.questions.order_by('id').values('id', 'concept_id', 'prompt_en', 'prompt_ta'))})

    def post(self, request, pk):
        if role(request.user) != Profile.Role.STUDENT:
            return ApiResponse({'detail': 'Student role required'}, status=403)
        t = visible_transfers(request.user).filter(pk=pk).first()
        if not t:
            return ApiResponse({'detail': 'Not found'}, status=404)
        try:
            result = submit_answers(t.id, request.user, request.data.get('answers'), request.data.get('language_confusion', []), request.data.get('assessment_id'), request.data.get('submission_key'))
        except SubmissionConflict as exc:
            return error_response(exc)
        except WorkflowError as exc:
            return ApiResponse({'detail': str(exc)}, status=400)
        return ApiResponse({'result_id': result.id}, status=201)


class CoordinatorOverview(APIView):
    def get(self, request):
        if role(request.user) != Profile.Role.COORDINATOR:
            return ApiResponse({'detail': 'Coordinator role required'}, status=403)
        from .models import AuditEvent, ConceptMapping, Curriculum
        response = ApiResponse({'curricula': list(Curriculum.objects.order_by('board', 'version', 'grade').values()), 'mappings': list(ConceptMapping.objects.order_by('id').values('id', 'source_id', 'target_id', 'status', 'score')), 'audit': list(AuditEvent.objects.order_by('-id')[:30].values('action', 'object_ref', 'created_at')), 'progress': coordinator_progress(Transfer.objects.all())})
        response['Cache-Control'] = 'no-store'
        return response


class PlanPreview(APIView):
    def post(self, request, pk):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        t = visible_transfers(request.user).filter(pk=pk).first()
        if not t:
            return ApiResponse({'detail': 'Not found'}, status=404)
        try:
            return ApiResponse(preview_plan(t))
        except WorkflowError as exc:
            return ApiResponse({'detail': str(exc)}, status=503)


def error_response(exc):
    return ApiResponse({'detail': str(exc)}, status=409)


class Plans(APIView):
    def get(self, request, pk):
        t = get_object_or_404(visible_transfers(request.user), pk=pk)
        plans = t.plans.order_by('-version')
        if role(request.user) == Profile.Role.STUDENT:
            plans = plans.filter(status='approved')[:1]
        return ApiResponse([{'id': p.id, 'version': p.version, 'status': p.status, 'items': list(p.items.order_by('position').values('concept_id', 'concept__title_en', 'concept__title_ta', 'reason', 'position'))} for p in plans])

    def post(self, request, pk):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        t = get_object_or_404(visible_transfers(request.user), pk=pk)
        try:
            plan = save_plan(t.id, request.user, request.data.get('concept_ids'),
                             request.data.get('expected_version'), request.data.get('note', ''))
        except WorkflowError as exc:
            return error_response(exc)
        return ApiResponse({'id': plan.id, 'version': plan.version}, status=201)


class PlanDecision(APIView):
    def post(self, request, pk):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        plan = get_object_or_404(BridgePlan, pk=pk, transfer__in=visible_transfers(request.user))
        try:
            plan = decide_plan(plan.id, request.user, request.data.get('decision'))
        except WorkflowError as exc:
            return error_response(exc)
        return ApiResponse({'id': plan.id, 'status': plan.status})


class MappingDecision(APIView):
    def post(self, request, pk):
        if role(request.user) != Profile.Role.COORDINATOR:
            return ApiResponse({'detail': 'Coordinator role required'}, status=403)
        get_object_or_404(ConceptMapping, pk=pk)
        try:
            mapping = review_mapping(pk, request.user, request.data.get('decision'))
        except WorkflowError as exc:
            return error_response(exc)
        return ApiResponse({'id': mapping.id, 'status': mapping.status})


class MatchProposal(APIView):
    def post(self, request):
        if role(request.user) != Profile.Role.COORDINATOR:
            return ApiResponse({'detail': 'Coordinator role required'}, status=403)
        source = get_object_or_404(Concept, pk=request.data.get('source_id')) if str(request.data.get('source_id', '')).isdigit() else None
        curriculum = get_object_or_404(Curriculum, pk=request.data.get('curriculum_id')) if str(request.data.get('curriculum_id', '')).isdigit() else None
        if not source or not curriculum or source.curriculum_id == curriculum.id:
            return ApiResponse({'detail': 'Choose concepts from different curricula'}, status=400)
        try:
            result = propose_matches(source, curriculum, request.user)
        except WorkflowError as exc:
            return ApiResponse({'detail': str(exc)}, status=503)
        return ApiResponse(result)


class ManualMapping(APIView):
    def post(self, request):
        if role(request.user) != Profile.Role.COORDINATOR:
            return ApiResponse({'detail': 'Coordinator role required'}, status=403)
        ids = [request.data.get('source_id'), request.data.get('target_id')]
        if any(type(i) is not int for i in ids) or Concept.objects.filter(pk__in=ids).count() != 2:
            return ApiResponse({'detail': 'Choose two concepts'}, status=400)
        try:
            mapping = propose_mapping(*ids, request.user)
        except WorkflowError as exc:
            return error_response(exc)
        return ApiResponse({'id': mapping.id, 'status': mapping.status}, status=201)


class EdgeCreate(APIView):
    def post(self, request):
        if role(request.user) != Profile.Role.COORDINATOR:
            return ApiResponse({'detail': 'Coordinator role required'}, status=403)
        ids = [request.data.get('before_id'), request.data.get('after_id')]
        if any(type(i) is not int for i in ids) or Concept.objects.filter(pk__in=ids).count() != 2:
            return ApiResponse({'detail': 'Choose two different concepts'}, status=400)
        try:
            edge = add_prerequisite(*ids, request.user)
        except WorkflowError as exc:
            return error_response(exc)
        return ApiResponse({'id': edge.id}, status=201)


class CurriculumImport(APIView):
    def post(self, request):
        if role(request.user) != Profile.Role.COORDINATOR:
            return ApiResponse({'detail': 'Coordinator role required'}, status=403)
        try:
            curriculum = import_curriculum(request.FILES.get('file'), request.data.get('board'), request.data.get('version'), request.data.get('grade'), request.user)
        except WorkflowError as exc:
            return error_response(exc)
        return ApiResponse({'id': curriculum.id}, status=201)


class Curricula(APIView):
    def get(self, request):
        curricula = Curriculum.objects.order_by('board', 'version', 'grade')
        if role(request.user) != Profile.Role.COORDINATOR:
            from .knowledge import available_curricula
            curricula = curricula.filter(pk__in=available_curricula().values('pk'))
        if role(request.user) == Profile.Role.STUDENT:
            learner = LearnerProfile.objects.filter(user=request.user).first()
            curricula = curricula.filter(pk=learner.receiving_id) if learner else curricula.none()
        elif role(request.user) not in (Profile.Role.TEACHER, Profile.Role.COORDINATOR):
            curricula = curricula.none()
        return ApiResponse([{'id': c.id, 'board': c.board, 'version': c.version, 'grade': c.grade, 'language': c.language,
            'jurisdiction': c.jurisdiction, 'programme': c.programme, 'local_year': c.local_year,
            'age_min': c.age_min, 'age_max': c.age_max, 'synthetic': c.synthetic, 'publication': c.publication,
            'coverage': c.coverage, 'coverage_notes': c.coverage_notes,
            'source': {'id': c.source_id, 'title': c.source.title, 'url': c.source.url} if c.source_id else None,
            'concepts': [{'id': x.id, 'code': x.code, 'title_en': x.title_en, 'title_ta': x.title_ta,
                'strand': x.strand.code if x.strand_id else None,
                'outcomes': list(x.outcomes.values('id', 'code', 'verb', 'summary_en', 'summary_ta', 'depth',
                                                  'assessment_mode', 'source_id', 'locator'))}
                for x in c.concepts.order_by('code').select_related('strand')]} for c in curricula])


class EdgeDecision(APIView):
    def post(self, request, pk):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        edge = get_object_or_404(Prerequisite.objects.distinct(), pk=pk, before__curriculum__receiving_learners__teacher=request.user)
        try:
            edge = decide_prerequisite(edge.id, request.user, request.data.get('decision'))
        except WorkflowError as exc:
            return error_response(exc)
        return ApiResponse({'id': edge.id, 'status': edge.status})


class Revision(APIView):
    def get(self, request, pk):
        t = get_object_or_404(visible_transfers(request.user), pk=pk)
        response = ApiResponse({'revision': revision(t, role(request.user) == Profile.Role.TEACHER)})
        response['Cache-Control'] = 'no-store'
        return response


class StudentProgress(APIView):
    def get(self, request, synthetic_id):
        learners = LearnerProfile.objects.all()
        if role(request.user) == Profile.Role.TEACHER:
            learners = learners.filter(teacher=request.user)
        elif role(request.user) == Profile.Role.STUDENT:
            learners = learners.filter(user=request.user)
        else:
            learners = learners.none()
        learner = get_object_or_404(learners, synthetic_id=synthetic_id)
        from django.db.models import Count, Q
        results = AssessmentResult.objects.filter(assessment__transfer__learner=learner).annotate(total=Count('responses'), correct=Count('responses', filter=Q(responses__correct=True), distinct=True)).order_by('id')
        transfer = learner.transfers.first()
        response = ApiResponse({'student': learner.synthetic_id, 'results': list(results.values('id', 'created_at', 'total', 'correct')), 'progress': transfer_progress(transfer) if transfer else None})
        response['Cache-Control'] = 'no-store'
        return response


class Learners(APIView):
    def get(self, request):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        return ApiResponse(list(LearnerProfile.objects.filter(teacher=request.user).values('id', 'synthetic_id', 'grade', 'language', 'previous_id', 'receiving_id')))

    def post(self, request):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        try:
            learner = provision_learner(request.user, request.data.get('synthetic_id'), request.data.get('previous_id'), request.data.get('receiving_id'), request.data.get('language', 'en'))
        except WorkflowError as exc:
            return error_response(exc)
        response = ApiResponse({'id': learner.id, 'username': learner.user.username}, status=201)
        response['Cache-Control'] = 'no-store'
        return response


class LearnerDetail(APIView):
    def patch(self, request, pk):
        if role(request.user) != Profile.Role.TEACHER:
            return ApiResponse({'detail': 'Teacher role required'}, status=403)
        learner = get_object_or_404(LearnerProfile, pk=pk, teacher=request.user)
        try:
            learner = update_learner_language(learner.id, request.user, request.data.get('language'))
        except WorkflowError as exc:
            return error_response(exc)
        return ApiResponse({'id': learner.id, 'language': learner.language})
