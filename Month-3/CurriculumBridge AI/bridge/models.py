from .languages import LANGUAGES
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Profile(models.Model):
    class Role(models.TextChoices):
        COORDINATOR = 'coordinator'
        TEACHER = 'teacher'
        STUDENT = 'student'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=16, choices=Role.choices)


class CurriculumSource(models.Model):
    title = models.CharField(max_length=240)
    issuer = models.CharField(max_length=120)
    url = models.URLField(max_length=500)
    edition = models.CharField(max_length=80, blank=True)
    checked_on = models.DateField()
    reuse_notes = models.TextField()
    scope_notes = models.TextField()
    source_kind = models.CharField(max_length=16, default='official', choices=[('official', 'Official source'), ('declared', 'Declared original or licensed source')])
    declared_scope = models.JSONField(default=dict, blank=True)
    rights_basis = models.CharField(max_length=16, blank=True)
    rights_reference = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['url', 'edition'], name='unique_source_edition')]


class Curriculum(models.Model):
    subject = models.CharField(max_length=80, default='Mathematics')
    board = models.CharField(max_length=60)
    version = models.CharField(max_length=24)
    grade = models.PositiveSmallIntegerField(null=True, blank=True)
    language = models.CharField(max_length=12, default='en-ta')
    jurisdiction = models.CharField(max_length=80, blank=True)
    programme = models.CharField(max_length=100, blank=True)
    local_year = models.CharField(max_length=40, blank=True)
    age_min = models.PositiveSmallIntegerField(null=True, blank=True)
    age_max = models.PositiveSmallIntegerField(null=True, blank=True)
    source = models.ForeignKey(CurriculumSource, null=True, blank=True, on_delete=models.PROTECT)
    synthetic = models.BooleanField(default=True)
    coverage = models.CharField(max_length=12, default='partial', choices=[('partial', 'Partial'), ('complete', 'Complete')])
    coverage_notes = models.TextField(blank=True)
    publication = models.CharField(max_length=12, default='draft', choices=[('draft', 'Draft'), ('published', 'Published')])
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='published_curricula')
    published_at = models.DateTimeField(null=True, blank=True)
    supersedes = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT,
                                   related_name='successors')

    def clean(self):
        if (self.age_min is None) != (self.age_max is None) or (self.age_min is not None and self.age_min > self.age_max):
            raise ValidationError('Provide a valid age range or leave both ages blank.')
        if not self.synthetic and not (self.source_id and self.jurisdiction and self.programme and self.local_year):
            raise ValidationError('Official curriculum requires source and stage metadata.')
        if self.coverage == 'complete' and not self.coverage_notes.strip():
            raise ValidationError('Complete coverage requires scope evidence.')
        if self.supersedes_id:
            previous = self.supersedes
            if (previous.pk == self.pk or previous.publication != 'published' or previous.synthetic
                    or previous.board != self.board or previous.subject != self.subject or previous.local_year != self.local_year
                    or previous.language != self.language or previous.version == self.version):
                raise ValidationError('Supersede a published version of the same scope and language.')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['board', 'version', 'grade', 'language', 'subject'], name='unique_curriculum_version'), models.CheckConstraint(condition=Q(grade__gte=5, grade__lte=7), name='curriculum_grade_range'),
                       models.CheckConstraint(condition=Q(age_min__isnull=True, age_max__isnull=True) | Q(age_min__isnull=False, age_max__isnull=False, age_min__lte=F('age_max')), name='curriculum_age_range'),
                       models.CheckConstraint(condition=Q(publication='draft') | Q(publication='published', published_by__isnull=False, published_at__isnull=False, source__isnull=False), name='curriculum_publication_evidence'),
                       models.UniqueConstraint(fields=['board', 'version', 'local_year', 'language', 'subject'], condition=Q(synthetic=False), name='unique_official_stage')]


class CurriculumImportBatch(models.Model):
    class State(models.TextChoices):
        VALIDATED = 'validated', 'Validated'
        REVIEWED = 'reviewed', 'Reviewed'
        REJECTED = 'rejected', 'Rejected'
        IMPORTED = 'imported', 'Imported'

    digest = models.CharField(max_length=64, unique=True)
    payload = models.JSONField()
    source_snapshot = models.JSONField(default=dict)
    state = models.CharField(max_length=16, choices=State.choices, default=State.VALIDATED)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name='curriculum_imports')
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                    related_name='reviewed_curriculum_imports')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True)
    curriculum = models.OneToOneField(Curriculum, null=True, blank=True, on_delete=models.PROTECT,
                                      related_name='import_batch')


class Strand(models.Model):
    curriculum = models.ForeignKey(Curriculum, on_delete=models.PROTECT, related_name='strands')
    code = models.CharField(max_length=32)
    title_en = models.CharField(max_length=120)
    title_ta = models.CharField(max_length=120, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['curriculum', 'code'], name='unique_curriculum_strand')]


class Concept(models.Model):
    curriculum = models.ForeignKey(Curriculum, on_delete=models.PROTECT, related_name='concepts')
    code = models.CharField(max_length=32)
    title_en = models.CharField(max_length=120)
    title_ta = models.CharField(max_length=120, blank=True)
    localized_titles = models.JSONField(default=dict, blank=True)
    description = models.TextField(blank=True)
    term = models.CharField(max_length=24, blank=True)
    aliases_en = models.JSONField(default=list, blank=True)
    aliases_ta = models.JSONField(default=list, blank=True)
    transliterations = models.JSONField(default=list, blank=True)
    localized_labels = models.JSONField(default=dict, blank=True)
    strand = models.ForeignKey(Strand, null=True, blank=True, on_delete=models.PROTECT)

    def clean(self):
        from .languages import LANGUAGE_CODES
        if (not isinstance(self.localized_labels, dict) or any(
                code not in LANGUAGE_CODES - {'en', 'ta'} or not isinstance(labels, list)
                or len(labels) > 10 or any(not isinstance(v, str) or not v.strip() or len(v) > 120 for v in labels)
                for code, labels in self.localized_labels.items())):
            raise ValidationError('Invalid localized labels.')
        if self.strand_id and self.curriculum_id != self.strand.curriculum_id:
            raise ValidationError('Strand must belong to the same curriculum.')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['curriculum', 'code'], name='unique_concept_code')]


class LearningOutcome(models.Model):
    concept = models.ForeignKey(Concept, on_delete=models.PROTECT, related_name='outcomes')
    code = models.CharField(max_length=32)
    verb = models.CharField(max_length=60)
    summary_en = models.CharField(max_length=240)
    summary_ta = models.CharField(max_length=240, blank=True)
    localized_summaries = models.JSONField(default=dict, blank=True)
    depth = models.CharField(max_length=20, choices=[('introduce', 'Introduce'), ('apply', 'Apply'), ('reason', 'Reason')])
    assessment_mode = models.CharField(max_length=40)
    source = models.ForeignKey(CurriculumSource, on_delete=models.PROTECT)
    locator = models.CharField(max_length=120)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['concept', 'code'], name='unique_concept_outcome')]


class Prerequisite(models.Model):
    before = models.ForeignKey(Concept, on_delete=models.PROTECT, related_name='outgoing_edges')
    after = models.ForeignKey(Concept, on_delete=models.PROTECT, related_name='incoming_edges')
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='verified_edges')
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='proposed_edges')
    status = models.CharField(max_length=16, default='pending', choices=[('pending', 'Pending'), ('verified', 'Verified'), ('rejected', 'Rejected')])
    evidence = models.TextField(blank=True)

    def clean(self):
        if self.before_id and self.after_id and self.before.curriculum_id != self.after.curriculum_id:
            raise ValidationError('Prerequisites must belong to the same curriculum.')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['before', 'after'], name='unique_prerequisite'), models.CheckConstraint(condition=~Q(before=F('after')), name='no_self_prerequisite')]


class ConceptMapping(models.Model):
    source = models.ForeignKey(Concept, on_delete=models.PROTECT, related_name='source_mappings')
    target = models.ForeignKey(Concept, on_delete=models.PROTECT, related_name='target_mappings')
    status = models.CharField(max_length=16, choices=[('pending', 'Pending'), ('verified', 'Verified'), ('rejected', 'Rejected')], default='pending')
    score = models.FloatField(null=True, blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    rationale = models.TextField(blank=True)
    evidence = models.TextField(blank=True)
    relation = models.CharField(max_length=20, default='unknown', choices=[(v, v) for v in ('unknown', 'shared', 'earlier', 'later', 'depth', 'assessment')])
    confidence = models.CharField(max_length=12, default='review', choices=[(v, v) for v in ('low', 'ambiguous', 'review')])
    source_outcome = models.ForeignKey(LearningOutcome, null=True, blank=True, on_delete=models.PROTECT, related_name='outgoing_mappings')
    target_outcome = models.ForeignKey(LearningOutcome, null=True, blank=True, on_delete=models.PROTECT, related_name='incoming_mappings')

    def clean(self):
        if self.source_id and self.target_id and self.source.curriculum_id == self.target.curriculum_id:
            raise ValidationError('Mappings must connect different curricula.')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['source', 'target'], name='unique_mapping'),
                       models.CheckConstraint(condition=Q(source_outcome__isnull=True, target_outcome__isnull=True) |
                           Q(source_outcome__isnull=False, target_outcome__isnull=False), name='mapping_outcome_pair')]


class MappingHistory(models.Model):
    mapping = models.ForeignKey(ConceptMapping, on_delete=models.PROTECT, related_name='history')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)


class MappingCorrection(models.Model):
    transfer = models.ForeignKey('Transfer', on_delete=models.PROTECT)
    mapping = models.ForeignKey(ConceptMapping, on_delete=models.PROTECT)
    target = models.ForeignKey(Concept, on_delete=models.PROTECT)
    reason = models.TextField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, default='pending', choices=[('pending', 'Pending'), ('accepted', 'Accepted'), ('rejected', 'Rejected')])
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='reviewed_corrections')
    created_at = models.DateTimeField(auto_now_add=True)


class TransferCoverageReview(models.Model):
    """Append-only teacher assessment of coverage for one transfer outcome."""
    transfer = models.ForeignKey('Transfer', on_delete=models.PROTECT, related_name='coverage_reviews')
    target = models.ForeignKey(Concept, on_delete=models.PROTECT, related_name='+')
    target_outcome = models.ForeignKey(LearningOutcome, null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    source = models.ForeignKey(Concept, null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    source_outcome = models.ForeignKey(LearningOutcome, null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    mapping = models.ForeignKey(ConceptMapping, null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    classification = models.CharField(max_length=16, choices=[(v, v) for v in
        ('shared', 'missing', 'earlier', 'later', 'uncertain', 'rejected')])
    rationale = models.TextField()
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(classification__in=['shared', 'missing', 'earlier', 'later', 'uncertain', 'rejected']),
                                   name='valid_transfer_coverage_class'),
            models.CheckConstraint(condition=Q(source_outcome__isnull=True) | Q(source__isnull=False),
                                   name='coverage_outcome_has_source'),
            models.CheckConstraint(condition=~Q(classification__in=['shared', 'earlier', 'later']) | Q(source__isnull=False),
                                   name='coverage_match_has_source'),
            models.CheckConstraint(condition=~Q(classification='rejected') | Q(mapping__isnull=False),
                                   name='coverage_rejection_has_mapping'),
        ]


class LearnerProfile(models.Model):
    synthetic_id = models.CharField(max_length=32, unique=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='learners')
    grade = models.PositiveSmallIntegerField(null=True, blank=True)
    language = models.CharField(max_length=2, choices=LANGUAGES, default='en')
    previous = models.ForeignKey(Curriculum, on_delete=models.PROTECT, related_name='previous_learners')
    receiving = models.ForeignKey(Curriculum, on_delete=models.PROTECT, related_name='receiving_learners')

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(grade__gte=5, grade__lte=7), name='learner_grade_range'), models.CheckConstraint(condition=~Q(previous=F('receiving')), name='learner_distinct_curricula')]

    def clean(self):
        if self.receiving_id and self.grade != self.receiving.grade:
            raise ValidationError('Grade must match the receiving curriculum.')
        for user_id, expected in [(self.teacher_id, Profile.Role.TEACHER), (self.user_id, Profile.Role.STUDENT)]:
            if user_id and not Profile.objects.filter(user_id=user_id, role=expected).exists():
                raise ValidationError('Learner and teacher must have the corresponding roles.')


class Transfer(models.Model):
    class Journey(models.TextChoices):
        UNSPECIFIED = 'unspecified', 'Unspecified'
        PROGRESSION = 'progression', 'Class progression'
        SAME_CLASS = 'same_class', 'Same-class transfer'
        COMBINED = 'combined', 'Promotion and relocation'

    journey = models.CharField(max_length=16, choices=Journey.choices, default=Journey.UNSPECIFIED)
    journey_note = models.CharField(max_length=500, blank=True)
    learner = models.ForeignKey(LearnerProfile, on_delete=models.PROTECT, related_name='transfers')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['learner'], name='unique_learner_transfer')]

    def clean(self):
        if self.learner_id and self.created_by_id and self.learner.teacher_id != self.created_by_id:
            raise ValidationError('Only the assigned teacher may create the transfer.')


class Assessment(models.Model):
    transfer = models.ForeignKey(Transfer, on_delete=models.PROTECT, related_name='assessments')
    created_at = models.DateTimeField(auto_now_add=True)


class Question(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.PROTECT, related_name='questions')
    concept = models.ForeignKey(Concept, on_delete=models.PROTECT)
    prompt_en = models.CharField(max_length=240)
    prompt_ta = models.CharField(max_length=240)
    answer = models.CharField(max_length=80)

    def clean(self):
        if self.assessment_id and self.concept_id and self.concept.curriculum_id != self.assessment.transfer.learner.receiving_id:
            raise ValidationError('Question concept must belong to the receiving curriculum.')


class AssessmentResult(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.PROTECT, related_name='results')
    created_at = models.DateTimeField(auto_now_add=True)
    submission_key = models.UUIDField(null=True, blank=True, unique=True)


class Response(models.Model):
    result = models.ForeignKey(AssessmentResult, on_delete=models.PROTECT, related_name='responses')
    question = models.ForeignKey(Question, on_delete=models.PROTECT)
    answer = models.CharField(max_length=80)
    correct = models.BooleanField()
    language_confusion = models.BooleanField(default=False)

    def clean(self):
        if self.result_id and self.question_id and self.result.assessment_id != self.question.assessment_id:
            raise ValidationError('Response question must belong to the result assessment.')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['result', 'question'], name='unique_response')]


class BridgePlan(models.Model):
    transfer = models.ForeignKey(Transfer, on_delete=models.PROTECT, related_name='plans')
    version = models.PositiveIntegerField()
    source_result = models.ForeignKey(AssessmentResult, null=True, blank=True, on_delete=models.PROTECT)
    review_context_hash = models.CharField(max_length=64, blank=True)
    review_note = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=16, default='draft', choices=[('draft', 'Draft'), ('approved', 'Approved'), ('rejected', 'Rejected')])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['transfer', 'version'], name='unique_plan_version'), models.CheckConstraint(condition=Q(version__gte=1), name='positive_plan_version')]

    def clean(self):
        if self.source_result_id and self.transfer_id and self.source_result.assessment.transfer_id != self.transfer_id:
            raise ValidationError('Plan evidence must belong to the transfer.')


class PlanItem(models.Model):
    plan = models.ForeignKey(BridgePlan, on_delete=models.PROTECT, related_name='items')
    concept = models.ForeignKey(Concept, on_delete=models.PROTECT)
    position = models.PositiveIntegerField()
    reason = models.TextField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['plan', 'position'], name='unique_plan_position'), models.UniqueConstraint(fields=['plan', 'concept'], name='unique_plan_concept')]

    def clean(self):
        if self.plan_id and self.concept_id and self.concept.curriculum_id != self.plan.transfer.learner.receiving_id:
            raise ValidationError('Plan item must belong to the receiving curriculum.')


class ReviewDecision(models.Model):
    plan = models.ForeignKey(BridgePlan, on_delete=models.PROTECT, related_name='decisions')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    decision = models.CharField(max_length=16)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['plan'], name='one_decision_per_plan'),
            models.CheckConstraint(condition=Q(decision__in=['approved', 'rejected']), name='valid_plan_decision'),
        ]


class AuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=64)
    object_ref = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

from .catalog_models import CatalogueEntry, CatalogueOutcome, CatalogueComparisonReview, CatalogueAbsenceReview, CataloguePairConfirmation, CatalogueOutcomeReview, CatalogueCuratorSuggestion, CatalogueTeachingReference  # Django model discovery

from .india_models import IndiaJurisdiction, IndiaAuthority, IndiaBoardListing, IndiaSourceScope  # Django model discovery

from .resource_models import LearningResource, ResourceSubject, ResourceSourceEvidence, ResourceReviewEvent, DriveFileMetadata


class InterdisciplinaryNote(models.Model):
    transfer = models.ForeignKey(Transfer, on_delete=models.PROTECT, related_name='interdisciplinary_notes')
    source = models.ForeignKey(Concept, on_delete=models.PROTECT, related_name='+')
    target = models.ForeignKey(Concept, on_delete=models.PROTECT, related_name='+')
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    rationale = models.CharField(max_length=1000)
    status = models.CharField(max_length=12, default='pending', choices=[('pending','Pending'),('accepted','Accepted'),('rejected','Rejected')])
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['transfer','source','target'], name='unique_interdisciplinary_note')]

class DriveBatchInventory(models.Model):
    root = models.CharField(max_length=128)
    manifest = models.JSONField()
    manifest_digest = models.CharField(max_length=64, unique=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True)


class DriveBatchCheckpoint(models.Model):
    inventory = models.ForeignKey(DriveBatchInventory, on_delete=models.PROTECT, related_name='checkpoints')
    scope = models.CharField(max_length=128)
    metadata_digest = models.CharField(max_length=64)
    file_ids = models.JSONField(default=list)
    ids_digest = models.CharField(max_length=64)
    committed = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['inventory','scope'], name='unique_drive_batch_scope')]
