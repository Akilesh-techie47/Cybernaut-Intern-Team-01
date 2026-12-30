"""Offline, operator-attested Drive metadata snapshot validation. No network access."""
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from django.conf import settings
from . import drive_metadata as drive
from .services import WorkflowError

MAX_BYTES = 32 * 1024 * 1024
MAX_DOCS, MAX_FOLDERS, MAX_DEPTH = 15000, 1000, 12
SCOPE = 'https://www.googleapis.com/auth/drive.metadata.readonly'

def require(ok):
    if not ok:
        raise WorkflowError('Invalid offline snapshot')

def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result)
        result[key] = value
    return result

def read_snapshot(path, expected_sha):
    require(settings.CB_DRIVE_SCOPE_ATTESTED and bool(settings.CB_DRIVE_FOLDER_ID))
    require(isinstance(expected_sha, str) and re.fullmatch('[a-f0-9]{64}', expected_sha))
    with open(path, 'rb') as f:
        raw = f.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES and hashlib.sha256(raw).hexdigest() == expected_sha)
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                          parse_constant=lambda _: require(False))
        return validate(data)
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        raise WorkflowError('Invalid offline snapshot') from exc

def validate(data):
    root = drive.folder_id(settings.CB_DRIVE_FOLDER_ID)
    require(isinstance(data, dict) and set(data) ==
            {'version','root','scope','complete','folders','documents','counts','skipped'})
    require(type(data['version']) is int and data['version'] == 1 and data['root'] == root
            and data['scope'] == SCOPE and data['complete'] is True)
    folders, docs = data['folders'], data['documents']
    require(isinstance(folders,list) and 1 <= len(folders) <= MAX_FOLDERS
            and isinstance(docs,list) and len(docs) <= MAX_DOCS)
    require(type(data['skipped']) is int and 0 <= data['skipped'] <= MAX_DOCS)
    known, used = {}, set()
    for f in folders:
        require(isinstance(f,dict) and set(f) == {'id','chain','path'})
        fid, chain, path = f['id'], f['chain'], f['path']
        require(isinstance(fid,str) and drive.ID.fullmatch(fid) and fid not in used)
        require(isinstance(chain,list) and 1 <= len(chain) <= MAX_DEPTH + 1
                and all(isinstance(x,str) and drive.ID.fullmatch(x) for x in chain)
                and chain[0] == root and chain[-1] == fid and len(set(chain)) == len(chain))
        require(isinstance(path,list) and len(path) == len(chain)-1
                and all(drive.clean_name(x) and x not in ('.','..') for x in path)
                and len('/'.join(path)) <= 900)
        used.add(fid)
        known[fid] = (chain,path)
    require(root in known and known[root] == ([root],[]))
    for fid,(chain,path) in known.items():
        if fid != root:
            require(chain[-2] in known and known[chain[-2]] == (chain[:-1],path[:-1]))
    rows, counts = [], Counter()
    for d in docs:
        require(isinstance(d,dict) and set(d) == {'metadata','parent_chain','folder_path'})
        m = d['metadata']
        require(isinstance(m,dict) and {'id','name','mimeType','parents','trashed','modifiedTime'} <= set(m)
                and set(m) <= {'id','name','mimeType','parents','trashed','modifiedTime','size','md5Checksum'})
        fid,name,mime,parents = m['id'],m['name'],m['mimeType'],m['parents']
        require(isinstance(fid,str) and drive.ID.fullmatch(fid) and fid not in used
                and drive.clean_name(name) and name not in ('.','..') and mime in drive.ALLOWED
                and m['trashed'] is False and isinstance(parents,list) and len(parents)==1
                and isinstance(parents[0],str) and parents[0] in known)
        chain,path = known[parents[0]]
        require(d['parent_chain'] == chain and d['folder_path'] == path)
        private_path = '/'.join(path+[name])
        require(len(private_path) <= 1000)
        stamp = m['modifiedTime']
        require(isinstance(stamp,str) and len(stamp) <= 40)
        modified = datetime.fromisoformat(stamp.replace('Z','+00:00'))
        require(modified.tzinfo is not None)
        size = m.get('size')
        if size is not None:
            require(isinstance(size,str) and re.fullmatch('[0-9]{1,19}',size) and int(size) <= 9223372036854775807)
            size = int(size)
        checksum = m.get('md5Checksum','')
        require(isinstance(checksum,str) and (not checksum or re.fullmatch('[a-fA-F0-9]{32}',checksum)))
        used.add(fid)
        counts[mime] += 1
        rows.append(dict(file_id=fid,folder_id=root,name=name,mime_type=mime,
            modified_at=modified.isoformat(),size_bytes=size,md5=checksum.lower(),
            private_path=private_path,suggestions=drive.infer(name,'/'.join(path))))
    require(isinstance(data['counts'],dict) and all(type(v) is int and v >= 0 for v in data['counts'].values())
            and dict(counts) == data['counts'])
    return sorted(rows,key=lambda r:r['file_id']), len(folders), dict(counts)
