from .languages import LANGUAGE_CODES
import http.client
from collections import defaultdict
import json
import csv
import io
import re
import hashlib
import uuid
import urllib.error
import urllib.request
import urllib.parse
import ipaddress
import networkx as nx
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from .models import (AssessmentResult, AuditEvent, BridgePlan, Concept, ConceptMapping, PlanItem, Prerequisite, ReviewDecision, Transfer)


class WorkflowError(ValueError):
    pass


class SubmissionConflict(WorkflowError):
    pass


def sqlite_write_conflict(function):
    """Translate SQLite lock contention into a retryable workflow conflict."""
    from functools import wraps
    from django.db import OperationalError, connection

    @wraps(function)
    def guarded(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except OperationalError as exc:
            if connection.vendor == 'sqlite' and 'locked' in str(exc).lower():
                raise SubmissionConflict('Another update is in progress. Reload and retry') from exc
            raise
    return guarded


def audit(actor, action, ref):
    AuditEvent.objects.create(actor=actor, action=action, object_ref=ref)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def call_ml(path, payload=None):
    if path not in ('/ml/plan', '/ml/match', '/health') or not settings.CB_ML_TOKEN:
        raise WorkflowError('Internal service is not configured')
    try:
        base = urllib.parse.urlsplit(settings.CB_ML_URL)
        private = base.hostname == 'localhost' or base.hostname in settings.CB_ML_ALLOWED_HOSTS
        if not private and base.hostname:
            try:
                address = ipaddress.ip_address(base.hostname)
                private = address.is_loopback or any(address in ipaddress.ip_network(net) for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', 'fc00::/7'))
            except ValueError:
                private = False
        if base.scheme not in ('http', 'https') or not private or base.username or base.password or base.query or base.fragment or base.path not in ('', '/'):
            raise WorkflowError('Internal service URL must use a loopback or private IP address')
        if (path == '/health') != (payload is None):
            raise WorkflowError('Invalid service request')
        req = urllib.request.Request(settings.CB_ML_URL.rstrip('/') + path, data=None if payload is None else json.dumps(payload).encode(), headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + settings.CB_ML_TOKEN}, method='GET' if payload is None else 'POST')
        with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open(req, timeout=2 if path == '/health' else 5) as response:
            body = response.read(1024 * 1024 + 1)
            if len(body) > 1024 * 1024:
                raise WorkflowError('Internal service unavailable')
            return json.loads(body)
    except WorkflowError:
        raise
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
        raise WorkflowError('Internal service unavailable') from exc


def gap_report(transfer, *, include_coverage=True):
    from .transfer_coverage import coverage_rows
    learner = transfer.learner
    concepts = learner.receiving.concepts.order_by('code')
    coverage = coverage_rows(transfer) if include_coverage else {}
    from .catalogue_references import references_for
    prerequisites = defaultdict(list)
    if include_coverage:
        for edge in Prerequisite.objects.filter(after__curriculum=learner.receiving).select_related('before'):
            prerequisites[edge.after_id].append({'id': edge.before_id, 'title_en': edge.before.title_en,
                'title_ta': edge.before.title_ta, 'status': edge.status, 'evidence': edge.evidence})
    evidence = defaultdict(list)
    from .models import Response
    latest_by_concept = {}
    responses = Response.objects.filter(result__assessment__transfer=transfer).select_related('question').order_by('-result__created_at', '-result_id', 'question_id')
    for response in responses:
        concept_id = response.question.concept_id
        latest_by_concept.setdefault(concept_id, response.result_id)
        if latest_by_concept[concept_id] == response.result_id:
            evidence[concept_id].append({'question_id': response.question_id, 'prompt_en': response.question.prompt_en, 'prompt_ta': response.question.prompt_ta, 'answer': response.answer, 'correct': response.correct, 'language_confusion': response.language_confusion})
    result = []
    concepts = concepts.select_related('curriculum__source').prefetch_related('outcomes__source')
    for concept in concepts:
        answers = evidence[concept.id]
        status = 'untested' if not answers else ('review' if any(a['language_confusion'] for a in answers) else ('secure' if all(a['correct'] for a in answers) else 'practice'))
        source = concept.curriculum.source
        result.append({'id': concept.id, 'code': concept.code, 'title_en': concept.title_en, 'title_ta': concept.title_ta,
                       'localized_titles': concept.localized_titles, 'synthetic': concept.curriculum.synthetic,
                       'curriculum_match': any(r['classification'] in ('shared', 'earlier', 'later') for r in coverage.get(concept.id, [])),
                       'coverage': coverage.get(concept.id, []), 'prerequisites': prerequisites[concept.id],
                       'catalogue_references': references_for(concept) if include_coverage else [],
                       'evidence_status': status, 'answers': answers,
                       'version': concept.curriculum.version,
                       'source': {'title': source.title, 'url': source.url} if source else None,
                       'outcomes': [{'summary_en': o.summary_en, 'summary_ta': o.summary_ta,
                                     'localized_summaries': o.localized_summaries, 'depth': o.depth,
                                     'assessment_mode': o.assessment_mode, 'locator': o.locator,
                                     'source_url': o.source.url} for o in concept.outcomes.all()]})
    return result


def current_result(transfer):
    return AssessmentResult.objects.filter(assessment__transfer=transfer).order_by('-created_at', '-id').first()


def revision(transfer, teacher=False):
    plans = transfer.plans.all() if teacher else transfer.plans.filter(status='approved')
    data = [list(plans.order_by('id').values_list('id', 'status')),
            list(transfer.assessments.order_by('id').values_list('id', flat=True)),
            list(AssessmentResult.objects.filter(assessment__transfer=transfer).order_by('id').values_list('id', flat=True))]
    if teacher:
        data.append(list(Prerequisite.objects.filter(before__curriculum=transfer.learner.receiving).order_by('id').values_list('id', 'status')))
        data.append(list(ConceptMapping.objects.filter(source__curriculum=transfer.learner.previous, target__curriculum=transfer.learner.receiving).order_by('id').values_list('id', 'status', 'relation', 'confidence', 'source_outcome_id', 'target_outcome_id')))
        data.append(list(transfer.coverage_reviews.order_by('id').values_list('id', flat=True)))
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def validate_order(transfer, ids):
    if not isinstance(ids, list) or any(type(i) is not int for i in ids) or len(ids) != len(set(ids)):
        raise WorkflowError('Provide unique concept IDs')
    report = {c['id']: c for c in gap_report(transfer, include_coverage=False)}
    if any(i not in report or report[i]['evidence_status'] == 'secure' for i in ids):
        raise WorkflowError('Only receiving concepts needing assessment or practice can be included')
    graph = nx.DiGraph()
    graph.add_nodes_from(report)
    graph.add_edges_from(Prerequisite.objects.filter(before_id__in=report, after_id__in=report, status='verified').values_list('before_id', 'after_id'))
    if not nx.is_directed_acyclic_graph(graph):
        raise WorkflowError('Prerequisite graph contains a cycle')
    positions = {i: n for n, i in enumerate(ids)}
    for i in ids:
        for before in nx.ancestors(graph, i):
            if report[before]['evidence_status'] != 'secure' and (before not in positions or positions[before] >= positions[i]):
                raise WorkflowError('Include each unconfirmed prerequisite before its dependent concept')
    return report


def evidence_reason(concept):
    reason = {'practice': 'Diagnostic evidence indicates practice', 'review': 'Language confusion flagged. Review with the learner'}.get(concept['evidence_status'], 'No diagnostic evidence yet. Assess first')
    if concept['answers']:
        reason += '. Evidence questions ' + ', '.join(str(a['question_id']) for a in concept['answers'])
    return reason


def require_transfer_teacher(transfer, actor):
    from .models import Profile
    if (transfer.learner.teacher_id != actor.pk or
            not Profile.objects.filter(user=actor, role=Profile.Role.TEACHER).exists()):
        raise WorkflowError('Assigned teacher required')


def plan_context_hash(transfer):
    edges = list(Prerequisite.objects.filter(after__curriculum=transfer.learner.receiving)
                 .order_by('id').values_list('id', 'before_id', 'after_id', 'status'))
    mappings = list(ConceptMapping.objects.filter(source__curriculum=transfer.learner.previous,
        target__curriculum=transfer.learner.receiving).order_by('id').values_list(
            'id', 'status', 'relation', 'confidence', 'source_outcome_id', 'target_outcome_id', 'rationale', 'evidence'))
    reviews = list(transfer.coverage_reviews.order_by('id').values_list('id', flat=True))
    from .catalog_models import CatalogueTeachingReference
    refs = list(CatalogueTeachingReference.objects.filter(outcome__concept__curriculum_id__in=[
        transfer.learner.previous_id, transfer.learner.receiving_id]).order_by('id').values_list('id', 'status',
            'annotation__entry__is_current', 'annotation__entry__review_status',
            'annotation__entry__checked_on', 'annotation__annotation_review__decision'))
    return hashlib.sha256(json.dumps([edges, mappings, reviews, refs], default=str).encode()).hexdigest()


def lock_plan_context(transfer):
    from .models import Curriculum
    from .catalog_models import CatalogueEntry, CatalogueTeachingReference
    ids = [transfer.learner.previous_id, transfer.learner.receiving_id]
    list(Curriculum.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
    entries = CatalogueTeachingReference.objects.filter(
        outcome__concept__curriculum_id__in=ids).values_list('annotation__entry_id', flat=True)
    list(CatalogueEntry.objects.select_for_update().filter(pk__in=entries).order_by('pk'))

@sqlite_write_conflict
@transaction.atomic
def save_plan(transfer_id, actor, ids, expected_version, note=''):
    transfer = Transfer.objects.select_for_update().get(pk=transfer_id)
    require_transfer_teacher(transfer, actor)
    if not isinstance(note, str) or len(note.strip()) > 500:
        raise WorkflowError('Provide a short plan review note')
    lock_plan_context(transfer)
    latest = transfer.plans.order_by('-version').first()
    version = latest.version if latest else 0
    if type(expected_version) is not int or expected_version != version:
        raise WorkflowError('Plan changed. Reload before editing')
    report = validate_order(transfer, ids)
    plan = BridgePlan.objects.create(transfer=transfer, version=version + 1, source_result=current_result(transfer),
                                     review_context_hash=plan_context_hash(transfer), review_note=note.strip())
    for position, i in enumerate(ids):
        c = report[i]
        PlanItem.objects.create(plan=plan, concept_id=i, position=position, reason=evidence_reason(c))
    audit(actor, 'plan.draft', f'plan:{plan.id}')
    if version:
        audit(actor, 'plan.revise', f'plan:{plan.id}')
    return plan


@sqlite_write_conflict
@transaction.atomic
def decide_plan(plan_id, actor, decision):
    plan = BridgePlan.objects.select_related('transfer').get(pk=plan_id)
    transfer = Transfer.objects.select_for_update().get(pk=plan.transfer_id)
    require_transfer_teacher(transfer, actor)
    plan = BridgePlan.objects.select_for_update().get(pk=plan_id)
    latest = transfer.plans.order_by('-version').first()
    if decision not in ('approved', 'rejected') or plan.status != 'draft' or latest.id != plan.id:
        raise WorkflowError('Only the latest draft can be reviewed')
    if decision == 'approved':
        lock_plan_context(transfer)
        result = current_result(transfer)
        if plan.source_result_id != (result.id if result else None):
            raise WorkflowError('Diagnostic evidence changed. Generate a new draft')
        if plan.review_context_hash != plan_context_hash(transfer):
            raise WorkflowError('Coverage or prerequisites changed. Generate a new draft')
        ids = list(plan.items.order_by('position').values_list('concept_id', flat=True))
        if not ids:
            raise WorkflowError('An empty plan cannot be approved')
        validate_order(transfer, ids)
    plan.status = decision
    plan.save(update_fields=['status'])
    ReviewDecision.objects.create(plan=plan, reviewer=actor, decision=decision)
    audit(actor, 'plan.' + decision, f'plan:{plan.id}')
    return plan


def lock_mapping_target(mapping_id):
    from .models import Curriculum
    target_curriculum = ConceptMapping.objects.values_list('target__curriculum_id', flat=True).get(pk=mapping_id)
    Curriculum.objects.select_for_update().get(pk=target_curriculum)
    return ConceptMapping.objects.select_for_update().get(pk=mapping_id)


@transaction.atomic
def review_mapping(mapping_id, actor, decision):
    from .knowledge import require_role
    from .models import Profile
    require_role(actor, Profile.Role.COORDINATOR)
    if decision not in ('verified', 'rejected'):
        raise WorkflowError('Invalid decision')
    mapping = lock_mapping_target(mapping_id)
    if mapping.status != 'pending':
        raise WorkflowError('Mapping already reviewed')
    needs_outcomes = (not mapping.source.curriculum.synthetic or not mapping.target.curriculum.synthetic
                      or mapping.source.outcomes.exists() or mapping.target.outcomes.exists())
    if decision == 'verified' and needs_outcomes:
        if (mapping.relation == 'unknown' or not mapping.evidence.strip() or not mapping.rationale.strip()
                or not mapping.source_outcome_id or not mapping.target_outcome_id
                or not mapping.source.outcomes.filter(pk=mapping.source_outcome_id).exists()
                or not mapping.target.outcomes.filter(pk=mapping.target_outcome_id).exists()):
            raise WorkflowError('Record comparison evidence before verification')
        mapping.confidence = 'review'
    mapping.status, mapping.reviewer = decision, actor
    mapping.save(update_fields=['status', 'reviewer', 'confidence'])
    from .knowledge import mapping_snapshot
    mapping_snapshot(mapping, actor)
    audit(actor, 'mapping.' + decision, f'mapping:{mapping.id}')
    return mapping


@transaction.atomic
def add_prerequisite(before_id, after_id, actor, evidence=''):
    from .knowledge import require_role
    from .models import Profile
    require_role(actor, Profile.Role.COORDINATOR)
    before = Concept.objects.get(pk=before_id)
    after = Concept.objects.get(pk=after_id)
    if before.curriculum_id != after.curriculum_id:
        raise WorkflowError('Prerequisites must be in the same curriculum')
    from .models import Curriculum
    Curriculum.objects.select_for_update().get(pk=before.curriculum_id)
    ids = Concept.objects.filter(curriculum_id=before.curriculum_id).values_list('id', flat=True)
    graph = nx.DiGraph()
    graph.add_nodes_from(ids)
    graph.add_edges_from(Prerequisite.objects.filter(before_id__in=ids, after_id__in=ids).exclude(status='rejected').values_list('before_id', 'after_id'))
    graph.add_edge(before_id, after_id)
    if not nx.is_directed_acyclic_graph(graph) or Prerequisite.objects.filter(before=before, after=after).exists():
        raise WorkflowError('Duplicate or cyclic prerequisite')
    if not isinstance(evidence, str) or len(evidence) > 1000 or (not before.curriculum.synthetic and not evidence.strip()):
        raise WorkflowError('Provide prerequisite evidence')
    edge = Prerequisite.objects.create(before=before, after=after, proposed_by=actor, evidence=evidence.strip())
    audit(actor, 'prerequisite.propose', f'edge:{edge.id}')
    return edge


@transaction.atomic
def decide_prerequisite(edge_id, actor, decision):
    from .knowledge import require_role
    from .models import Curriculum, LearnerProfile, Profile
    require_role(actor, Profile.Role.TEACHER)
    edge = Prerequisite.objects.select_related('before').get(pk=edge_id)
    if not LearnerProfile.objects.filter(teacher=actor, receiving_id=edge.before.curriculum_id).exists():
        raise WorkflowError('Assigned learner required')
    Curriculum.objects.select_for_update().get(pk=edge.before.curriculum_id)
    edge = Prerequisite.objects.select_for_update().get(pk=edge_id)
    if edge.status != 'pending' or decision not in ('verified', 'rejected'):
        raise WorkflowError('Only pending prerequisites can be reviewed')
    if decision == 'verified' and not edge.before.curriculum.synthetic and not edge.evidence.strip():
        raise WorkflowError('Provide prerequisite evidence')
    edge.status, edge.verified_by = decision, actor
    edge.save(update_fields=['status', 'verified_by'])
    audit(actor, 'prerequisite.' + decision, f'edge:{edge.id}')
    return edge


@transaction.atomic
def import_curriculum(upload, board, version, grade, actor):
    from .models import Curriculum
    if not upload or upload.size > 256 * 1024 or not isinstance(board, str) or not isinstance(version, str):
        raise WorkflowError('Provide a CSV up to 256 KB and a board and version')
    board, version = board.strip(), version.strip()
    if not board or len(board) > 60 or not version or len(version) > 24 or str(grade) not in ('5', '6', '7'):
        raise WorkflowError('Invalid curriculum details')
    try:
        reader = csv.DictReader(io.StringIO(upload.read().decode('utf-8-sig'), newline=''))
        if reader.fieldnames != ['code', 'title_en', 'title_ta', 'description', 'term']:
            raise WorkflowError('Expected code,title_en,title_ta,description,term columns')
        rows = []
        codes = set()
        for row in reader:
            if len(rows) >= 500 or None in row or any(v is None for v in row.values()):
                raise WorkflowError('Invalid row or more than 500 rows')
            row = {k: v.strip() for k, v in row.items()}
            if not re.fullmatch(r'[A-Z0-9_-]{1,32}', row['code']) or row['code'] in codes or not row['title_en'] or not row['title_ta'] or len(row['title_en']) > 120 or len(row['title_ta']) > 120 or len(row['description']) > 1000 or len(row['term']) > 24:
                raise WorkflowError('Invalid or duplicate concept row')
            codes.add(row['code'])
            rows.append(row)
    except (UnicodeError, csv.Error) as exc:
        raise WorkflowError('Invalid UTF-8 CSV') from exc
    if not rows:
        raise WorkflowError('CSV has no concepts')
    key = {'board': board, 'version': version, 'grade': int(grade), 'language': 'en-ta'}
    if Curriculum.objects.filter(**key).exists():
        raise WorkflowError('Curriculum version already exists')
    from django.db import IntegrityError
    try:
        with transaction.atomic():
            curriculum = Curriculum.objects.create(**key)
            Concept.objects.bulk_create([Concept(curriculum=curriculum, **row) for row in rows])
    except IntegrityError as exc:
        raise WorkflowError('Curriculum version already exists') from exc
    audit(actor, 'curriculum.import', f'curriculum:{curriculum.id}')
    return curriculum


@transaction.atomic
def create_assessment(transfer_id, actor, rows):
    from .models import Assessment, Question
    transfer = Transfer.objects.select_for_update().get(pk=transfer_id)
    require_transfer_teacher(transfer, actor)
    if not 1 <= len(rows) <= 20:
        raise WorkflowError('Provide between 1 and 20 questions')
    concepts = set(transfer.learner.receiving.concepts.values_list('id', flat=True))
    for row in rows:
        if row['concept_id'] not in concepts or not all(isinstance(row[k], str) and 0 < len(row[k].strip()) <= limit for k, limit in [('prompt_en', 240), ('prompt_ta', 240), ('answer', 80)]):
            raise WorkflowError('Each question needs a receiving concept, both prompts and a short answer')
    assessment = Assessment.objects.create(transfer=transfer)
    Question.objects.bulk_create([Question(assessment=assessment, **row) for row in rows])
    audit(actor, 'diagnostic.create', f'assessment:{assessment.id}')
    return assessment


def propose_matches(source, curriculum, actor):
    from .knowledge import require_role
    from .models import Profile
    require_role(actor, Profile.Role.COORDINATOR)
    from .knowledge import available_curricula, mapping_snapshot
    if not available_curricula().filter(pk=source.curriculum_id).exists() or not available_curricula().filter(pk=curriculum.id).exists():
        raise WorkflowError('Publish curriculum before proposing mappings')
    from .subjects import subject_id
    canonical = lambda text: subject_id(text) or text.casefold().strip()
    if source.curriculum_id == curriculum.id or canonical(source.curriculum.subject) != canonical(curriculum.subject):
        raise WorkflowError('Choose different curricula in the same subject')
    candidates = list(curriculum.concepts.order_by('id')[:500])
    from .subjects import subject_id
    target_context = {'subject': subject_id(curriculum.subject) or curriculum.subject.casefold(),
                      'curriculum': curriculum.board, 'version': curriculum.version,
                      'grade': curriculum.local_year or str(curriculum.grade or '')}
    result = call_ml('/ml/match', {'mode': 'structured', 'query': match_features(source),
                                  'target_context': target_context, 'candidates': [{'id': c.id, 'features': match_features(c)} for c in candidates]})
    allowed = {c.id for c in candidates}
    if not isinstance(result, dict) or not isinstance(result.get('matches'), list) or len(result['matches']) > 3:
        raise WorkflowError('Invalid internal matching response')
    seen = set()
    for match in result['matches']:
        if not isinstance(match, dict) or type(match.get('id')) is not int or match['id'] not in allowed or match['id'] in seen or type(match.get('score')) not in (int, float) or not 0 <= match['score'] <= 1:
            raise WorkflowError('Invalid internal matching response')
        seen.add(match['id'])
    with transaction.atomic():
        from .models import Curriculum
        Curriculum.objects.select_for_update().get(pk=curriculum.pk)
        for match in result['matches']:
            if match['id'] not in allowed:
                raise WorkflowError('Invalid service response')
            obj, created = ConceptMapping.objects.select_for_update().get_or_create(source=source, target_id=match['id'],
                defaults={'score': match['score'], 'confidence': match.get('confidence') if match.get('confidence') in ('low', 'ambiguous', 'review') else 'low',
                          'rationale': 'Structured feature suggestion; human review required',
                          'evidence': json.dumps(match.get('explanation', {}))})
            if created:
                mapping_snapshot(obj, actor)
                audit(actor, 'mapping.propose', f'mapping:{obj.id}')
            elif (obj.status == 'pending' and obj.relation == 'unknown'
                  and not obj.source_outcome_id and not obj.target_outcome_id
                  and obj.rationale in ('Structured keyword suggestion; human review required',
                                        'Structured feature suggestion; human review required')):
                obj.score = match['score']
                obj.confidence = match.get('confidence') if match.get('confidence') in ('low', 'ambiguous', 'review') else 'low'
                obj.rationale = 'Structured feature suggestion; human review required'
                obj.evidence = json.dumps(match.get('explanation', {}))
                obj.save(update_fields=['score', 'confidence', 'rationale', 'evidence'])
                mapping_snapshot(obj, actor)
                audit(actor, 'mapping.rescore', f'mapping:{obj.id}')
    return result


@transaction.atomic
def propose_mapping(source_id, target_id, actor):
    from .knowledge import require_role
    from .models import Profile
    require_role(actor, Profile.Role.COORDINATOR)
    from .knowledge import available_curricula, mapping_snapshot
    source = Concept.objects.get(pk=source_id)
    target = Concept.objects.get(pk=target_id)
    from .subjects import subject_id
    canonical = lambda text: subject_id(text) or text.casefold().strip()
    if source.curriculum_id == target.curriculum_id or canonical(source.curriculum.subject) != canonical(target.curriculum.subject):
        raise WorkflowError('Mappings must connect different curricula in the same subject')
    if available_curricula().filter(pk__in=[source.curriculum_id, target.curriculum_id]).count() != 2:
        raise WorkflowError('Publish curriculum before proposing mappings')
    from .models import Curriculum
    Curriculum.objects.select_for_update().get(pk=target.curriculum_id)
    mapping, created = ConceptMapping.objects.get_or_create(source=source, target=target)
    if not created:
        raise WorkflowError('Mapping already exists')
    mapping_snapshot(mapping, actor)
    audit(actor, 'mapping.propose', f'mapping:{mapping.id}')
    return mapping


def match_features(concept):
    from .learning_locales import INDEX, TITLES
    from .subjects import subject_id
    localized = {k: list(v) for k, v in concept.localized_labels.items()}
    for lang, title in concept.localized_titles.items():
        values = localized.setdefault(lang, [])
        if title not in values and len(values) < 10:
            values.append(title)
    key = (concept.code, concept.title_en)
    if concept.curriculum.synthetic and key in TITLES:
        for lang in sorted(INDEX.keys() - {'ta'}):
            localized.setdefault(lang, [])
            alias = TITLES[key][INDEX[lang]]
            if alias not in localized[lang] and len(localized[lang]) < 10:
                localized[lang].append(alias)
    return {'context': {'subject': subject_id(concept.curriculum.subject) or concept.curriculum.subject.casefold(), 'curriculum': concept.curriculum.board,
                        'version': concept.curriculum.version, 'grade': concept.curriculum.local_year or str(concept.curriculum.grade or '')},
            'en': [concept.title_en, *concept.aliases_en], 'ta': [concept.title_ta, *concept.aliases_ta],
            'transliterations': concept.transliterations[:12],
            'localized': localized,
            'source_refs': [f'{o.source.url}#{o.locator}' for o in concept.outcomes.select_related('source').order_by('code')[:12]],
            'stage': concept.curriculum.local_year or f'Local grade {concept.curriculum.grade}',
            'strand': concept.strand.title_en if concept.strand_id else '',
            'verbs': sorted(set(concept.outcomes.values_list('verb', flat=True)))[:12],
            'prerequisites': sorted(set(concept.incoming_edges.filter(status='verified').values_list('before__title_en', flat=True)))[:12]}


@transaction.atomic
def provision_learner(actor, synthetic_id, previous_id, receiving_id, language):
    from django.contrib.auth import get_user_model
    from django.db import IntegrityError
    from .models import Curriculum, LearnerProfile, Profile
    if not Profile.objects.filter(user=actor, role=Profile.Role.TEACHER).exists():
        raise WorkflowError('Teacher role required')
    if not isinstance(synthetic_id, str) or not re.fullmatch(r'SYN-[A-Z0-9]{3,16}', synthetic_id):
        raise WorkflowError('Use a synthetic ID such as SYN-003')
    if language not in LANGUAGE_CODES or str(previous_id) == str(receiving_id):
        raise WorkflowError('Choose different curricula and a supported language')
    try:
        previous = Curriculum.objects.get(pk=int(previous_id))
        receiving = Curriculum.objects.get(pk=int(receiving_id))
    except (ValueError, TypeError, Curriculum.DoesNotExist) as exc:
        raise WorkflowError('Choose valid curricula') from exc
    from .knowledge import available_curricula
    if available_curricula().filter(pk__in=[previous.id, receiving.id]).count() != 2:
        raise WorkflowError('Choose published curricula')
    try:
        with transaction.atomic():
            user = get_user_model().objects.create_user(username='learner-' + synthetic_id)
            Profile.objects.create(user=user, role=Profile.Role.STUDENT)
            learner = LearnerProfile(user=user, teacher=actor, synthetic_id=synthetic_id, grade=receiving.grade, previous=previous, receiving=receiving, language=language)
            learner.full_clean()
            learner.save()
    except (IntegrityError, ValidationError) as exc:
        raise WorkflowError('Synthetic ID already exists or learner data is invalid') from exc
    audit(actor, 'learner.create', f'learner:{learner.id}')
    return learner


@transaction.atomic
def update_learner_language(learner_id, actor, language):
    from .models import LearnerProfile
    if language not in LANGUAGE_CODES:
        raise WorkflowError('Choose a supported language')
    learner = LearnerProfile.objects.select_for_update().get(pk=learner_id, teacher=actor)
    learner.language = language
    learner.save(update_fields=['language'])
    audit(actor, 'learner.language', f'learner:{learner.id}')
    return learner


def preview_plan(transfer):
    from .models import Prerequisite
    concepts = gap_report(transfer)
    ids = [c['id'] for c in concepts]
    edges = list(Prerequisite.objects.filter(before_id__in=ids, after_id__in=ids, status='verified').values_list('before_id', 'after_id'))
    result = call_ml('/ml/plan', {'concepts': [{'id': c['id'], 'status': c['evidence_status']} for c in concepts], 'edges': edges})
    report = {c['id']: c for c in concepts}
    try:
        if not isinstance(result, dict) or result.get('preview') is not True or not isinstance(result.get('items'), list):
            raise WorkflowError('Incomplete service response')
        items = result['items']
        if any(not isinstance(item, dict) or type(item.get('id')) is not int for item in items):
            raise WorkflowError('Incomplete service response')
        ids = [item['id'] for item in items]
        validate_order(transfer, ids)
        if set(ids) != {c['id'] for c in concepts if c['evidence_status'] != 'secure'}:
            raise WorkflowError('Incomplete service response')
        edge_details = defaultdict(list)
        for edge in Prerequisite.objects.filter(before_id__in=report, after_id__in=report, status='verified').select_related('before'):
            edge_details[edge.after_id].append({'id': edge.before_id, 'title_en': edge.before.title_en,
                'title_ta': edge.before.title_ta, 'evidence': edge.evidence})
        mappings = defaultdict(list)
        for mapping in ConceptMapping.objects.filter(source__curriculum_id=transfer.learner.previous_id,
                target__curriculum_id=transfer.learner.receiving_id, status='verified').select_related('source__curriculum'):
            mappings[mapping.target_id].append({'title': mapping.source.title_en,
                'version': mapping.source.curriculum.version, 'relation': mapping.relation})
        return {'preview': True, 'items': [{'id': i, 'action': 'practice' if report[i]['evidence_status'] == 'practice' else 'assess',
            'prerequisites': sorted(a for a, b in edges if b == i), 'prerequisite_details': edge_details.get(i, []),
            'mappings': mappings.get(i, []), 'reason': evidence_reason(report[i]), 'evidence': report[i]['answers'],
            'coverage': report[i]['coverage'], 'source': report[i]['source'], 'version': report[i]['version'],
            'evidence_status': report[i]['evidence_status'],
            'required_for': [{'id': b, 'title_en': report[b]['title_en'], 'title_ta': report[b]['title_ta']}
                             for a, b in edges if a == i and b in ids]} for i in ids]}
    except (KeyError, TypeError, WorkflowError) as exc:
        raise WorkflowError('Invalid internal planning response') from exc


@transaction.atomic
def submit_answers(transfer_id, actor, answers, flags, assessment_id, submission_key):
    from .models import Assessment, Response
    try:
        key = uuid.UUID(str(submission_key))
        assessment_id = int(assessment_id)
    except (ValueError, TypeError, AttributeError) as exc:
        raise WorkflowError('Provide an assessment ID and submission key') from exc
    transfer = Transfer.objects.select_for_update().get(pk=transfer_id)
    existing = AssessmentResult.objects.filter(submission_key=key).first()
    if existing and (existing.assessment_id != assessment_id or existing.assessment.transfer_id != transfer.id):
        raise SubmissionConflict('Submission key already used')
    assessment = Assessment.objects.filter(transfer=transfer).order_by('-id').first()
    if not existing and (not assessment or assessment.id != assessment_id):
        raise SubmissionConflict('Diagnostic changed. Reload before submitting')
    questions = list((existing.assessment if existing else assessment).questions.order_by('id'))
    valid = {str(q.id) for q in questions}
    if not isinstance(flags, list) or any(str(i) not in valid for i in flags) or not isinstance(answers, dict) or set(answers) != valid or any(not isinstance(v, str) or not v.strip() or len(v) > 80 for v in answers.values()):
        raise WorkflowError('Provide one short answer per question')
    flagged = {str(i) for i in flags}
    if existing:
        saved = {str(r.question_id): (r.answer, r.language_confusion) for r in existing.responses.all()}
        supplied = {str(q.id): (answers[str(q.id)].strip(), str(q.id) in flagged) for q in questions}
        if saved != supplied:
            raise SubmissionConflict('Submission key was used with different answers')
        return existing
    from django.db import IntegrityError
    try:
        with transaction.atomic():
            result = AssessmentResult.objects.create(assessment=assessment, submission_key=key)
    except IntegrityError as exc:
        raise SubmissionConflict('Submission key already used') from exc
    Response.objects.bulk_create([Response(result=result, question=q, answer=answers[str(q.id)].strip(), correct=answers[str(q.id)].strip().casefold() == q.answer.strip().casefold(), language_confusion=str(q.id) in flagged) for q in questions])
    audit(actor, 'diagnostic.submit', f'result:{result.id}')
    return result
