from django.contrib.auth import get_user_model
from django.test import TestCase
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

    def test_reject_unsafe_links_and_duplicates(self):
        self.client.force_login(self.users['a'])
        for url in ['http://ncert.nic.in/a','https://ncert.nic.in.evil.org/a','https://user@ncert.nic.in/a']:
            self.assertFalse(safe_link(url))
            self.client.post('/library', {**self.data, 'source_url':url})
        self.assertFalse(LearningResource.objects.exists())
        self.client.post('/library', self.data)
        self.client.post('/library', self.data)
        self.assertEqual(LearningResource.objects.count(), 1)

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
