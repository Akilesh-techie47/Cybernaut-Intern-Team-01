from io import BytesIO
from email.message import Message
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from .models import Profile, LearningResource, AuditEvent
from .resource_library import safe_link


class ResourceLibraryTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.users = {}
        for name, role in [('a','coordinator'), ('b','coordinator'), ('t','teacher'), ('s','student')]:
            u = User.objects.create_user(username=name)
            Profile.objects.create(user=u, role=role)
            self.users[name] = u
        self.data = dict(title='Fictional numbers guide', kind='study', board='Fictional Board',
            jurisdiction='India / Tamil Nadu', grade='Standard 6', subject='Mathematics',
            edition='Demo 1', language='ta', summary='Original synthetic practice outline.',
            source_url='', rights_basis='original', rights_reference='Project-authored fixture',
            medium='ta', term='Term 1', publisher='Fictional publisher', source_access='original', visibility='public')

    def test_review_visibility_and_scoping(self):
        self.assertEqual(self.client.get('/library').status_code, 302)
        self.client.force_login(self.users['a'])
        self.assertEqual(self.client.post('/library', self.data).status_code, 302)
        obj = LearningResource.objects.get()
        self.assertTrue(AuditEvent.objects.filter(action='resource.submit').exists())
        url = f'/library/{obj.pk}/review'
        self.assertEqual(self.client.post(url, {'decision':'approved','note':'Self'}).status_code, 403)
        self.client.force_login(self.users['s'])
        self.assertNotContains(self.client.get('/library'), self.data['title'])
        self.assertEqual(self.client.post('/library', self.data).status_code, 403)
        self.assertEqual(self.client.post(url, {'decision':'approved','note':'No'}).status_code, 403)
        self.client.force_login(self.users['b'])
        self.assertEqual(self.client.post(url, {'decision':'approved','note':'Original checked'}).status_code, 302)
        obj.refresh_from_db()
        self.assertEqual(obj.status, 'approved')
        self.assertTrue(AuditEvent.objects.filter(action='resource.approved').exists())
        self.client.force_login(self.users['t'])
        self.assertContains(self.client.get('/library', {'language':'ta','subject':'Mathematics'}), self.data['title'])
        self.assertNotContains(self.client.get('/library', {'language':'hi'}), self.data['title'])
        self.assertNotContains(self.client.get('/library'), self.data['rights_reference'])

    @override_settings(CB_STORAGE_URL='https://synthetic.supabase.co',
                       CB_STORAGE_BUCKET='test', CB_STORAGE_SIGNING_KEY='test-only')
    def test_pdf_reader_enforces_review_and_visibility_for_content(self):
        obj = LearningResource.objects.create(**self.data, created_by=self.users['a'])
        obj.storage_key = f'resources/{obj.pk}/sample.pdf'
        obj.save(update_fields=['storage_key'])
        reader, content = f'/library/{obj.pk}/read', f'/library/{obj.pk}/pdf-content'
        self.assertEqual(self.client.get(content).status_code, 302)
        self.client.force_login(self.users['s'])
        with patch('bridge.private_resources.open_pdf') as fetch:
            self.assertNotContains(self.client.get('/library'), reader)
            self.assertEqual(self.client.get(content).status_code, 404)
            obj.status, obj.reviewed_by = 'approved', self.users['b']
            obj.visibility = 'private'
            obj.save(update_fields=['status', 'reviewed_by', 'visibility'])
            self.assertEqual(self.client.get(reader).status_code, 404)
            self.assertEqual(self.client.get(content).status_code, 404)
            fetch.assert_not_called()
            self.client.force_login(self.users['a'])
            self.assertContains(self.client.get('/library'), reader)
            self.assertContains(self.client.get(reader), content)
            obj.visibility = 'public'
            obj.save(update_fields=['visibility'])
            self.client.force_login(self.users['s'])
            data = b'%PDF-1.7 synthetic bytes'
            fetch.return_value = (BytesIO(data), len(data))
            response = self.client.get(content)
            self.assertEqual(response['Content-Type'], 'application/pdf')
            self.assertIn('no-store', response['Cache-Control'])
            self.assertEqual(b''.join(response.streaming_content), data)
            response.close()
            obj.source_access = 'drive'
            obj.save(update_fields=['source_access'])
            self.assertNotContains(self.client.get('/library'), reader)
            self.assertEqual(self.client.get(content).status_code, 403)
            self.assertEqual(fetch.call_count, 1)

    def test_reject_unsafe_links_and_duplicates(self):
        self.client.force_login(self.users['a'])
        for url in ['http://ncert.nic.in/a','https://ncert.nic.in.evil.org/a','https://user@ncert.nic.in/a']:
            self.assertFalse(safe_link(url))
            self.client.post('/library', {**self.data, 'source_url':url})
        self.assertFalse(LearningResource.objects.exists())
        self.client.post('/library', self.data)
        self.client.post('/library', self.data)
        self.assertEqual(LearningResource.objects.count(), 1)

    def test_publisher_links_are_available_without_showing_private_drive_records(self):
        LearningResource.objects.create(**{**self.data, 'title': 'Pending Drive fixture',
            'source_access': 'drive', 'visibility': 'private'}, created_by=self.users['a'])
        self.client.force_login(self.users['s'])
        page = self.client.get('/library', {'drive': '1'})
        self.assertContains(page, 'href="/library/publishers"')
        self.assertNotContains(page, 'Pending Drive fixture')
        self.client.logout()
        page = self.client.get('/library/publishers')
        for url in ('https://www.ncert.nic.in/index.php',
                    'https://rcguwahati.nios.ac.in/study-material-pdfs.html',
                    'https://cse.ap.gov.in/loadacademictextbookpublicview',
                    'https://scert.cg.gov.in/pdf/textbook.htm'):
            self.assertContains(page, f'href="{url}" target="_blank" rel="noopener noreferrer"')
        self.assertNotContains(page, 'Pending Drive fixture')
        self.assertNotContains(page, 'drive.google.com/file/')
        self.assertNotContains(page, 'https://www.cambridgeinternational.org/')

    def test_public_workbook_has_source_attribution_and_only_serves_reviewed_bytes(self):
        from bridge import open_workbook
        url = '/library/open-workbook'
        page = self.client.get(url)
        self.assertContains(page, open_workbook.PDF_URL)
        self.assertContains(page, 'https://creativecommons.org/licenses/by/3.0/')
        self.assertContains(page, 'Supplemental Maths practice from Utah')
        self.assertContains(page, f'data-content="{url}/pdf"')
        data = b'%PDF-1.7 original test file'
        with patch.object(open_workbook, 'workbook_bytes', return_value=data):
            response = self.client.get(url + '/pdf')
            self.assertEqual(response.content, data)
            self.assertEqual(response['Content-Type'], 'application/pdf')
        headers = Message()
        headers['Content-Type'] = 'application/pdf'
        headers['Content-Length'] = str(len(data))
        with (
            patch.object(open_workbook, 'PDF_SIZE', len(data)),
            patch.object(open_workbook, 'build_opener') as build,
        ):
            upstream = build.return_value.open.return_value.__enter__.return_value
            upstream.status, upstream.headers, upstream.read.return_value = 200, headers, data
            open_workbook.workbook_bytes.cache_clear()
            self.assertEqual(self.client.get(url + '/pdf').status_code, 503)
            request = build.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, open_workbook.PDF_URL)
            open_workbook.workbook_bytes.cache_clear()

    def test_theme_session_and_redirect(self):
        self.client.force_login(self.users['s'])
        response = self.client.post('/theme', {'theme':'dark','next':'https://example.org/'})
        self.assertEqual(response.url, '/')
        self.assertContains(self.client.get('/library'), 'data-theme="dark"')
        self.client.post('/theme', {'theme':'light','next':'/library'})
        self.assertContains(self.client.get('/library'), 'data-theme="light"')

    def test_empty_catalogue_examples_and_grade_language_aliases(self):
        self.client.force_login(self.users['s'])
        page = self.client.get('/library', {'grade':'7'})
        self.assertEqual(len(page.context['filters']), 9)
        self.assertTrue(all(field['options'] for field in page.context['filters']))
        self.assertContains(page, 'No reviewed resources')
        self.assertNotContains(page, 'No resources match')
        self.client.force_login(self.users['a'])
        self.client.post('/library', {**self.data, 'board':'Tamil Nadu', 'grade':'Standard 7',
            'subject':'Tamil', 'kind':'textbook'})
        item = LearningResource.objects.get()
        self.client.force_login(self.users['b'])
        self.client.post(f'/library/{item.pk}/review', {'decision':'approved','note':'Synthetic test'})
        self.client.force_login(self.users['s'])
        filters = dict(grade='7', language='Tamil', medium='தமிழ்', subject='Tamil',
                       kind='textbook', board='Tamil Nadu')
        self.assertContains(self.client.get('/library', filters), item.title)
        self.assertContains(self.client.get('/library', {'grade':'6'}), 'No resources match')

    def test_tamil_homepage_body_links_and_faq(self):
        self.client.post('/language', {'language':'ta','next':'/'})
        page = self.client.get('/')
        for label in ('மேலே செல்லவும்','பயிற்சியை முயலுங்கள்','கணக்கு இல்லாமல் முயலலாமா?', 'பயிற்றுமொழியும் மாறலாம்'):
            self.assertContains(page, label)
