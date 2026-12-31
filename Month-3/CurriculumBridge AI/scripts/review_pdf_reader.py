"""Serve a disposable synthetic PDF and the Render static route for browser review."""
import argparse
import io
import os
import secrets
import tempfile
from pathlib import Path
from unittest.mock import patch


def synthetic_pdf():
    """Build a tiny original three-page PDF without a library or network access."""
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [4 0 R 6 0 R 8 0 R] /Count 3 >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    for index, title in enumerate(('Number Lines', 'Moving Left', 'Check Your Answer')):
        stream = f'BT /F1 28 Tf 60 680 Td ({title}) Tj ET'.encode()
        objects.extend([
            (f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 540 720] '
             f'/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * index} 0 R >>').encode(),
            f'<< /Length {len(stream)} >>\nstream\n'.encode() + stream + b'\nendstream',
        ])
    body = b'%PDF-1.4\n'
    offsets = []
    for index, item in enumerate(objects, 1):
        offsets.append(len(body))
        body += f'{index} 0 obj\n'.encode() + item + b'\nendobj\n'
    xref = len(body)
    body += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode()
    body += b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets)
    return body + f'trailer\n<< /Root 1 0 R /Size {len(objects) + 1} >>\nstartxref\n{xref}\n%%EOF\n'.encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8778)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('Choose a port between 1024 and 65535')
    for key in list(os.environ):
        if key.startswith(('CB_', 'DJANGO_')):
            del os.environ[key]
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'
    from django.conf import settings

    settings.DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
    settings.ROOT_URLCONF = 'config.render_urls'
    settings.DEBUG = False
    settings.ALLOWED_HOSTS = ['127.0.0.1']
    settings.STORAGES = {**settings.STORAGES, 'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.ManifestStaticFilesStorage'}}
    settings.CB_STORAGE_URL = 'https://synthetic.supabase.co'
    settings.CB_STORAGE_BUCKET = 'test'
    settings.CB_STORAGE_SIGNING_KEY = 'synthetic-only'

    import django
    django.setup()
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from bridge.models import LearningResource, Profile

    data = synthetic_pdf()
    with tempfile.TemporaryDirectory(prefix='cb-pdf-smoke-') as static_dir:
        settings.STATIC_ROOT = Path(static_dir)
        call_command('migrate', verbosity=0, interactive=False)
        call_command('collectstatic', verbosity=0, interactive=False)
        users = get_user_model().objects
        password = secrets.token_urlsafe(18)
        student = users.create_user(username='pdf-demo-learner', password=password)
        Profile.objects.create(user=student, role=Profile.Role.STUDENT)
        record = LearningResource.objects.create(
            title='Synthetic PDF Number Lines', kind='textbook', grade='7', subject='Mathematics', language='en',
            created_by=users.create_user(username='pdf-demo-submitter'),
            reviewed_by=users.create_user(username='pdf-demo-reviewer'),
            rights_reference='Original synthetic smoke fixture', rights_basis='original',
            source_access='original', status='approved', visibility='public')
        record.storage_key = f'resources/{record.pk}/synthetic.pdf'
        record.save(update_fields=['storage_key'])
        print(f'Local PDF preview: http://127.0.0.1:{args.port}/library', flush=True)
        print(f'Synthetic login: {student.username} {password}', flush=True)
        with patch('bridge.private_resources.open_pdf', side_effect=lambda resource: (io.BytesIO(data), len(data))):
            call_command('runserver', f'127.0.0.1:{args.port}', use_reloader=False,
                         use_threading=False, use_static_handler=False)


if __name__ == '__main__':
    main()
