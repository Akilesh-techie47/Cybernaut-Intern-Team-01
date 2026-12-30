"""Versioned curriculum metadata and review workflows owned by Django."""
from django.db import transaction
from django.utils import timezone
from .models import (Concept, ConceptMapping, Curriculum, CurriculumSource, LearningOutcome,
                     MappingCorrection, MappingHistory, Profile, Strand)
from .services import WorkflowError, audit, lock_mapping_target

OFFICIAL_HOSTS = {'ncert.nic.in', 'www.ncert.nic.in', 'cbseacademic.nic.in',
                  'www.cisce.org', 'cisce.org', 'www.cambridgeinternational.org',
                  'ibo.org', 'www.ibo.org'}
SOURCE_OWNERS = {
    'NCERT': ({'ncert.nic.in', 'www.ncert.nic.in'}, 'NCERT Middle Stage'),
    'CBSE': ({'cbseacademic.nic.in'}, 'CBSE assessment framework'),
    'CISCE': ({'www.cisce.org', 'cisce.org'}, 'CISCE Upper Primary'),
    'Cambridge International': ({'www.cambridgeinternational.org'}, 'Cambridge Lower Secondary'),
    'International Baccalaureate': ({'ibo.org', 'www.ibo.org'}, 'IB MYP Mathematics'),
}


def require_official_source(issuer, address):
    """Validate stored URLs too, including records created outside the API."""
    from urllib.parse import urlsplit
    try:
        url = urlsplit(address)
        owner = SOURCE_OWNERS.get(issuer)
        if (url.scheme != 'https' or url.hostname not in OFFICIAL_HOSTS
                or url.username or url.password or url.port or url.fragment
                or not owner or url.hostname not in owner[0]):
            raise WorkflowError('Use an approved official HTTPS source')
    except (TypeError, ValueError) as exc:
        raise WorkflowError('Use an approved official HTTPS source') from exc
    return owner


@transaction.atomic
def register_source(data, actor):
    from django.core.exceptions import ValidationError
    from django.db import IntegrityError
    require_role(actor, Profile.Role.COORDINATOR)
    try:
        kind = data.get('source_kind', 'official')
        extra = {}
        if kind == 'official':
            require_official_source(data['issuer'], data['url'])
        elif kind == 'declared':
            from .original_sources import declared_source_fields
            extra = declared_source_fields(data)
        else:
            raise WorkflowError('Choose a supported source kind')
        source = CurriculumSource(**{k: data[k] for k in ('title', 'issuer', 'url', 'edition',
                                                          'checked_on', 'reuse_notes', 'scope_notes')},
                                  source_kind=kind, **extra)
        source.full_clean()
        source.save()
    except (KeyError, TypeError, ValueError, ValidationError, IntegrityError) as exc:
        raise WorkflowError('Invalid or duplicate source metadata') from exc
    audit(actor, 'source.register', f'source:{source.id}')
    return source


def require_role(actor, role):
    if not actor.is_authenticated or not Profile.objects.filter(user=actor, role=role).exists():
        raise WorkflowError('Role required')


def available_curricula():
    from django.db.models import Q
    return Curriculum.objects.filter(Q(synthetic=True) | Q(publication='published'))


def mapping_snapshot(mapping, actor):
    MappingHistory.objects.create(mapping=mapping, actor=actor, snapshot={
        'source': mapping.source_id, 'target': mapping.target_id,
        'status': mapping.status, 'score': mapping.score, 'relation': mapping.relation,
        'confidence': mapping.confidence, 'source_outcome': mapping.source_outcome_id,
        'target_outcome': mapping.target_outcome_id,
        'rationale': mapping.rationale, 'evidence': mapping.evidence,
        'reviewer': mapping.reviewer_id,
    })


@transaction.atomic
def import_knowledge(data, actor):
    """Import a bounded, cited official draft. Publication is a separate action."""
    require_role(actor, Profile.Role.COORDINATOR)
    from .knowledge_imports import validate_payload
    validate_payload(data)
    if not isinstance(data, dict) or not isinstance(data.get('concepts'), list) or not 1 <= len(data['concepts']) <= 200:
        raise WorkflowError('Provide between 1 and 200 concepts')
    from django.core.exceptions import ValidationError
    from django.db import IntegrityError
    from .models import CurriculumSource, Prerequisite
    try:
        with transaction.atomic():
            source = CurriculumSource.objects.get(pk=data['source_id'])
            from .original_sources import validate_source_scope
            validate_source_scope(source, data)
            curriculum = Curriculum(board=data['board'], version=data['version'], subject=data.get('subject', 'Mathematics'),
                grade=data.get('grade'), language=data.get('language', 'en-ta'),
                jurisdiction=data['jurisdiction'], programme=data['programme'],
                local_year=data['local_year'], age_min=data.get('age_min'),
                age_max=data.get('age_max'), source=source, synthetic=False,
                coverage=data.get('coverage', 'partial'), coverage_notes=data.get('coverage_notes', ''),
                supersedes_id=data.get('supersedes_id'))
            curriculum.full_clean()
            curriculum.save()
            strands, concepts = {}, {}
            for row in data['concepts']:
                code = row['strand_code']
                if code not in strands:
                    strand = Strand(curriculum=curriculum, code=code, title_en=row['strand_en'],
                                    title_ta=row.get('strand_ta', ''))
                    strand.full_clean()
                    strand.save()
                    strands[code] = strand
                aliases = {}
                for lang in ('en', 'ta'):
                    values = row.get('aliases_' + lang, [])
                    if not isinstance(values, list) or len(values) > 10 or any(not isinstance(v, str) or not 1 <= len(v.strip()) <= 120 for v in values):
                        raise WorkflowError('Invalid aliases')
                    aliases['aliases_' + lang] = [v.strip() for v in values]
                concept = Concept(curriculum=curriculum, code=row['code'], title_en=row['title_en'],
                    title_ta=row.get('title_ta', ''), localized_titles=row.get('localized_titles', {}),
                    strand=strands[code], term=row.get('term', ''),
                    transliterations=row.get('transliterations', []), localized_labels=row.get('localized_labels', {}), **aliases)
                concept.full_clean()
                concept.save()
                concepts[concept.code] = concept
                outcomes = row.get('outcomes')
                if not isinstance(outcomes, list) or not 1 <= len(outcomes) <= 20:
                    raise WorkflowError('Each concept needs cited outcomes')
                for n, item in enumerate(outcomes):
                    outcome = LearningOutcome(concept=concept, code=item['code'], verb=item['verb'],
                        summary_en=item['summary_en'], summary_ta=item.get('summary_ta', ''),
                        localized_summaries=item.get('localized_summaries', {}), depth=item['depth'], assessment_mode=item['assessment_mode'],
                        source=source, locator=item['locator'], position=n)
                    outcome.full_clean()
                    outcome.save()
            edges = data.get('prerequisites', [])
            if not isinstance(edges, list) or len(edges) > 400:
                raise WorkflowError('Invalid prerequisite list')
            import networkx as nx
            graph = nx.DiGraph()
            for edge in edges:
                a, b = concepts[edge['before']], concepts[edge['after']]
                graph.add_edge(a.id, b.id)
                if not edge['evidence'].strip():
                    raise WorkflowError('Prerequisite evidence is required')
                Prerequisite.objects.create(before=a, after=b, proposed_by=actor, evidence=edge['evidence'])
            if not nx.is_directed_acyclic_graph(graph):
                raise WorkflowError('Prerequisite graph contains a cycle')
            audit(actor, 'curriculum.knowledge.import', f'curriculum:{curriculum.id}')
            return curriculum
    except (KeyError, TypeError, AttributeError, ValueError, ValidationError, IntegrityError, CurriculumSource.DoesNotExist) as exc:
        if isinstance(exc, WorkflowError):
            raise
        raise WorkflowError('Invalid or duplicate curriculum metadata') from exc


@transaction.atomic
def publish_curriculum(pk, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    curriculum = Curriculum.objects.select_for_update().get(pk=pk)
    if curriculum.synthetic or curriculum.publication != 'draft':
        raise WorkflowError('Only an official draft can be published')
    curriculum.full_clean()
    concepts = list(curriculum.concepts.select_related('strand').prefetch_related('outcomes'))
    if not concepts or not curriculum.source_id:
        raise WorkflowError('Source and concepts are required')
    for concept in concepts:
        concept.full_clean()
        outcomes = list(concept.outcomes.all())
        if not concept.strand_id or not outcomes or any(not o.locator.strip() for o in outcomes):
            raise WorkflowError('Each concept needs a strand and cited outcomes')
    curriculum.publication = 'published'
    curriculum.published_by = actor
    curriculum.published_at = timezone.now()
    curriculum.save(update_fields=['publication', 'published_by', 'published_at'])
    audit(actor, 'curriculum.publish', f'curriculum:{pk}')
    return curriculum


@transaction.atomic
def request_correction(transfer, mapping_id, target_id, reason, actor):
    require_role(actor, Profile.Role.TEACHER)
    if transfer.learner.teacher_id != actor.id:
        raise WorkflowError('Teacher role required')
    mapping = ConceptMapping.objects.get(pk=mapping_id, source__curriculum_id=transfer.learner.previous_id,
                                         target__curriculum_id=transfer.learner.receiving_id)
    target = Concept.objects.get(pk=target_id, curriculum_id=transfer.learner.receiving_id)
    if target.id == mapping.target_id or not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
        raise WorkflowError('Choose a different target and provide a reason')
    correction = MappingCorrection.objects.create(transfer=transfer, mapping=mapping, target=target,
                                                  reason=reason.strip(), actor=actor)
    audit(actor, 'mapping.correction.request', f'correction:{correction.id}')
    return correction


@transaction.atomic
def resolve_correction(pk, actor, decision):
    require_role(actor, Profile.Role.COORDINATOR)
    correction = MappingCorrection.objects.select_for_update().get(pk=pk)
    if correction.status != 'pending' or decision not in ('accepted', 'rejected'):
        raise WorkflowError('Only pending corrections can be reviewed')
    if decision == 'accepted':
        Curriculum.objects.select_for_update().get(pk=correction.target.curriculum_id)
        mapping, created = ConceptMapping.objects.get_or_create(
            source_id=correction.mapping.source_id, target_id=correction.target_id,
            defaults={'rationale': correction.reason, 'evidence': f'Teacher correction {correction.id}'})
        if created:
            mapping_snapshot(mapping, actor)
            audit(actor, 'mapping.propose', f'mapping:{mapping.id}')
    correction.status, correction.reviewer = decision, actor
    correction.save(update_fields=['status', 'reviewer'])
    audit(actor, 'mapping.correction.' + decision, f'correction:{pk}')
    return correction


@transaction.atomic
def annotate_mapping(pk, actor, relation, rationale, evidence, source_outcome=None, target_outcome=None):
    require_role(actor, Profile.Role.COORDINATOR)
    mapping = lock_mapping_target(pk)
    if mapping.status != 'pending' or relation not in ('unknown', 'shared', 'earlier', 'later', 'depth', 'assessment'):
        raise WorkflowError('Only pending mappings can be annotated')
    if not all(isinstance(v, str) and 1 <= len(v.strip()) <= 1000 for v in (rationale, evidence)):
        raise WorkflowError('Provide a rationale and source evidence')
    if bool(source_outcome) != bool(target_outcome):
        raise WorkflowError('Choose matching outcome pairs')
    if source_outcome and not (mapping.source.outcomes.filter(pk=source_outcome).exists() and
                               mapping.target.outcomes.filter(pk=target_outcome).exists()):
        raise WorkflowError('Choose matching outcome pairs')
    mapping.relation, mapping.rationale, mapping.evidence = relation, rationale.strip(), evidence.strip()
    mapping.source_outcome_id, mapping.target_outcome_id = source_outcome or None, target_outcome or None
    mapping.save(update_fields=['relation', 'rationale', 'evidence', 'source_outcome', 'target_outcome'])
    mapping_snapshot(mapping, actor)
    audit(actor, 'mapping.annotate', f'mapping:{pk}')
    return mapping


def matching_explanation(evidence):
    import json
    try:
        value = json.loads(evidence)
    except (ValueError, TypeError):
        return None
    return value if isinstance(value, dict) and 'language_scores' in value else None


def comparison_details(transfer):
    """Only reviewed mappings establish shared coverage. Absence means unknown."""
    learner = transfer.learner
    mappings = ConceptMapping.objects.filter(source__curriculum_id=learner.previous_id,
        target__curriculum_id=learner.receiving_id).select_related(
            'source__curriculum__source', 'target__curriculum__source').prefetch_related(
                'source__outcomes__source', 'target__outcomes__source')
    rows = []
    for m in mappings:
        explanation = matching_explanation(m.evidence)
        rows.append({'id': m.id, 'source_id': m.source_id, 'target_id': m.target_id,
                     'source': m.source, 'target': m.target, 'status': m.status,
                     'score': m.score, 'relation': m.relation, 'rationale': m.rationale,
                     'confidence': m.confidence,
                     'explanation': explanation, 'source_outcome_id': m.source_outcome_id,
                     'target_outcome_id': m.target_outcome_id,
                     'evidence': m.evidence, 'source_curriculum': m.source.curriculum,
                     'target_curriculum': m.target.curriculum,
                     'source_outcomes': list(m.source.outcomes.all()),
                     'target_outcomes': list(m.target.outcomes.all())})
    return rows
