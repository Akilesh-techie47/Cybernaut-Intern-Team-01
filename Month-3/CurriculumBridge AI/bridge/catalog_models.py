"""Source-backed catalogue metadata, separate from operational curricula."""
from urllib.parse import urlsplit
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

# Exact host allowlist. Extending it requires checking the issuing authority.
CATALOGUE_HOSTS = {
    'Department for Education': {'www.gov.uk'},
    'British Columbia Ministry of Education': {'curriculum.gov.bc.ca'},
    'NSW Education Standards Authority': {'curriculum.nsw.edu.au'},
    'Australian Department of Education': {'www.education.gov.au'},
    'NCERT': {'www.ncert.nic.in', 'ncert.nic.in'},
    'Cambridge International': {'www.cambridgeinternational.org'},
    'International Baccalaureate': {'ibo.org', 'www.ibo.org'},
    'CBSE': {'cbseacademic.nic.in'},
    'CISCE': {'www.cisce.org', 'cisce.org'},
}
CAPABILITIES = ('outcomes', 'topics', 'assessment', 'prerequisites', 'bilingual')
AVAILABILITY = ('available', 'not_found', 'unknown')


def validate_catalogue_url(authority, value):
    try:
        url = urlsplit(value)
        if (url.scheme != 'https' or url.hostname not in CATALOGUE_HOSTS.get(authority, set())
                or url.username or url.password or url.port or url.fragment):
            raise ValueError
    except (ValueError, TypeError):
        raise ValidationError('Use an official HTTPS source for the selected authority.')


class CatalogueEntry(models.Model):
    class Kind(models.TextChoices):
        NATIONAL = 'national', 'National framework'
        REGIONAL = 'regional', 'State or provincial curriculum'
        EXAM = 'exam', 'Examination board'
        INTERNATIONAL = 'international', 'International programme'

    class Review(models.TextChoices):
        PENDING = 'pending', 'Pending review'
        REVIEWED = 'reviewed', 'Coordinator reviewed'
        REJECTED = 'rejected', 'Rejected'

    key = models.CharField(max_length=64, unique=True, editable=False)
    scope_digest = models.CharField(max_length=64, db_index=True, editable=False, default='')
    revision = models.PositiveIntegerField(default=1)
    is_current = models.BooleanField(default=True)
    supersedes = models.OneToOneField('self', null=True, blank=True, on_delete=models.PROTECT,
                                      related_name='successor')
    content_scope = models.CharField(max_length=16, default='metadata_only', choices=[
        ('metadata_only', 'Metadata only'), ('partial', 'Partial annotations'),
        ('reviewed_scope', 'Declared bounded scope')])
    scope_evidence = models.CharField(max_length=500, blank=True)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    country = models.CharField(max_length=100, blank=True)
    region = models.CharField(max_length=100, blank=True)
    authority = models.CharField(max_length=120)
    programme = models.CharField(max_length=120)
    subject = models.CharField(max_length=80)
    local_stage = models.CharField(max_length=80)
    stage_system = models.CharField(max_length=16, default='unknown', choices=[
        ('grade', 'Grade or class'), ('year', 'Year'), ('key_stage', 'Key stage'),
        ('stage', 'Stage'), ('programme_year', 'Programme year'), ('unknown', 'Unknown')])
    stage_start = models.PositiveSmallIntegerField(null=True, blank=True)
    stage_end = models.PositiveSmallIntegerField(null=True, blank=True)
    language = models.CharField(max_length=20)
    edition = models.CharField(max_length=80)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    source_url = models.URLField(max_length=500)
    source_locator = models.CharField(max_length=240)
    checked_on = models.DateField()
    summary = models.TextField(max_length=1500)
    reuse_notes = models.TextField(max_length=1000)
    availability = models.JSONField(default=dict)
    unresolved = models.TextField(max_length=1500, blank=True)
    review_status = models.CharField(max_length=16, choices=Review.choices, default=Review.PENDING)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='catalogue_entries')
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        validate_catalogue_url(self.authority, self.source_url)
        if self.kind != self.Kind.INTERNATIONAL and not self.country.strip():
            raise ValidationError('Country is required for jurisdiction-based entries.')
        if self.kind == self.Kind.REGIONAL and not self.region.strip():
            raise ValidationError('State or province is required for regional entries.')
        if self.kind == self.Kind.INTERNATIONAL and (self.country or self.region):
            raise ValidationError('International programmes must not imply a country or region.')
        if self.stage_system == 'unknown':
            if self.stage_start is not None or self.stage_end is not None or not self.unresolved.strip():
                raise ValidationError('Unknown stage scope requires unresolved questions and no numeric range.')
        elif (self.stage_start is None or self.stage_end is None
              or not 0 <= self.stage_start <= self.stage_end <= 20):
            raise ValidationError('Provide a valid local stage range.')
        if self.content_scope == 'reviewed_scope' and not self.scope_evidence.strip():
            raise ValidationError('A bounded scope requires source evidence.')
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValidationError('Effective dates are reversed.')
        if self.checked_on and self.checked_on > timezone.localdate():
            raise ValidationError('Source check date cannot be in the future.')
        if (not isinstance(self.availability, dict) or set(self.availability) != set(CAPABILITIES)
                or any(v not in AVAILABILITY for v in self.availability.values())):
            raise ValidationError('Specify availability for every capability.')
        if self.review_status == self.Review.REVIEWED and not (self.reviewer_id and self.reviewed_at and self.review_note):
            raise ValidationError('Reviewed entries require reviewer, date and note.')

    @property
    def outdated(self):
        return bool(self.effective_to and self.effective_to < timezone.localdate())

    @property
    def stale(self):
        return bool(self.checked_on and self.checked_on < timezone.localdate() - timedelta(days=365))

    @property
    def not_yet_effective(self):
        return bool(self.effective_from and self.effective_from > timezone.localdate())

    @property
    def usable_for_review(self):
        return self.is_current and self.review_status == 'reviewed' and not (
            self.outdated or self.stale or self.not_yet_effective)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['scope_digest'], condition=models.Q(is_current=True),
                                    name='unique_current_catalogue_scope'),
            models.CheckConstraint(condition=(
                models.Q(stage_system='unknown', stage_start__isnull=True, stage_end__isnull=True) |
                (models.Q(stage_system__in=['grade', 'year', 'key_stage', 'stage', 'programme_year'],
                          stage_start__isnull=False, stage_end__isnull=False,
                          stage_start__lte=models.F('stage_end'), stage_end__lte=20))),
                name='catalogue_valid_stage_scope'),
            models.CheckConstraint(condition=models.Q(effective_from__isnull=True) |
                models.Q(effective_to__isnull=True) | models.Q(effective_from__lte=models.F('effective_to')),
                name='catalogue_valid_dates'),
            models.CheckConstraint(condition=~models.Q(review_status='reviewed') |
                (models.Q(reviewer__isnull=False) & models.Q(reviewed_at__isnull=False) & ~models.Q(review_note='')),
                name='catalogue_review_evidence'),
        ]


class CatalogueOutcome(models.Model):
    """Original annotation of a source location, never a copied syllabus passage."""
    entry = models.ForeignKey(CatalogueEntry, on_delete=models.PROTECT, related_name='outcomes')
    code = models.CharField(max_length=40)
    language = models.CharField(max_length=20)
    summary = models.CharField(max_length=300)
    locator = models.CharField(max_length=240)
    strand = models.CharField(max_length=100, blank=True)
    sequence = models.PositiveSmallIntegerField(null=True, blank=True)
    sequence_evidence = models.CharField(max_length=240, blank=True)

    @property
    def review_state(self):
        review = getattr(self, 'annotation_review', None)
        return review.decision if review else 'pending'

    class Meta:
        constraints = [models.UniqueConstraint(fields=['entry', 'code'], name='unique_catalogue_outcome')]


class CatalogueComparisonReview(models.Model):
    """Human judgement of two specific annotations, never a learner mapping."""
    left = models.ForeignKey(CatalogueOutcome, on_delete=models.PROTECT, related_name='left_reviews')
    right = models.ForeignKey(CatalogueOutcome, on_delete=models.PROTECT, related_name='right_reviews')
    decision = models.CharField(max_length=12, choices=[('verified', 'Verified'), ('rejected', 'Rejected')])
    relation = models.CharField(max_length=16, default='unclassified', choices=[
        ('unclassified', 'Unclassified'), ('shared', 'Shared')])
    note = models.CharField(max_length=500)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['left', 'right'], name='unique_catalogue_pair_review'),
            models.CheckConstraint(condition=models.Q(left_id__lt=models.F('right_id')), name='ordered_catalogue_pair'),
            models.CheckConstraint(condition=models.Q(decision__in=['verified', 'rejected']), name='valid_catalogue_pair_decision'),
        ]


class CatalogueAbsenceReview(models.Model):
    outcome = models.ForeignKey(CatalogueOutcome, on_delete=models.PROTECT, related_name='absence_reviews')
    target = models.ForeignKey(CatalogueEntry, on_delete=models.PROTECT, related_name='absence_reviews')
    target_locator = models.CharField(max_length=240)
    note = models.CharField(max_length=500)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['outcome', 'target'], name='unique_catalogue_absence')]



class CataloguePairConfirmation(models.Model):
    """Explicit shared-scope confirmation for a legacy unclassified review."""
    review = models.OneToOneField(CatalogueComparisonReview, on_delete=models.PROTECT, related_name='confirmation')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    note = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)



class CatalogueOutcomeReview(models.Model):
    outcome = models.OneToOneField(CatalogueOutcome, on_delete=models.PROTECT, related_name='annotation_review')
    decision = models.CharField(max_length=12, choices=[('reviewed', 'Reviewed'), ('rejected', 'Rejected')])
    note = models.CharField(max_length=500)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class CatalogueCuratorSuggestion(models.Model):
    left = models.ForeignKey(CatalogueOutcome, on_delete=models.PROTECT, related_name='left_suggestions')
    right = models.ForeignKey(CatalogueOutcome, on_delete=models.PROTECT, related_name='right_suggestions')
    rationale = models.CharField(max_length=500)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['left', 'right'], name='unique_curator_suggestion'),
            models.CheckConstraint(condition=models.Q(left_id__lt=models.F('right_id')), name='ordered_curator_suggestion'),
        ]

class CatalogueTeachingReference(models.Model):
    """Illustrative reference to a synthetic outcome, never a curriculum mapping."""
    outcome = models.ForeignKey('bridge.LearningOutcome', on_delete=models.PROTECT, related_name='catalogue_references')
    annotation = models.ForeignKey(CatalogueOutcome, on_delete=models.PROTECT, related_name='teaching_references')
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    rationale = models.CharField(max_length=500)
    status = models.CharField(max_length=12, default='pending', choices=[
        ('pending', 'Pending'), ('reviewed', 'Reviewed'), ('rejected', 'Rejected')])
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['outcome', 'annotation'], name='unique_teaching_reference'),
            models.CheckConstraint(condition=models.Q(status='pending') |
                models.Q(status__in=['reviewed', 'rejected'], reviewer__isnull=False, reviewed_at__isnull=False),
                name='reference_review_evidence'),
        ]