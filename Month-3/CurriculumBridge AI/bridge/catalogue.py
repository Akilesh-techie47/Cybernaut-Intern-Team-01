"""Bounded, reviewable catalogue imports. No operational curriculum publication."""
import hashlib
import json
import re
import unicodedata
from datetime import date

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from .catalog_models import CatalogueEntry, CatalogueOutcome, CAPABILITIES
from .knowledge import require_role
from .models import Profile
from .services import WorkflowError, audit

FIELDS = ('kind', 'country', 'region', 'authority', 'programme', 'subject', 'local_stage',
          'language', 'edition', 'source_url', 'source_locator', 'checked_on', 'summary', 'reuse_notes')
SCOPE = ('kind', 'country', 'region', 'authority', 'programme', 'subject', 'local_stage', 'language', 'edition')


def scope_key(data):
    values = [unicodedata.normalize('NFC', data[k]).casefold().strip() for k in SCOPE]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def parse_json(raw):
    if len(raw.encode('utf-8')) > 65536:
        raise WorkflowError('Catalogue JSON exceeds 64 KiB.')
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise WorkflowError('Duplicate JSON field.')
            result[key] = value
        return result
    try:
        return json.loads(raw, object_pairs_hook=pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(WorkflowError('Invalid JSON number.')))
    except (ValueError, TypeError, RecursionError) as exc:
        raise WorkflowError('Invalid catalogue JSON.') from exc


def validate_entry(data, actor):
    optional = {'effective_from', 'effective_to', 'unresolved', 'outcomes', 'stage_system', 'stage_start', 'stage_end',
                'content_scope', 'scope_evidence'}
    if not isinstance(data, dict) or set(data) - set(FIELDS) - optional - {'availability'}:
        raise WorkflowError('Unexpected catalogue fields.')
    if any(k not in data or not isinstance(data[k], str) for k in FIELDS):
        raise WorkflowError('Required catalogue fields must be text.')
    values = {k: unicodedata.normalize('NFC', data[k].strip()) for k in FIELDS}
    if any(not values[k] for k in FIELDS if k not in ('country', 'region')):
        raise WorkflowError('Required catalogue fields cannot be empty.')
    if not re.fullmatch(r'[a-z]{2,3}(?:-[a-z]{2,3})?|unknown', values['language']):
        raise WorkflowError('Use a language code, en-ta, or unknown.')
    for field in ('checked_on', 'effective_from', 'effective_to'):
        value = data.get(field)
        try:
            values[field] = date.fromisoformat(value) if value else None
        except (TypeError, ValueError) as exc:
            raise WorkflowError('Use ISO dates.') from exc
    if not values['checked_on']:
        raise WorkflowError('Source check date is required.')
    unresolved = data.get('unresolved', '')
    if not isinstance(unresolved, str):
        raise WorkflowError('Invalid unresolved questions.')
    values['unresolved'] = unresolved.strip()
    system = data.get('stage_system')
    start, end = data.get('stage_start'), data.get('stage_end')
    if (system not in ('grade', 'year', 'key_stage', 'stage', 'programme_year', 'unknown')
            or any(v is not None and type(v) is not int for v in (start, end))):
        raise WorkflowError('Provide a local stage system and numeric range, or mark it unknown.')
    values.update(stage_system=system, stage_start=start, stage_end=end)
    values['availability'] = data.get('availability')
    content_scope = data.get('content_scope', 'partial' if data.get('outcomes') else 'metadata_only')
    evidence = data.get('scope_evidence', '')
    if content_scope not in ('metadata_only', 'partial', 'reviewed_scope') or not isinstance(evidence, str):
        raise WorkflowError('Invalid content scope.')
    values.update(content_scope=content_scope, scope_evidence=evidence.strip())
    digest = scope_key(values)
    entry = CatalogueEntry(**values, key=digest, scope_digest=digest, created_by=actor)
    try:
        entry.full_clean(validate_unique=False, validate_constraints=False)
    except ValidationError as exc:
        raise WorkflowError(' '.join(exc.messages)) from exc
    outcomes = data.get('outcomes', [])
    if not isinstance(outcomes, list) or len(outcomes) > 100:
        raise WorkflowError('Provide at most 100 annotated outcomes.')
    if (content_scope == 'metadata_only' and outcomes) or (content_scope != 'metadata_only' and not outcomes):
        raise WorkflowError('Content scope must reflect stored outcomes.')
    if outcomes and entry.availability['outcomes'] != 'available':
        raise WorkflowError('Outcome annotations require available outcomes.')
    cleaned, seen, sequences = [], set(), set()
    for row in outcomes:
        if (not isinstance(row, dict) or not {'code', 'language', 'summary', 'locator'} <= set(row)
                or set(row) - {'code', 'language', 'summary', 'locator', 'sequence', 'sequence_evidence', 'strand'}):
            raise WorkflowError('Invalid outcome annotation fields.')
        strand = row.get('strand', '')
        if not isinstance(strand, str) or len(strand.strip()) > 100:
            raise WorkflowError('Invalid strand.')
        seq = row.get('sequence')
        seq_note = row.get('sequence_evidence', '')
        if (seq is not None and (type(seq) is not int or not 0 <= seq <= 32767)
                or not isinstance(seq_note, str) or bool(seq is not None) != bool(seq_note.strip())):
            raise WorkflowError('Sequence requires an explicit source locator and order.')
        if any(not isinstance(row[k], str) or not row[k].strip() for k in ('code', 'language', 'summary', 'locator')):
            raise WorkflowError('Outcome fields must contain text.')
        if seq is not None and seq in sequences:
            raise WorkflowError('Duplicate source sequence position.')
        if seq is not None:
            sequences.add(seq)
        row = {k: unicodedata.normalize('NFC', row[k].strip()) for k in ('code', 'language', 'summary', 'locator')} | {
            'sequence': seq, 'sequence_evidence': seq_note.strip(), 'strand': strand.strip()}
        if row['code'].casefold() in seen or row['language'] != entry.language:
            raise WorkflowError('Duplicate outcome code or inconsistent language.')
        seen.add(row['code'].casefold())
        try:
            CatalogueOutcome(entry=entry, **row).full_clean(exclude=['entry'], validate_unique=False, validate_constraints=False)
        except ValidationError as exc:
            raise WorkflowError(' '.join(exc.messages)) from exc
        cleaned.append(row)
    return entry, cleaned


@transaction.atomic
def import_entry(data, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    entry, outcomes = validate_entry(data, actor)
    if CatalogueEntry.objects.filter(scope_digest=entry.scope_digest, is_current=True).exists():
        raise WorkflowError('This catalogue scope and edition already exist.')
    try:
        with transaction.atomic():
            entry.save()
            CatalogueOutcome.objects.bulk_create([CatalogueOutcome(entry=entry, **row) for row in outcomes])
    except IntegrityError as exc:
        raise WorkflowError('Duplicate catalogue scope or outcome.') from exc
    audit(actor, 'catalogue.import', f'catalogue:{entry.pk}')
    return entry


@transaction.atomic
def review_entry(pk, decision, note, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    if decision not in ('reviewed', 'rejected') or not isinstance(note, str) or not 1 <= len(note.strip()) <= 500:
        raise WorkflowError('Choose a decision and provide a review note.')
    try:
        entry = CatalogueEntry.objects.select_for_update().get(pk=pk)
    except CatalogueEntry.DoesNotExist as exc:
        raise WorkflowError('Catalogue entry not found.') from exc
    if not entry.is_current or entry.review_status != 'pending':
        raise WorkflowError('Only pending entries can be reviewed.')
    entry.review_status, entry.review_note = decision, note.strip()
    entry.reviewer, entry.reviewed_at = actor, timezone.now()
    entry.full_clean()
    entry.save(update_fields=['review_status', 'review_note', 'reviewer', 'reviewed_at'])
    audit(actor, 'catalogue.' + decision, f'catalogue:{entry.pk}')
    return entry



@transaction.atomic
def review_comparison(left_id, right_id, decision, note, actor):
    from .catalog_models import CatalogueComparisonReview
    require_role(actor, Profile.Role.COORDINATOR)
    if (decision not in ('verified', 'rejected') or not isinstance(note, str)
            or not 1 <= len(note.strip()) <= 500):
        raise WorkflowError('Choose a decision and provide a review note.')
    try:
        ids = sorted((int(left_id), int(right_id)))
        outcomes = list(CatalogueOutcome.objects.filter(pk__in=ids).order_by('pk'))
        locked = {e.pk: e for e in CatalogueEntry.objects.select_for_update().filter(
            pk__in=[o.entry_id for o in outcomes]).order_by('pk')}
        for outcome in outcomes:
            outcome.entry = locked[outcome.entry_id]
    except (ValueError, TypeError, OverflowError) as exc:
        raise WorkflowError('Invalid outcome selection.') from exc
    if (len(outcomes) != 2 or outcomes[0].entry_id == outcomes[1].entry_id
            or outcomes[0].entry.subject.casefold() != outcomes[1].entry.subject.casefold()
            or any(not o.entry.usable_for_review or o.review_state == 'rejected' for o in outcomes)):
        raise WorkflowError('Review requires two current, recently checked and reviewed entries for the same subject.')
    from .catalog_models import CatalogueAbsenceReview
    if decision == 'verified' and (CatalogueAbsenceReview.objects.filter(
            outcome=outcomes[0], target=outcomes[1].entry).exists() or
            CatalogueAbsenceReview.objects.filter(outcome=outcomes[1], target=outcomes[0].entry).exists()):
        raise WorkflowError('An absence review conflicts with this shared pair.')
    from .catalog_models import CataloguePairConfirmation
    legacy = CatalogueComparisonReview.objects.filter(left_id=ids[0], right_id=ids[1],
        decision='verified', relation='unclassified').first()
    if legacy and decision == 'verified':
        try:
            with transaction.atomic():
                confirmation = CataloguePairConfirmation.objects.create(review=legacy, reviewer=actor, note=note.strip())
        except IntegrityError as exc:
            raise WorkflowError('This outcome pair already has a recorded confirmation.') from exc
        audit(actor, 'catalogue.comparison.confirm', f'catalogue-confirmation:{confirmation.pk}')
        return confirmation
    try:
        with transaction.atomic():
            result = CatalogueComparisonReview.objects.create(left_id=ids[0], right_id=ids[1],
                decision=decision, relation='shared' if decision == 'verified' else 'unclassified', note=note.strip(), reviewer=actor)
    except IntegrityError as exc:
        raise WorkflowError('This outcome pair already has a recorded review.') from exc
    audit(actor, 'catalogue.comparison.' + decision, f'catalogue-review:{result.pk}')
    return result


def entry_payload(entry):
    data = {k: getattr(entry, k) for k in FIELDS}
    data['checked_on'] = entry.checked_on.isoformat()
    for k in ('effective_from', 'effective_to'):
        value = getattr(entry, k)
        data[k] = value.isoformat() if value else None
    for k in ('stage_system', 'stage_start', 'stage_end', 'unresolved', 'availability', 'content_scope', 'scope_evidence'):
        data[k] = getattr(entry, k)
    data['outcomes'] = list(entry.outcomes.values('code', 'language', 'summary', 'locator', 'sequence', 'sequence_evidence', 'strand'))
    return data


@transaction.atomic
def revise_entry(pk, data, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    try:
        old = CatalogueEntry.objects.select_for_update().get(pk=pk)
    except CatalogueEntry.DoesNotExist as exc:
        raise WorkflowError('Catalogue entry not found.') from exc
    if not old.is_current:
        raise WorkflowError('Only the current revision can be updated.')
    new, outcomes = validate_entry(data, actor)
    if CatalogueEntry.objects.filter(scope_digest=new.scope_digest, is_current=True).exclude(pk=old.pk).exists():
        raise WorkflowError('This catalogue scope and edition already exist.')
    new.key = hashlib.sha256((old.key + ':revision').encode()).hexdigest()
    new.revision, new.supersedes = old.revision + 1, old
    old.is_current = False
    try:
        with transaction.atomic():
            old.save(update_fields=['is_current'])
            new.save()
            CatalogueOutcome.objects.bulk_create([CatalogueOutcome(entry=new, **row) for row in outcomes])
    except IntegrityError as exc:
        raise WorkflowError('A conflicting catalogue revision exists.') from exc
    audit(actor, 'catalogue.revise', f'catalogue:{new.pk}')
    return new


@transaction.atomic
def review_absence(outcome_id, target_id, locator, note, actor):
    from .catalog_models import CatalogueAbsenceReview
    require_role(actor, Profile.Role.COORDINATOR)
    if (not isinstance(locator, str) or not 1 <= len(locator.strip()) <= 240
            or not isinstance(note, str) or not 1 <= len(note.strip()) <= 500):
        raise WorkflowError('Provide target source evidence and a review note.')
    try:
        outcome = CatalogueOutcome.objects.get(pk=outcome_id)
        locked = {e.pk: e for e in CatalogueEntry.objects.select_for_update().filter(
            pk__in=[outcome.entry_id, int(target_id)]).order_by('pk')}
        target = locked[int(target_id)]
        outcome.entry = locked[outcome.entry_id]
    except (CatalogueOutcome.DoesNotExist, KeyError, ValueError, TypeError, OverflowError) as exc:
        raise WorkflowError('Invalid outcome or target.') from exc
    source = outcome.entry
    if (outcome.review_state == 'rejected' or source.pk == target.pk or source.subject.casefold() != target.subject.casefold()
            or any(not e.usable_for_review for e in (source, target))
            or target.content_scope != 'reviewed_scope' or not target.scope_evidence):
        raise WorkflowError('Absence requires reviewed, current entries and a reviewed bounded target scope.')
    from .catalog_models import CatalogueComparisonReview
    from django.db.models import Q
    if CatalogueComparisonReview.objects.filter(decision='verified').filter(
            Q(relation='shared') | Q(confirmation__isnull=False)).filter(
            Q(left=outcome, right__entry=target) | Q(right=outcome, left__entry=target)).exists():
        raise WorkflowError('A shared review conflicts with this absence.')
    try:
        with transaction.atomic():
            review = CatalogueAbsenceReview.objects.create(outcome=outcome, target=target,
                target_locator=locator.strip(), note=note.strip(), reviewer=actor)
    except IntegrityError as exc:
        raise WorkflowError('An absence review already exists.') from exc
    audit(actor, 'catalogue.absence.review', f'catalogue-absence:{review.pk}')
    return review


@transaction.atomic
def review_outcome(pk, decision, note, actor):
    from .catalog_models import CatalogueOutcomeReview
    require_role(actor, Profile.Role.COORDINATOR)
    if decision not in ('reviewed', 'rejected') or not isinstance(note, str) or not 1 <= len(note.strip()) <= 500:
        raise WorkflowError('Choose a decision and provide a review note.')
    try:
        outcome = CatalogueOutcome.objects.get(pk=pk)
        entry = CatalogueEntry.objects.select_for_update().get(pk=outcome.entry_id)
    except (CatalogueOutcome.DoesNotExist, CatalogueEntry.DoesNotExist, ValueError, TypeError) as exc:
        raise WorkflowError('Invalid outcome.') from exc
    if not entry.is_current or entry.review_status == 'rejected':
        raise WorkflowError('Only current, non-rejected annotations can be reviewed.')
    try:
        with transaction.atomic():
            result = CatalogueOutcomeReview.objects.create(outcome=outcome, decision=decision,
                note=note.strip(), reviewer=actor)
    except IntegrityError as exc:
        raise WorkflowError('This annotation already has a review. Revise the entry to correct it.') from exc
    audit(actor, 'catalogue.outcome.' + decision, f'catalogue-outcome-review:{result.pk}')
    return result


@transaction.atomic
def suggest_pair(left_id, right_id, rationale, actor):
    from .catalog_models import CatalogueCuratorSuggestion
    require_role(actor, Profile.Role.COORDINATOR)
    if not isinstance(rationale, str) or not 1 <= len(rationale.strip()) <= 500:
        raise WorkflowError('Provide a source-based suggestion rationale.')
    try:
        ids = sorted((int(left_id), int(right_id)))
        outcomes = list(CatalogueOutcome.objects.select_related('entry').filter(pk__in=ids))
    except (ValueError, TypeError, OverflowError) as exc:
        raise WorkflowError('Invalid outcome selection.') from exc
    if (len(outcomes) != 2 or outcomes[0].entry_id == outcomes[1].entry_id
            or outcomes[0].entry.subject.casefold() != outcomes[1].entry.subject.casefold()
            or any(not o.entry.is_current or o.entry.review_status == 'rejected' or o.review_state == 'rejected' for o in outcomes)):
        raise WorkflowError('Suggestions require current entries for the same subject.')
    try:
        with transaction.atomic():
            suggestion = CatalogueCuratorSuggestion.objects.create(left_id=ids[0], right_id=ids[1],
                rationale=rationale.strip(), created_by=actor)
    except IntegrityError as exc:
        raise WorkflowError('This suggestion already exists.') from exc
    audit(actor, 'catalogue.suggestion', f'catalogue-suggestion:{suggestion.pk}')
    return suggestion
