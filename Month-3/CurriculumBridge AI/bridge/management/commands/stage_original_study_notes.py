"""Stage original notes for independent coordinator review. Never publish."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from bridge.models import LearningResource
from bridge.original_study import STUDY_NOTES
from bridge.resource_library import ResourceForm, save_subject_tags
from bridge.subjects import SUBJECTS
from bridge.services import audit


class Command(BaseCommand):
    help = 'Stage project-authored bridge notes for independent review; never publish.'

    def add_arguments(self, parser):
        parser.add_argument('--actor', required=True, help='Existing coordinator username')

    @transaction.atomic
    def handle(self, *args, **options):
        actor = get_user_model().objects.filter(username=options['actor'], is_active=True,
                                                profile__role='coordinator').first()
        if not actor:
            raise CommandError('An active coordinator is required.')
        created = 0
        for title, grade, subject, language, summary in STUDY_NOTES:
            data = dict(title=title, kind='study', board='Independent bridge notes',
                jurisdiction='Not board aligned', grade=grade, subject=subject,
                edition='Original 1', language=language, medium=language, term='Supplementary',
                programme='Supplementary practice', publisher='CurriculumBridge project',
                summary=summary, source_url='', rights_basis='original',
                rights_reference='Project-authored original practice note; review required',
                source_access='original', visibility='private')
            scope = {k: data[k] for k in ('title', 'board', 'grade', 'subject', 'edition', 'language')}
            existing = LearningResource.objects.filter(**scope).first()
            if existing:
                if (existing.source_access != 'original' or existing.summary != summary
                        or existing.rights_basis != 'original' or existing.medium != language):
                    raise CommandError('A note scope conflicts with existing records.')
                continue
            form = ResourceForm(data)
            if not form.is_valid():
                raise CommandError('Original note validation failed: ' + ', '.join(form.errors))
            obj = form.save(commit=False)
            obj.subject_id = form.cleaned_data['subject_codes'][0]
            obj.subject = SUBJECTS[obj.subject_id]
            obj.created_by = actor
            obj.status, obj.visibility = 'pending', 'private'
            obj.save()
            save_subject_tags(obj, form.cleaned_data['subject_codes'])
            audit(actor, 'resource.submit', f'resource:{obj.pk}')
            created += 1
        self.stdout.write(f'Staged {created} original notes. Independent review required.')
