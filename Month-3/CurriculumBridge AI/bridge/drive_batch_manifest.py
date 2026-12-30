"""Validate private, coordinator prepared batch manifests before any Drive access."""
import hashlib
import json
from .drive_metadata import folder_id
from .services import WorkflowError


def validate_manifest(data, approved_root):
    root = folder_id(approved_root)
    if not isinstance(data, dict) or data.get('root') != root:
        raise WorkflowError('Manifest root mismatch')
    batches = data.get('batches')
    if not isinstance(batches, list) or not 1 <= len(batches) <= 1000:
        raise WorkflowError('Invalid batch count')
    paths, ids = [], set()
    for batch in batches:
        if not isinstance(batch, dict):
            raise WorkflowError('Invalid batch')
        chain = batch.get('chain')
        if not isinstance(chain, list) or not 2 <= len(chain) <= 5:
            raise WorkflowError('Invalid ancestry chain')
        if any(not isinstance(x, str) or folder_id(x) != x for x in chain):
            raise WorkflowError('Invalid folder ID')
        if chain[0] != root or len(set(chain)) != len(chain) or chain[-1] in ids:
            raise WorkflowError('Invalid batch scope')
        path = tuple(chain)
        for other in paths:
            if path[:len(other)] == other or other[:len(path)] == path or path[-1] in other or other[-1] in path:
                raise WorkflowError('Overlapping batch scopes')
        paths.append(path)
        ids.add(path[-1])
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
        separators=(',', ':')).encode()).hexdigest()

def validate_checkpoints(manifest, checkpoints):
    """Check completed batch receipts together before accepting an inventory."""
    scopes = {b['chain'][-1] for b in manifest['batches']}
    seen, completed = set(), set()
    for receipt in checkpoints:
        if not isinstance(receipt, dict):
            raise WorkflowError('Invalid checkpoint')
        scope, ids = receipt.get('scope'), receipt.get('file_ids')
        if scope not in scopes or scope in completed or receipt.get('complete') is not True:
            raise WorkflowError('Incomplete or duplicate checkpoint')
        if not isinstance(ids, list) or len(ids) > 5000:
            raise WorkflowError('Invalid checkpoint IDs')
        from .drive_metadata import ID
        for fid in ids:
            if not isinstance(fid, str) or not ID.fullmatch(fid) or fid in seen:
                raise WorkflowError('Duplicate or invalid checkpoint file ID')
            seen.add(fid)
        expected = hashlib.sha256(json.dumps(sorted(ids), separators=(',', ':')).encode()).hexdigest()
        if receipt.get('ids_digest') != expected:
            raise WorkflowError('Checkpoint digest mismatch')
        completed.add(scope)
    if completed != scopes:
        raise WorkflowError('Inventory is incomplete')
    return len(seen)
