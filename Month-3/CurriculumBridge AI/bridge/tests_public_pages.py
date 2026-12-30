from django.test import TestCase, Client, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from .models import Profile

@override_settings(CACHES={'default': {'BACKEND':'django.core.cache.backends.locmem.LocMemCache'}})
class PublicPagesTests(TestCase):
    def test_guest_flow_and_csrf(self):
        self.assertContains(self.client.get('/'), 'New school?')
        self.assertNotContains(self.client.get('/'), 'CurriculumBridge AI')
        for label in ('Textbooks', 'Syllabuses', 'Question papers', 'Study materials'):
            self.assertContains(self.client.get('/'), label)
        result = self.client.post('/try', {'answer':'b'})
        self.assertContains(result, '2/4 equals 1/2')
        self.assertContains(result, 'Register')
        self.assertTrue(self.client.session['guest_activity_done'])
        self.assertEqual(get_user_model().objects.count(), 0)
        self.assertEqual(Client(enforce_csrf_checks=True).post('/try', {'answer':'b'}).status_code, 403)

    def test_registration_is_unassigned_student_only(self):
        data = {'username':'learner-demo', 'password1':'Synthetic-example-4921!', 'password2':'Synthetic-example-4921!',
                'role':'coordinator','is_staff':'1','is_superuser':'1'}
        self.assertRedirects(self.client.post('/register', data), '/registration-done')
        u = get_user_model().objects.get(username='learner-demo')
        self.assertEqual(u.profile.role, Profile.Role.STUDENT)
        self.assertFalse(u.is_staff or u.is_superuser)
        self.assertFalse(hasattr(u, 'learnerprofile'))
        self.assertTrue(self.client.login(username='learner-demo', password=data['password1']))
        self.assertEqual(self.client.get('/api/transfers').json(), [])
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_invalid_and_duplicate_are_generic(self):
        data = {'username':'learner-demo','password1':'Synthetic-example-4921!','password2':'Synthetic-example-4921!'}
        self.client.post('/register', data)
        duplicate = self.client.post('/register', data)
        invalid = self.client.post('/register', dict(data, username='other-demo',password2='bad'))
        for response in (duplicate,invalid):
            self.assertContains(response, 'Could not create the account.')
        self.assertEqual(get_user_model().objects.count(),1)

    def test_login_rejects_external_next(self):
        get_user_model().objects.create_user('example', password='Synthetic-example-4921!')
        response = self.client.post('/login?next=https://example.invalid/', {'username':'example','password':'Synthetic-example-4921!'})
        self.assertEqual(response['Location'], '/')

    def test_registration_throttle(self):
        for _ in range(8): self.client.post('/register', {})
        self.assertContains(self.client.post('/register', {}), 'Too many attempts')
