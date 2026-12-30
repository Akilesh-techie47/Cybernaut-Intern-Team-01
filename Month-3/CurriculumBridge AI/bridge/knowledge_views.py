from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from .views import APIView, role, visible_transfers
from .models import Concept, ConceptMapping, Curriculum, MappingCorrection
from .services import WorkflowError
from .knowledge import (annotate_mapping, comparison_details, publish_curriculum,
                        register_source, request_correction, resolve_correction)
from .knowledge_imports import execute_import, review_import, stage_import
from .models import CurriculumImportBatch
from .transfer_coverage import review_coverage


class KnowledgeAction(APIView):
    def post(self, request, operation, pk=None):
        user, data = request.user, request.data
        expected = 'teacher' if operation == 'correction' else 'coordinator'
        if role(user) != expected:
            return Response({'detail': 'Role required'}, status=403)
        try:
            if operation == 'source':
                obj = register_source(data, user)
            elif operation == 'stage':
                obj = stage_import(data, user)
            elif operation == 'review':
                get_object_or_404(CurriculumImportBatch, pk=pk)
                obj = review_import(pk, user, data.get('decision'), data.get('note'))
            elif operation == 'import':
                obj = execute_import(int(data['batch_id']), user)
            elif operation == 'publish':
                get_object_or_404(Curriculum, pk=pk)
                obj = publish_curriculum(pk, user)
            elif operation == 'annotate':
                get_object_or_404(ConceptMapping, pk=pk)
                obj = annotate_mapping(pk, user, data.get('relation'), data.get('rationale'), data.get('evidence'),
                                       data.get('source_outcome'), data.get('target_outcome'))
            elif operation == 'correction':
                transfer = get_object_or_404(visible_transfers(user), pk=pk)
                obj = request_correction(transfer, int(data['mapping_id']), int(data['target_id']), data.get('reason'), user)
            elif operation == 'resolve':
                get_object_or_404(MappingCorrection, pk=pk)
                obj = resolve_correction(pk, user, data.get('decision'))
            else:
                return Response({'detail': 'Unknown operation'}, status=404)
        except (WorkflowError, ValueError, TypeError, KeyError, ConceptMapping.DoesNotExist, Concept.DoesNotExist,
                CurriculumImportBatch.DoesNotExist) as exc:
            return Response({'detail': str(exc) if isinstance(exc, WorkflowError) else 'Invalid input'}, status=400)
        return Response({'id': obj.id}, status=201)


class ImportBatchDetail(APIView):
    def get(self, request, pk):
        if role(request.user) != 'coordinator':
            return Response({'detail': 'Role required'}, status=403)
        batch = get_object_or_404(CurriculumImportBatch, pk=pk)
        return Response({'id': batch.pk, 'state': batch.state, 'digest': batch.digest,
                         'payload': batch.payload, 'source_snapshot': batch.source_snapshot, 'review_note': batch.review_note,
                         'curriculum_id': batch.curriculum_id})


class TransferCoverageAction(APIView):
    def get(self, request, pk):
        if role(request.user) != 'teacher':
            return Response({'detail': 'Teacher role required'}, status=403)
        transfer = get_object_or_404(visible_transfers(request.user), pk=pk)
        return Response(list(transfer.coverage_reviews.order_by('-id').values(
            'id', 'target_id', 'target_outcome_id', 'source_id', 'source_outcome_id', 'mapping_id',
            'classification', 'rationale', 'reviewer_id', 'created_at')))

    def post(self, request, pk):
        if role(request.user) != 'teacher':
            return Response({'detail': 'Teacher role required'}, status=403)
        get_object_or_404(visible_transfers(request.user), pk=pk)
        try:
            review = review_coverage(pk, request.user, request.data)
        except WorkflowError as exc:
            return Response({'detail': str(exc)}, status=400)
        return Response({'id': review.pk}, status=201)


class TransferComparison(APIView):
    def get(self, request, pk):
        if role(request.user) != 'teacher':
            return Response({'detail': 'Teacher role required'}, status=403)
        transfer = get_object_or_404(visible_transfers(request.user), pk=pk)
        rows = comparison_details(transfer)
        return Response([{'id': r['id'], 'source_id': r['source_id'], 'target_id': r['target_id'],
                          'status': r['status'], 'relation': r['relation'], 'score': r['score'],
                          'rationale': r['rationale'], 'evidence': r['evidence'],
                          'source_version': r['source_curriculum'].version,
                          'target_version': r['target_curriculum'].version,
                          'source_outcomes': list(r['source'].outcomes.values('code', 'summary_en', 'depth', 'assessment_mode', 'locator', 'source_id')),
                          'target_outcomes': list(r['target'].outcomes.values('code', 'summary_en', 'depth', 'assessment_mode', 'locator', 'source_id'))}
                         for r in rows])
