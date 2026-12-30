"""Coordinator review and versioned import staging. Payloads are never executed."""
import hashlib
import json
import re

import networkx as nx
from django.db import IntegrityError, transaction
from django.utils import timezone

from .knowledge import import_knowledge, require_official_source, require_role
from .models import Curriculum, CurriculumImportBatch, CurriculumSource, Profile
from .services import WorkflowError, audit


# These are local scope labels, not cross-board grade equivalences.
STAGES = {
    'NCERT Middle Stage': {'middle stage': None, 'grades 6-8 (stage)': None,
                           **{f'grade {n}': n for n in range(6, 9)}},
    'CBSE assessment framework': {'classes 6-10 (stage range)': None,
                                  **{f'class {n}': n for n in range(6, 11)}},
    'CISCE Upper Primary': {'classes vi-viii (stage)': None,
                            **{f'class {roman}': n for n, roman in enumerate(('vi', 'vii', 'viii'), 6)}},
    'Cambridge Lower Secondary': {'stages 7-9': None, **{f'stage {n}': n for n in range(7, 10)}},
    'IB MYP Mathematics': {'myp years 1-5': None, **{f'myp year {n}': n for n in range(1, 6)}},
}
CANONICAL_STAGES = {
    'middle stage': 'Middle Stage', 'grades 6-8 (stage)': 'Grades 6–8 (stage)',
    'classes 6-10 (stage range)': 'Classes 6–10 (stage range)',
    'classes vi-viii (stage)': 'Classes VI–VIII (stage)',
    'stages 7-9': 'Stages 7–9', 'myp years 1-5': 'MYP Years 1–5',
    **{f'grade {n}': f'Grade {n}' for n in range(6, 9)},
    **{f'class {n}': f'Class {n}' for n in range(6, 11)},
    **{f'class {n}': f'Class {n.upper()}' for n in ('vi', 'vii', 'viii')},
    **{f'stage {n}': f'Stage {n}' for n in range(7, 10)},
    **{f'myp year {n}': f'MYP Year {n}' for n in range(1, 6)},
}
PROGRAMMES = {
    'NCERT Middle Stage': ('India', 'NCF-SE'),
    'CBSE assessment framework': ('India', 'CBSE suggested assessment'),
    'CISCE Upper Primary': ('India', 'CISCE Upper Primary'),
    'Cambridge Lower Secondary': ('International', 'Cambridge Lower Secondary 0862'),
    'IB MYP Mathematics': ('International', 'IB Middle Years Programme'),
}


def text(value, path, limit, *, tamil=False, english=False, optional=False):
    if optional and value == '':
        return
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or len(value) > limit or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise WorkflowError(f'{path}: provide a nonempty trimmed text value (maximum {limit} characters)')
    if tamil and not any('\u0b80' <= c <= '\u0bff' for c in value):
        raise WorkflowError(f'{path}: provide Tamil text')
    if english and not re.search('[A-Za-z]', value):
        raise WorkflowError(f'{path}: provide English text')


def fields(obj, required, optional, path):
    if not isinstance(obj, dict) or set(required) - obj.keys() or obj.keys() - set(required) - set(optional):
        raise WorkflowError(f'{path}: missing or unknown fields')


def digest_payload(data):
    try:
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False,
                         separators=(',', ':')).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise WorkflowError('Invalid curriculum JSON') from exc
    if len(raw) > 128000:
        raise WorkflowError('Curriculum JSON exceeds 128 KB')
    return hashlib.sha256(raw).hexdigest()


def source_snapshot(source):
    snapshot = {'id': source.pk, 'title': source.title, 'issuer': source.issuer, 'url': source.url,
                'edition': source.edition, 'checked_on': source.checked_on.isoformat(),
                'scope_notes': source.scope_notes, 'reuse_notes': source.reuse_notes}
    if source.source_kind == 'declared':
        snapshot.update(source_kind=source.source_kind, declared_scope=source.declared_scope,
                        rights_basis=source.rights_basis, rights_reference=source.rights_reference)
    return snapshot


def check_snapshot(batch):
    if digest_payload(batch.payload) != batch.digest:
        raise WorkflowError('Import payload changed')
    source = CurriculumSource.objects.select_for_update().filter(pk=batch.payload['source_id']).first()
    if not source or source_snapshot(source) != batch.source_snapshot:
        raise WorkflowError('Source metadata changed; register a new source version and preview again')


def parse_payload(raw):
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > 128000:
        raise WorkflowError('Curriculum JSON exceeds 128 KB')

    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise WorkflowError('Duplicate JSON field')
            result[key] = value
        return result

    try:
        return json.loads(raw, object_pairs_hook=unique_keys,
                          parse_constant=lambda _: (_ for _ in ()).throw(WorkflowError('Invalid JSON number')))
    except (ValueError, RecursionError) as exc:
        if isinstance(exc, WorkflowError):
            raise
        raise WorkflowError('Invalid curriculum JSON') from exc


def validate_payload(data):
    fields(data, ('board', 'version', 'jurisdiction', 'programme', 'local_year', 'source_id', 'concepts'),
           ('grade', 'language', 'age_min', 'age_max', 'coverage', 'coverage_notes', 'prerequisites',
            'supersedes_id', 'subject'), 'curriculum')
    for key, limit in (('board', 60), ('version', 24), ('jurisdiction', 80), ('programme', 100),
                       ('local_year', 40)):
        text(data[key], key, limit)
    text(data.get('subject', 'Mathematics'), 'subject', 80)
    stage = data['local_year'].casefold().replace('–', '-').replace('—', '-')
    scopes = STAGES.get(data['board'], {})
    source_id = data['source_id']
    if type(source_id) is not int or source_id < 1:
        raise WorkflowError('source_id: choose a registered source')
    source = CurriculumSource.objects.filter(pk=source_id).first()
    if not source:
        raise WorkflowError('source_id: choose a registered source')
    declared = source.source_kind == 'declared'
    if declared:
        from .original_sources import validate_source_scope
        validate_source_scope(source, data)
        if not re.fullmatch(r'(Grade|Class|Year|Standard) [1-9][0-9]?', data['local_year']):
            raise WorkflowError('local_year: use an explicit local grade or year')
    else:
        if PROGRAMMES.get(data['board']) != (data['jurisdiction'], data['programme']):
            raise WorkflowError('programme or jurisdiction does not match the selected board')
        if stage not in scopes or data['local_year'] != CANONICAL_STAGES.get(stage):
            raise WorkflowError('local_year: unsupported scope for this programme')
    grade = data.get('grade')
    if grade is not None and (type(grade) is not int or not 5 <= grade <= 7
                             or data['board'] in ('Cambridge Lower Secondary', 'IB MYP Mathematics')
                             or (int(data['local_year'].split()[-1]) if declared else scopes[stage]) != grade):
        raise WorkflowError('grade: use a matching explicit Indian grade 5–7 or leave blank')
    low, high = data.get('age_min'), data.get('age_max')
    if (low is None) != (high is None) or (low is not None and
            (type(low) is not int or type(high) is not int or not 1 <= low <= high <= 25)):
        raise WorkflowError('age_min and age_max: provide a valid approximate range or leave both blank')
    language = data.get('language', 'en-ta')
    from .languages import LANGUAGE_CODES
    if language not in (LANGUAGE_CODES | {'en-ta'} if declared else {'en', 'ta', 'en-ta'}):
        raise WorkflowError('language: choose a supported source medium')
    if data.get('coverage', 'partial') not in ('partial', 'complete'):
        raise WorkflowError('coverage: choose partial or complete')
    text(data.get('coverage_notes', ''), 'coverage_notes', 2000, optional=True)
    if data.get('coverage') == 'complete' and not data.get('coverage_notes'):
        raise WorkflowError('Complete coverage requires scope evidence')
    if type(data['source_id']) is not int or data['source_id'] < 1:
        raise WorkflowError('source_id: choose a registered source')
    source = CurriculumSource.objects.filter(pk=data['source_id']).first()
    from .original_sources import validate_source_scope
    validate_source_scope(source, data)
    if not all((source.title.strip(), source.scope_notes.strip(), source.reuse_notes.strip(), source.checked_on)):
        raise WorkflowError('source_id: source provenance is incomplete')
    if Curriculum.objects.filter(board=data['board'], subject=data.get('subject', 'Mathematics'), version=data['version'], local_year=data['local_year'],
                                 language=language, synthetic=False).exists():
        raise WorkflowError('This curriculum version and scope already exist')
    parent = data.get('supersedes_id')
    if parent is None and Curriculum.objects.filter(
            board=data['board'], subject=data.get('subject', 'Mathematics'), local_year=data['local_year'], language=language,
            synthetic=False, publication='published').exists():
        raise WorkflowError('supersedes_id: link the published version for this scope and language')
    if parent is not None:
        if type(parent) is not int or not Curriculum.objects.filter(
            pk=parent, board=data['board'], subject=data.get('subject', 'Mathematics'), local_year=data['local_year'], language=language,
            synthetic=False, publication='published').exclude(version=data['version']).exists():
            raise WorkflowError('supersedes_id: choose a published version of the same programme, scope and language')
    concepts = data['concepts']
    if not isinstance(concepts, list) or not 1 <= len(concepts) <= 200:
        raise WorkflowError('Provide between 1 and 200 concepts')
    codes, strands = set(), {}
    for i, row in enumerate(concepts):
        path = f'concepts[{i}]'
        fields(row, ('code', 'title_en', 'strand_code', 'strand_en', 'outcomes'),
               ('title_ta', 'strand_ta', 'term', 'aliases_en', 'aliases_ta', 'transliterations', 'localized_labels', 'localized_titles'), path)
        for key, limit in (('code', 32), ('title_en', 120), ('title_ta', 120),
                           ('strand_code', 32), ('strand_en', 120)):
            optional_ta = declared and language not in ('ta', 'en-ta') and key == 'title_ta'
            text(row.get(key, ''), f'{path}.{key}', limit, tamil=key.endswith('_ta'), english=key.endswith('_en'), optional=optional_ta)
        from .language_content import localized_texts
        localized_texts(row.get('localized_titles', {}), f'{path}.localized_titles', 120,
                        language if declared else None)
        if declared and language not in ('en', 'ta', 'en-ta') and row.get('title_ta'):
            raise WorkflowError(f'{path}: Tamil title is outside the declared source medium')
        text(row.get('strand_ta', ''), f'{path}.strand_ta', 120, tamil=True, optional=True)
        text(row.get('term', ''), f'{path}.term', 24, optional=True)
        if declared and not all(re.fullmatch(r'[A-Z][A-Z0-9_-]{0,31}', row[k]) for k in ('code', 'strand_code')):
            raise WorkflowError(f'{path}: use stable uppercase concept and strand IDs')
        if row['code'].casefold() in codes:
            raise WorkflowError(f'{path}: duplicate concept code')
        codes.add(row['code'].casefold())
        strand = (row['strand_en'], row.get('strand_ta', ''))
        if row['strand_code'] in strands and strands[row['strand_code']] != strand:
            raise WorkflowError(f'{path}: conflicting strand labels')
        strands[row['strand_code']] = strand
        for lang in ('en', 'ta'):
            aliases = row.get('aliases_' + lang, [])
            if not isinstance(aliases, list) or len(aliases) > 10:
                raise WorkflowError(f'{path}: invalid aliases')
            for alias in aliases:
                text(alias, f'{path}.aliases_{lang}', 120, tamil=lang == 'ta')
                if declared and lang == 'en':
                    from .language_content import has_script
                    if not has_script(alias, 'en'):
                        raise WorkflowError(f'{path}.aliases_en: expected script is missing')
        from .languages import LANGUAGE_CODES
        localized = row.get('localized_labels', {})
        if not isinstance(localized, dict) or set(localized) - (LANGUAGE_CODES - {'en', 'ta'}):
            raise WorkflowError(f'{path}: invalid localized languages')
        for lang, labels in localized.items():
            if not isinstance(labels, list) or len(labels) > 10:
                raise WorkflowError(f'{path}: invalid localized labels')
            for label in labels:
                text(label, f'{path}.localized_labels.{lang}', 120)
                if declared:
                    from .language_content import has_script
                    if not has_script(label, lang):
                        raise WorkflowError(f'{path}.localized_labels.{lang}: expected script is missing')
        roman = row.get('transliterations', [])
        if not isinstance(roman, list) or len(roman) > 10:
            raise WorkflowError(f'{path}: invalid transliterations')
        for value in roman:
            text(value, f'{path}.transliterations', 120)
            if not re.fullmatch(r'[A-Za-z -]+', value):
                raise WorkflowError(f'{path}: use Latin-script transliterations')
        outcomes = row['outcomes']
        if not isinstance(outcomes, list) or not 1 <= len(outcomes) <= 20:
            raise WorkflowError(f'{path}: provide 1–20 cited outcomes')
        outcome_codes = set()
        for j, outcome in enumerate(outcomes):
            op = f'{path}.outcomes[{j}]'
            fields(outcome, ('code', 'verb', 'summary_en', 'depth', 'assessment_mode', 'locator'),
                   ('summary_ta', 'localized_summaries'), op)
            for key, limit in (('code', 32), ('verb', 60), ('summary_en', 240), ('assessment_mode', 40),
                               ('locator', 120)):
                text(outcome[key], f'{op}.{key}', limit, english=key == 'summary_en')
            text(outcome.get('summary_ta', ''), f'{op}.summary_ta', 240, tamil=True,
                 optional=(language not in ('ta', 'en-ta') if declared else language == 'en'))
            if declared and language not in ('en', 'ta', 'en-ta') and outcome.get('summary_ta'):
                raise WorkflowError(f'{op}: Tamil summary is outside the declared source medium')
            localized_texts(outcome.get('localized_summaries', {}), f'{op}.localized_summaries', 240,
                            language if declared else None)
            if declared and not re.fullmatch(r'[A-Z][A-Z0-9_-]{0,31}', outcome['code']):
                raise WorkflowError(f'{op}: use a stable uppercase outcome ID')
            if outcome['code'].casefold() in outcome_codes:
                raise WorkflowError(f'{op}: duplicate outcome code')
            outcome_codes.add(outcome['code'].casefold())
            if outcome['depth'] not in ('introduce', 'apply', 'reason'):
                raise WorkflowError(f'{op}: invalid depth')
    edges = data.get('prerequisites', [])
    if not isinstance(edges, list) or len(edges) > 400:
        raise WorkflowError('Invalid prerequisite list')
    graph = nx.DiGraph()
    actual_codes = {row['code'] for row in concepts}
    for edge in edges:
        fields(edge, ('before', 'after', 'evidence'), (), 'prerequisite')
        text(edge['evidence'], 'prerequisite.evidence', 2000)
        if (not isinstance(edge['before'], str) or not isinstance(edge['after'], str)
                or edge['before'] not in actual_codes or edge['after'] not in actual_codes
                or graph.has_edge(edge['before'], edge['after'])):
            raise WorkflowError('Invalid or duplicate prerequisite')
        graph.add_edge(edge['before'], edge['after'])
    if not nx.is_directed_acyclic_graph(graph):
        raise WorkflowError('Prerequisite graph contains a cycle')
    return source


def stage_import(data, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    try:
        return _stage_import(data, actor)
    except WorkflowError:
        audit(actor, 'curriculum.import.validation_failed', 'curriculum-import')
        raise


@transaction.atomic
def _stage_import(data, actor):
    digest = digest_payload(data)
    existing = CurriculumImportBatch.objects.filter(digest=digest).first()
    if existing:
        check_snapshot(existing)
        return existing
    source = validate_payload(data)
    batch, created = CurriculumImportBatch.objects.get_or_create(
        digest=digest, defaults={'payload': data, 'submitted_by': actor, 'source_snapshot': source_snapshot(source)})
    if not created:
        check_snapshot(batch)
    if created:
        audit(actor, 'curriculum.import.validate', f'import:{batch.pk}')
    return batch


@transaction.atomic
def review_import(pk, actor, decision, note):
    require_role(actor, Profile.Role.COORDINATOR)
    batch = CurriculumImportBatch.objects.select_for_update().get(pk=pk)
    if batch.state != CurriculumImportBatch.State.VALIDATED or decision not in ('reviewed', 'rejected'):
        raise WorkflowError('Only validated imports can be reviewed')
    text(note, 'review note', 500)
    check_snapshot(batch)
    if decision == 'reviewed':
        validate_payload(batch.payload)
    batch.state, batch.reviewed_by, batch.reviewed_at, batch.review_note = decision, actor, timezone.now(), note
    batch.save(update_fields=['state', 'reviewed_by', 'reviewed_at', 'review_note'])
    audit(actor, 'curriculum.import.' + decision, f'import:{batch.pk}')
    return batch


@transaction.atomic
def execute_import(pk, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    batch = CurriculumImportBatch.objects.select_for_update().get(pk=pk)
    if batch.state == CurriculumImportBatch.State.IMPORTED:
        return batch.curriculum
    if batch.state != CurriculumImportBatch.State.REVIEWED:
        raise WorkflowError('Review the validated import first')
    check_snapshot(batch)
    validate_payload(batch.payload)
    curriculum = import_knowledge(batch.payload, actor)
    batch.curriculum, batch.state = curriculum, CurriculumImportBatch.State.IMPORTED
    batch.save(update_fields=['curriculum', 'state'])
    audit(actor, 'curriculum.import.commit', f'import:{batch.pk}')
    return curriculum
