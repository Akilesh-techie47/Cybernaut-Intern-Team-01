from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.conf import settings
from bridge.drive_offline import read_snapshot
from bridge.drive_metadata import digest, import_rows, folder_id
from bridge.models import Profile, DriveFileMetadata
from bridge.services import WorkflowError, audit

class Command(BaseCommand):
    help = 'Preview or stage an operator-attested private offline Drive metadata snapshot.'

    def add_arguments(self, parser):
        parser.add_argument('--actor', required=True)
        parser.add_argument('--snapshot-file', required=True)
        parser.add_argument('--sha256', required=True)
        parser.add_argument('--commit', action='store_true')
        parser.add_argument('--digest')

    def handle(self, *args, **o):
        try:
            actor = get_user_model().objects.get(username=o['actor'], is_active=True,
                profile__role=Profile.Role.COORDINATOR)
            rows, folders, counts = read_snapshot(o['snapshot_file'], o['sha256'])
            fingerprint = digest(rows)
            if not o['commit']:
                self.stdout.write(f'Preview: {folders} folders, {len(rows)} documents; MIME {counts}; digest {fingerprint}')
                return
            if o['digest'] != fingerprint:
                raise WorkflowError('Reviewed digest required')
            root = folder_id(settings.CB_DRIVE_FOLDER_ID)
            with transaction.atomic():
                existing = DriveFileMetadata.objects.select_for_update().filter(file_id__in=[r['file_id'] for r in rows])
                if existing.exclude(resource__status='pending',resource__visibility='private').exists():
                    raise WorkflowError('Existing reviewed records require separate review')
                created, changed, _ = 0, 0, 0
                for i in range(0,len(rows),250):
                    a,b,_ = import_rows(rows[i:i+250], actor, root, reconcile=False)
                    created += a
                    changed += b
                audit(actor, 'drive.offline.stage', 'snapshot-sha256:' + o['sha256'])
            self.stdout.write(f'Staged {created} new, {changed} changed. No reconciliation or publication.')
        except (get_user_model().DoesNotExist, OSError, WorkflowError) as exc:
            raise CommandError('Snapshot rejected or coordinator not authorized.') from exc
