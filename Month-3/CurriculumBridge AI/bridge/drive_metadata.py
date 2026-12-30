"""Metadata-only Google Drive reader. No arbitrary URLs, downloads or write methods."""
import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from django.conf import settings
from django.db import transaction, IntegrityError
from django.utils import timezone
from .models import DriveFileMetadata, LearningResource, ResourceReviewEvent, Profile
from .knowledge import require_role
from .services import WorkflowError, audit
from .private_resources import NoRedirect

ID = re.compile(r'[A-Za-z0-9_-]{10,128}')
FOLDER = 'application/vnd.google-apps.folder'
ALLOWED = {'application/pdf','text/plain','application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.google-apps.document'}
MAX_PAGES, MAX_ENTRIES, MAX_DEPTH, MAX_FOLDERS = 20, 500, 4, 100
LARGE_MAX_PAGES, LARGE_MAX_ENTRIES = 100, 5000
API = 'https://www.googleapis.com/drive/v3/files'


def folder_id(value):
    if not isinstance(value, str) or len(value) > 500:
        raise WorkflowError('Invalid Drive folder identifier')
    if ID.fullmatch(value):
        return value
    try:
        u = urllib.parse.urlsplit(value)
        match = re.fullmatch(r'/drive/(?:u/[0-9]+/)?folders/([A-Za-z0-9_-]{10,128})/?', u.path)
        query = urllib.parse.parse_qs(u.query, strict_parsing=True)
        if (u.scheme == 'https' and u.netloc == 'drive.google.com' and not u.fragment and match
                and (not query or query == {'usp':['sharing']})):
            return match.group(1)
    except ValueError:
        pass
    raise WorkflowError('Invalid Drive folder URL')


def _get(path, params):
    token = settings.CB_DRIVE_READ_TOKEN
    req = urllib.request.Request(API + path + '?' + urllib.parse.urlencode(params),
        headers={'Authorization':'Bearer ' + token, 'Accept':'application/json'}, method='GET')
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open(req, timeout=8) as response:
            body = response.read(2 * 1024 * 1024 + 1)
        if len(body) > 2 * 1024 * 1024:
            raise ValueError
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError
        return data
    except (OSError, ValueError, urllib.error.URLError) as exc:
        raise WorkflowError('Drive metadata is unavailable or invalid') from exc


def clean_name(value):
    return (isinstance(value, str) and 0 < len(value) <= 200 and
        not any(ord(c) < 32 or c in '/\\' for c in value))


def infer(name, path):
    text = (path + ' ' + name).casefold()
    from .subjects import SUBJECTS
    result = {}
    for code, label in SUBJECTS.items():
        if code not in ('unspecified','multiple-subjects') and re.search(r'(?<!\w)' + re.escape(label.casefold()) + r'(?!\w)', text):
            result['subject'] = code
            break
    grade = re.search(r'\b(?:grade|class|standard|std)\s*[- ]?\s*([0-9]{1,2})\b', text)
    if grade:
        result['grade'] = 'Grade ' + grade.group(1)
    year = re.search(r'\b(20[0-9]{2})[-–](?:20)?([0-9]{2})\b', text)
    if year:
        result['edition'] = year.group(0)
    for label in ('CBSE','CISCE','Samacheer Kalvi','NCERT','NIOS','Cambridge','IB'):
        if re.search(r'(?<!\w)' + re.escape(label.casefold()) + r'(?!\w)', text):
            result['board'] = label
            break
    for label, code in [('English','en'),('Hindi','hi'),('Tamil','ta'),('Telugu','te')]:
        if re.search(r'(?<!\w)' + label.casefold() + r'(?!\w)', text):
            result['language'] = code
            break
    return result  # Never infer teaching medium from a filename.


def scan(requested=None, *, large=False, verified_scope=None):
    if not settings.CB_DRIVE_SCOPE_ATTESTED or not settings.CB_DRIVE_READ_TOKEN or not settings.CB_DRIVE_FOLDER_ID:
        raise WorkflowError('Drive metadata import is not configured')
    if not re.fullmatch(r'[A-Za-z0-9._~+/=-]{20,4096}', settings.CB_DRIVE_READ_TOKEN):
        raise WorkflowError('Invalid Drive credential configuration')
    root = folder_id(verified_scope or settings.CB_DRIVE_FOLDER_ID)
    if requested and folder_id(requested) != root:
        raise WorkflowError('Folder is outside the configured scope')
    meta = _get('/' + root, {'fields':'id,mimeType,trashed,capabilities(canListChildren)', 'supportsAllDrives':'true'})
    if meta.get('id') != root or meta.get('mimeType') != FOLDER or meta.get('trashed') or meta.get('capabilities',{}).get('canListChildren') is False:
        raise WorkflowError('Configured folder cannot be listed')
    queue, visited, files = [(root, 0, '')], set(), {}
    pages = entries = 0
    seen_ids = {root}
    while queue:
        parent, depth, prefix = queue.pop(0)
        if parent in visited:
            raise WorkflowError('Repeated folder in Drive listing')
        visited.add(parent)
        if len(visited) > MAX_FOLDERS:
            raise WorkflowError('Folder limit exceeded')
        token, tokens = '', set()
        while True:
            pages += 1
            if pages > (LARGE_MAX_PAGES if large else MAX_PAGES):
                raise WorkflowError('Page limit exceeded; narrow the folder')
            params = {'q': "'" + parent + "' in parents and trashed = false",
                'fields':'nextPageToken,incompleteSearch,files(id,name,mimeType,modifiedTime,size,md5Checksum,parents,trashed)',
                'pageSize':'100', 'supportsAllDrives':'true','includeItemsFromAllDrives':'true'}
            if token:
                params['pageToken'] = token
            data = _get('', params)
            if data.get('incompleteSearch') or not isinstance(data.get('files'), list):
                raise WorkflowError('Incomplete Drive listing')
            for item in data['files']:
                entries += 1
                if entries > (LARGE_MAX_ENTRIES if large else MAX_ENTRIES):
                    raise WorkflowError('Entry limit exceeded; narrow the folder')
                if (not isinstance(item, dict) or not isinstance(item.get('id'), str)
                    or not ID.fullmatch(item['id']) or not isinstance(item.get('parents'), list)
                    or item['parents'] != [parent]):
                    raise WorkflowError('Out-of-scope Drive entry')
                if item['id'] in seen_ids:
                    raise WorkflowError('Duplicate or cross-parent Drive ID')
                seen_ids.add(item['id'])
                if item.get('trashed'):
                    continue
                mime, name, fid = item.get('mimeType'), item.get('name'), item['id']
                if mime not in ALLOWED and mime != FOLDER:
                    continue  # Includes shortcuts. Never follow their targets.
                if not clean_name(name):
                    raise WorkflowError('Invalid Drive entry name')
                path = prefix + name
                if len(path) > 1000:
                    raise WorkflowError('Drive path limit exceeded')
                if mime == FOLDER:
                    if depth >= MAX_DEPTH:
                        raise WorkflowError('Folder depth limit exceeded')
                    queue.append((fid, depth + 1, path + '/'))
                    continue
                try:
                    modified = datetime.fromisoformat(item['modifiedTime'].replace('Z','+00:00'))
                    if modified.tzinfo is None:
                        raise ValueError
                    size = int(item['size']) if 'size' in item else None
                    checksum = item.get('md5Checksum','')
                    if (size is not None and not 0 <= size <= 9223372036854775807) or (checksum and not re.fullmatch(r'[a-fA-F0-9]{32}', checksum)):
                        raise ValueError
                except (KeyError, TypeError, ValueError) as exc:
                    raise WorkflowError('Invalid Drive file metadata') from exc
                record = dict(file_id=fid, folder_id=root, name=name, mime_type=mime,
                    modified_at=modified.isoformat(), size_bytes=size, md5=checksum.lower(), private_path=path,
                    suggestions=infer(name, prefix))
                if fid in files and files[fid] != record:
                    raise WorkflowError('Conflicting Drive file IDs')
                files[fid] = record
            token = data.get('nextPageToken','')
            if not token:
                break
            if not isinstance(token,str) or len(token) > 2048 or token in tokens:
                raise WorkflowError('Invalid Drive page token')
            tokens.add(token)
    return [files[k] for k in sorted(files)]


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@transaction.atomic
def import_rows(rows, actor, root, *, reconcile=True):
    require_role(actor, Profile.Role.COORDINATOR)
    created = changed = missing = 0
    root = folder_id(root)
    for row in rows:
        if row['folder_id'] != root:
            raise WorkflowError('Drive row is outside the configured folder')
        meta = DriveFileMetadata.objects.select_for_update().select_related('resource').filter(file_id=row['file_id']).first()
        values = {k:row[k] for k in ('folder_id','mime_type','size_bytes','md5','private_path','suggestions')}
        values['modified_at'] = datetime.fromisoformat(row['modified_at'])
        if meta:
            if meta.folder_id != row['folder_id']:
                raise WorkflowError('Drive file belongs to another configured folder')
            if meta.in_scope and all(getattr(meta,k) == v for k,v in values.items()):
                continue
            resource = meta.resource
            before = {'status':resource.status,'visibility':resource.visibility,'viewer_allowed':meta.viewer_allowed}
            resource.status, resource.visibility, resource.reviewed_by = 'pending','private',None
            resource.save(update_fields=['status','visibility','reviewed_by'])
            for k,v in values.items():
                setattr(meta,k,v)
            meta.in_scope = True
            meta.classified_by = meta.classified_at = None
            meta.viewer_allowed, meta.viewer_permission_ref = False, ''
            meta.save()
            ResourceReviewEvent.objects.create(resource=resource, actor=actor, before=before,
                after={'status':'pending','visibility':'private','viewer_allowed':False}, note='Drive metadata changed; review required')
            audit(actor, 'drive.changed', f'resource:{resource.pk}')
            changed += 1
            continue
        resource = LearningResource.objects.create(title=row['name'], kind='study', board='Unclassified',
            jurisdiction='Unclassified', grade='Unclassified', subject='Subject not specified', subject_id='unspecified',
            edition='Unclassified', language='und', medium='unknown', summary='Private Drive metadata. Classification and rights pending.',
            rights_basis='link', rights_reference='Permission pending', source_access='drive', visibility='private', created_by=actor)
        try:
            with transaction.atomic():
                DriveFileMetadata.objects.create(resource=resource, file_id=row['file_id'], **values)
        except IntegrityError as exc:
            raise WorkflowError('Concurrent Drive import; retry preview') from exc
        audit(actor, 'resource.submit', f'resource:{resource.pk}')
        created += 1
    ids = [r['file_id'] for r in rows]
    absent = DriveFileMetadata.objects.select_for_update().filter(folder_id=root, in_scope=True).exclude(file_id__in=ids)
    for meta in (absent.select_related('resource') if reconcile else []):
        resource = meta.resource
        before = {'status':resource.status,'visibility':resource.visibility,'viewer_allowed':meta.viewer_allowed}
        resource.status, resource.visibility, resource.reviewed_by = 'pending','private',None
        resource.save(update_fields=['status','visibility','reviewed_by'])
        meta.in_scope, meta.viewer_allowed = False, False
        meta.classified_by = meta.classified_at = None
        meta.save(update_fields=['in_scope','viewer_allowed','classified_by','classified_at'])
        ResourceReviewEvent.objects.create(resource=resource, actor=actor, before=before,
            after={'status':'pending','visibility':'private','viewer_allowed':False}, note='No longer in vetted Drive listing')
        audit(actor, 'drive.removed', f'resource:{resource.pk}')
        missing += 1
    audit(actor, 'drive.import', f'new:{created};changed:{changed};missing:{missing}')
    return created, changed, missing
