"""Coordinator staging for disjoint, verified Drive folder scopes."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from . import drive_metadata as drive
from .drive_batch_manifest import validate_manifest, validate_checkpoints
from .models import DriveBatchInventory, DriveBatchCheckpoint, Profile
from .knowledge import require_role
from .services import WorkflowError, audit
import hashlib
import json


def ids_hash(ids):
    return hashlib.sha256(json.dumps(sorted(ids), separators=(',', ':')).encode()).hexdigest()


def verify_chain(chain):
    if not settings.CB_DRIVE_SCOPE_ATTESTED or not settings.CB_DRIVE_READ_TOKEN:
        raise WorkflowError('Drive access is not configured')
    if chain[0] != drive.folder_id(settings.CB_DRIVE_FOLDER_ID):
        raise WorkflowError('Root mismatch')
    for index, fid in enumerate(chain):
        item = drive._get('/' + fid, {'fields':'id,mimeType,parents,trashed,capabilities(canListChildren)',
                                     'supportsAllDrives':'true'})
        if (item.get('id') != fid or item.get('mimeType') != drive.FOLDER or item.get('trashed')
            or item.get('capabilities', {}).get('canListChildren') is False
            or (index and item.get('parents') != [chain[index-1]])):
            raise WorkflowError('Folder ancestry could not be verified')


def stage_or_commit(manifest, scope, actor, snapshot=None):
    require_role(actor, Profile.Role.COORDINATOR)
    fingerprint = validate_manifest(manifest, settings.CB_DRIVE_FOLDER_ID)
    chains = {b['chain'][-1]: b['chain'] for b in manifest['batches']}
    if scope not in chains:
        raise WorkflowError('Unknown batch scope')
    verify_chain(chains[scope])
    rows = drive.scan(large=True, verified_scope=scope)
    digest = drive.digest(rows)
    ids = [r['file_id'] for r in rows]
    if snapshot is not None and snapshot != digest:
        raise WorkflowError('Metadata changed; stage again')
    with transaction.atomic():
        inv, _ = DriveBatchInventory.objects.get_or_create(manifest_digest=fingerprint,
            defaults=dict(root=manifest['root'], manifest=manifest, created_by=actor))
        inv = DriveBatchInventory.objects.select_for_update().get(pk=inv.pk)
        if inv.completed_at:
            raise WorkflowError('Inventory is closed')
        for other in inv.checkpoints.exclude(scope=scope):
            if set(other.file_ids).intersection(ids):
                raise WorkflowError('Duplicate file across batches')
        cp = inv.checkpoints.filter(scope=scope).first()
        if snapshot is None:
            if cp and cp.committed and cp.metadata_digest != digest:
                raise WorkflowError('Committed batch changed; create a new manifest')
            if not cp or cp.metadata_digest != digest:
                cp, _ = DriveBatchCheckpoint.objects.update_or_create(inventory=inv, scope=scope,
                    defaults=dict(metadata_digest=digest, file_ids=ids, ids_digest=ids_hash(ids),
                                  committed=False, reviewed_by=None))
                audit(actor, 'drive.batch.stage', f'inventory:{inv.pk}')
            return inv.pk, digest
        if not cp or cp.metadata_digest != digest or cp.ids_digest != ids_hash(ids):
            raise WorkflowError('Stage and review this batch first')
        if not cp.committed:
            drive.import_rows(rows, actor, scope, reconcile=False)
            cp.committed, cp.reviewed_by = True, actor
            cp.save()
            audit(actor, 'drive.batch.commit', f'inventory:{inv.pk}')
        return inv.pk, digest


@transaction.atomic
def close_inventory(pk, actor):
    require_role(actor, Profile.Role.COORDINATOR)
    inv = DriveBatchInventory.objects.select_for_update().get(pk=pk)
    receipts = [dict(scope=c.scope, file_ids=c.file_ids, ids_digest=c.ids_digest, complete=c.committed)
                for c in inv.checkpoints.all()]
    count = validate_checkpoints(inv.manifest, receipts)
    if not inv.completed_at:
        inv.completed_at = timezone.now()
        inv.save(update_fields=['completed_at'])
        audit(actor, 'drive.inventory.complete', f'inventory:{inv.pk}')
    return count
