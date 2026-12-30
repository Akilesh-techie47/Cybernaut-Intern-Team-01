import hashlib
import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from .models import Profile, DriveFileMetadata
ROOT, CHILD, FILE = 'root_folder_12345', 'child_folder_12345', 'file_record_12345'
CONFIG = dict(CB_DRIVE_FOLDER_ID=ROOT, CB_DRIVE_READ_TOKEN='', CB_DRIVE_SCOPE_ATTESTED=True)
from .drive_offline import SCOPE

@override_settings(**CONFIG)
class OfflineSnapshotTests(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_user('offline-coordinator')
        Profile.objects.create(user=self.actor, role='coordinator')
        self.data = dict(version=1,root=ROOT,scope=SCOPE,complete=True,skipped=0,
            folders=[dict(id=ROOT,chain=[ROOT],path=[]),
                     dict(id=CHILD,chain=[ROOT,CHILD],path=['Math'])],
            documents=[dict(metadata=dict(id=FILE,name='Example.pdf',mimeType='application/pdf',
                parents=[CHILD],trashed=False,modifiedTime='2025-01-01T00:00:00Z'),
                parent_chain=[ROOT,CHILD],folder_path=['Math'])],counts={'application/pdf':1})

    def invoke(self, data, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'snapshot.json'
            raw = json.dumps(data).encode()
            p.write_bytes(raw)
            out = io.StringIO()
            call_command('import_drive_snapshot','--actor','offline-coordinator','--snapshot-file',str(p),
                '--sha256',hashlib.sha256(raw).hexdigest(),*extra,stdout=out)
            return out.getvalue()

    def test_preview_commit_retry_no_network(self):
        with patch('bridge.drive_metadata._get', side_effect=AssertionError):
            out = self.invoke(self.data)
            self.assertFalse(DriveFileMetadata.objects.exists())
            digest = out.split('digest ')[1].strip()
            for _ in range(2):
                self.invoke(self.data,'--commit','--digest',digest)
            item = DriveFileMetadata.objects.get()
            self.assertEqual(item.private_path,'Math/Example.pdf')
            self.assertEqual(item.resource.visibility,'private')
            self.assertEqual(item.resource.status,'pending')

    def test_bad_ancestry_duplicate_and_hash(self):
        import copy
        for change in ('parent','path','duplicate','count','scope','complete'):
            d = copy.deepcopy(self.data)
            if change == 'parent': d['documents'][0]['parent_chain'] = [ROOT]
            if change == 'path': d['documents'][0]['folder_path'] = ['Other']
            if change == 'duplicate': d['documents'].append(d['documents'][0])
            if change == 'count': d['counts'] = {}
            if change == 'scope': d['scope'] = 'other'
            if change == 'complete': d['complete'] = False
            with self.subTest(change=change), self.assertRaises(CommandError): self.invoke(d)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'x'; p.write_text('{}')
            with self.assertRaises(CommandError):
                call_command('import_drive_snapshot','--actor','offline-coordinator',
                             '--snapshot-file',str(p),'--sha256','0'*64)

    def test_role_and_digest_required(self):
        with self.assertRaises(CommandError):
            self.invoke(self.data,'--commit','--digest','wrong')
        self.actor.profile.role = 'teacher'; self.actor.profile.save()
        with self.assertRaises(CommandError): self.invoke(self.data)
