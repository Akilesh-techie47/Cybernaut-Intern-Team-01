"""Synthetic user-facing regression checks with the real internal Flask service."""
import io
import threading
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from werkzeug.serving import make_server, WSGIRequestHandler

from ml_service.app import create_app
from .models import BridgePlan, Concept, LearningResource, Profile, Transfer


class QuietHandler(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


class ReleaseWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', stdout=io.StringIO())
        users = get_user_model().objects
        cls.teacher = users.get(username='demo-teacher')
        cls.coordinator = users.get(username='demo-coordinator')
        cls.student = users.get(username='demo-student-2')
        cls.other = users.get(username='demo-student')

    def test_student_demo_shows_public_board_sources_and_original_activity(self):
        self.assertRedirects(self.client.get('/student-demo'), '/login?next=/student-demo')
        self.client.force_login(self.student)
        self.assertContains(self.client.get('/'), '/student-demo')
        response = self.client.get('/student-demo', {'jurisdiction': 'TN'})
        self.assertContains(response, 'A fictional school transfer')
        self.assertContains(response, 'Tamil Nadu')
        self.assertContains(response, 'CBSE')
        self.assertContains(response, 'Grade 7 Maths')
        self.assertContains(response, 'Show the answer')
        self.assertNotContains(response, '/india/scope/')
        self.assertEqual(self.client.post('/student-demo').status_code, 405)
        self.assertEqual(self.client.get('/india').status_code, 403)

    def test_student_demo_uses_reference_directory_when_tables_are_empty(self):
        from .india_models import IndiaAuthority, IndiaJurisdiction
        self.client.force_login(self.student)
        with (
            patch.object(IndiaJurisdiction.objects, 'order_by', return_value=IndiaJurisdiction.objects.none()),
            patch.object(IndiaAuthority.objects, 'filter', return_value=IndiaAuthority.objects.none()),
        ):
            response = self.client.get('/student-demo', {'jurisdiction': 'TN'})
            self.assertEqual(len(response.context['jurisdictions']), 36)
            self.assertContains(response, 'value="TN" selected')
            self.assertContains(response, 'State Common Board of School Education, Tamil Nadu')
            self.assertContains(response, 'historical Ministry of Education directory')
            self.assertContains(response, 'https://www.cbse.gov.in/')
            self.assertContains(self.client.get('/student-demo', {'jurisdiction': 'LA'}), 'Regional source pending')

    def test_grade7_book_opens_from_library_and_turns_pages(self):
        path = '/library/grade-7-maths/read'
        self.assertRedirects(self.client.get(path), '/login?next=' + path)
        for actor in (self.student, self.coordinator):
            self.client.force_login(actor)
            self.assertContains(self.client.get('/library'), f'href="{path}"')
            first = self.client.get(path)
            self.assertContains(first, 'Page 1 of 4')
            self.assertContains(first, 'Read the number line')
            self.assertContains(first, 'href="?page=2"')
            self.assertContains(first, 'data-book-page hidden', count=3)
            self.assertContains(first, 'The lift reaches floor 3')
            self.assertContains(first, 'bridge/book.js')
            second = self.client.get(path, {'page': 2})
            self.assertContains(second, 'Move left and right')
            self.assertContains(second, 'href="?page=1&amp;turn=back"')
            last = self.client.get(path, {'page': 4})
            self.assertContains(last, 'Check your reasoning')
            self.assertContains(last, 'data-book-next rel="next" aria-disabled="true"')

    @override_settings(SETTINGS_MODULE='config.settings_transition_review')
    def test_demo_material_reader_enforces_library_visibility(self):
        item = LearningResource.objects.create(title='Fictional fraction practice',
            kind='study', board='Fictional River Board', jurisdiction='Fictional',
            edition='Demo 1', grade='Standard 7', subject='Mathematics', language='en',
            source_access='original', publisher='Project demo', rights_basis='original',
            rights_reference='Original test fixture', created_by=self.coordinator,
            status='approved', visibility='public')
        url = f'/library/{item.pk}/read-demo'
        self.assertEqual(self.client.get(url).status_code, 302)
        for actor in (self.student, self.coordinator):
            self.client.force_login(actor)
            self.assertContains(self.client.get('/library'), url)
            self.assertContains(self.client.get(url), 'Use a common denominator')
        item.status, item.visibility = 'pending', 'private'
        item.save(update_fields=['status', 'visibility'])
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get('/library'), url)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_full_workflow_with_authenticated_flask(self):
        server = make_server('127.0.0.1', 0, create_app('synthetic-test-token'),
                             request_handler=QuietHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with override_settings(CB_ML_URL=f'http://127.0.0.1:{server.server_port}',
                                   CB_ML_TOKEN='synthetic-test-token', CB_ML_ALLOWED_HOSTS=set()):
                self.client.force_login(self.teacher)
                response = self.client.post('/action', {'action':'create_transfer',
                    'student':'SYN-002', 'journey':'unspecified'})
                self.assertEqual(response.status_code, 302)
                transfer = Transfer.objects.get(learner__synthetic_id='SYN-002')
                receiving = transfer.learner.receiving
                source = transfer.learner.previous.concepts.get(code='EQF')
                target = receiving.concepts.get(code='UNF')
                self.client.force_login(self.coordinator)
                response = self.client.post('/api/mappings/propose',
                    {'source_id':source.pk, 'curriculum_id':receiving.pk}, content_type='application/json')
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()['review_required'])
                self.client.force_login(self.teacher)
                self.assertEqual(self.client.post('/action', {'action':'assessment',
                    'transfer_id':transfer.pk, 'concept':[str(target.pk)],
                    'prompt_en':['Add 1/2 and 1/4'], 'prompt_ta':['1/2 மற்றும் 1/4 ஐக் கூட்டுக'],
                    'answer':['3/4']}).status_code, 302)
                assessment = transfer.assessments.latest('id')
                question = assessment.questions.get()
                self.client.force_login(self.student)
                self.assertEqual(self.client.get(f'/transfers/{transfer.pk}').status_code, 200)
                response = self.client.post(f'/api/transfers/{transfer.pk}/diagnostic', {
                    'assessment_id':assessment.pk, 'submission_key':str(uuid.uuid4()),
                    'answers':{str(question.pk):'2/6'}, 'language_confusion':[]},
                    content_type='application/json')
                self.assertEqual(response.status_code, 201)
                self.assertEqual(self.client.get(f'/api/transfers/{transfer.pk}/plans').json(), [])
                self.client.force_login(self.other)
                self.assertEqual(self.client.get(f'/transfers/{transfer.pk}').status_code, 404)
                self.client.force_login(self.teacher)
                self.assertContains(self.client.get(f'/transfers/{transfer.pk}'), 'practice')
                response = self.client.post('/action', {'action':'preview','transfer_id':transfer.pk})
                self.assertEqual(response.status_code, 200)
                ids = [str(item['id']) for item in response.context['items']]
                self.assertTrue(ids)
                response = self.client.post('/action', {'action':'save_preview',
                    'transfer_id':transfer.pk, 'version':'0', 'concept_id':ids})
                self.assertEqual(response.status_code, 302)
                plan = BridgePlan.objects.get(transfer=transfer)
                self.client.force_login(self.student)
                self.assertEqual(self.client.get(f'/api/transfers/{transfer.pk}/plans').json(), [])
                self.assertEqual(self.client.post(f'/api/plans/{plan.pk}/decision',
                    {'decision':'approved'}, content_type='application/json').status_code, 403)
                self.client.force_login(self.teacher)
                self.assertEqual(self.client.post('/action', {'action':'decide','transfer_id':transfer.pk,
                    'plan_id':plan.pk, 'decision':'approved'}).status_code, 302)
                self.client.force_login(self.student)
                self.assertEqual(self.client.get(f'/api/transfers/{transfer.pk}/plans').json()[0]['status'], 'approved')
                self.assertContains(self.client.get('/start-here'), 'Mathematics', status_code=200)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()

    def test_original_notes_are_private_until_independent_review(self):
        call_command('stage_original_study_notes', actor=self.coordinator.username, stdout=io.StringIO())
        call_command('stage_original_study_notes', actor=self.coordinator.username, stdout=io.StringIO())
        self.assertEqual(LearningResource.objects.count(), 6)
        self.assertEqual(LearningResource.objects.filter(status='pending', visibility='private').count(), 6)
        self.client.force_login(self.student)
        response = self.client.get('/library', {'subject':'Mathematics'})
        self.assertContains(response, 'No reviewed resources')
        self.assertNotContains(response, 'Fraction steps')
        reviewer = get_user_model().objects.create_user(username='second-coordinator')
        Profile.objects.create(user=reviewer, role='coordinator')
        item = LearningResource.objects.get(title='Fraction steps')
        self.client.force_login(reviewer)
        self.assertEqual(self.client.post(f'/library/{item.pk}/review',
            {'decision':'approved','visibility':'public','note':'Synthetic test review'}).status_code, 302)
        self.client.force_login(self.student)
        self.assertContains(self.client.get('/library', {'subject':'Maths','grade':'Standard 6'}), 'Fraction steps')
        self.assertNotContains(self.client.get('/library', {'subject':'Science'}), 'Fraction steps')

    def test_guest_activity_and_authenticated_call_to_action(self):
        self.assertEqual(self.client.get('/try').status_code, 200)
        self.assertContains(self.client.post('/try', {'answer':'b'}), 'Register')
        self.client.force_login(self.student)
        response = self.client.post('/try', {'answer':'b'})
        self.assertContains(response, 'Dashboard')
        self.assertNotContains(response, 'href="/register"')
