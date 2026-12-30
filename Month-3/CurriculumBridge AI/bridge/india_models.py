from django.conf import settings
from django.db import models


class IndiaJurisdiction(models.Model):
    code = models.CharField(max_length=2, primary_key=True)
    name = models.CharField(max_length=100, unique=True)
    kind = models.CharField(max_length=10, choices=[('state', 'State'), ('territory', 'Union territory')])
    source_url = models.URLField(max_length=500)


class IndiaAuthority(models.Model):
    name = models.CharField(max_length=160, unique=True)
    kind = models.CharField(max_length=12, choices=[
        ('board', 'Board'), ('resource', 'Resource body'), ('exam', 'Examination')])
    level = models.CharField(max_length=10, choices=[('regional', 'Regional'), ('national', 'National')])
    website = models.URLField(max_length=500, blank=True)
    evidence_url = models.URLField(max_length=500)
    evidence_note = models.CharField(max_length=500)


class IndiaBoardListing(models.Model):
    jurisdiction = models.ForeignKey(IndiaJurisdiction, on_delete=models.PROTECT, related_name='listings')
    authority = models.ForeignKey(IndiaAuthority, on_delete=models.PROTECT, related_name='listings')
    source_url = models.URLField(max_length=500)
    status = models.CharField(max_length=20, default='directory_listed',
                              choices=[('directory_listed', 'Directory listed')])

    class Meta:
        constraints = [models.UniqueConstraint(fields=['jurisdiction', 'authority'], name='unique_india_listing')]


class IndiaSourceScope(models.Model):
    """A source lead is separate from a reviewed curriculum or school affiliation."""
    authority = models.ForeignKey(IndiaAuthority, on_delete=models.PROTECT)
    jurisdiction = models.ForeignKey(IndiaJurisdiction, null=True, blank=True, on_delete=models.PROTECT)
    subject = models.CharField(max_length=80)
    programme = models.CharField(max_length=120, blank=True)
    academic_year = models.CharField(max_length=24, blank=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    stage_system = models.CharField(max_length=16, default='unknown', choices=[
        ('grade', 'Grade or class'), ('year', 'Year'), ('stage', 'Stage'), ('unknown', 'Unknown')])
    stage_start = models.PositiveSmallIntegerField(null=True, blank=True)
    stage_end = models.PositiveSmallIntegerField(null=True, blank=True)
    local_stage = models.CharField(max_length=80)
    language = models.CharField(max_length=12)
    edition = models.CharField(max_length=80)
    source_url = models.URLField(max_length=500)
    source_kind = models.CharField(max_length=16, choices=[('landing', 'Landing page'), ('document', 'Document')])
    checked_on = models.DateField()
    review_status = models.CharField(max_length=16, default='pending')
    notes = models.CharField(max_length=500)
    catalogue_entry = models.ForeignKey('bridge.CatalogueEntry', null=True, blank=True,
                                        on_delete=models.PROTECT, related_name='india_scopes')

    def clean(self):
        from urllib.parse import urlsplit
        from django.core.exceptions import ValidationError
        from .languages import LANGUAGE_CODES
        try:
            url = urlsplit(self.source_url)
            valid_url = url.scheme == 'https' and url.hostname and not (url.username or url.password or url.port)
        except ValueError:
            valid_url = False
        if not valid_url:
            raise ValidationError({'source_url': 'Use an official HTTPS source URL.'})
        if self.language not in LANGUAGE_CODES | {'und'}:
            raise ValidationError({'language': 'Choose a supported language or und for unknown.'})
        if not all((self.programme.strip(), self.subject.strip(), self.local_stage.strip(), self.edition.strip())):
            raise ValidationError('Programme, subject, local stage and edition are required. Use Unknown where necessary.')
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValidationError('Effective dates must be in order.')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['authority', 'source_url', 'local_stage', 'language'],
                                    name='unique_india_source_scope'),
            models.CheckConstraint(condition=models.Q(stage_system='unknown', stage_start__isnull=True, stage_end__isnull=True) |
                models.Q(stage_system__in=['grade', 'year', 'stage'], stage_start__isnull=False,
                         stage_end__isnull=False, stage_start__gte=1, stage_end__lte=20,
                         stage_start__lte=models.F('stage_end')), name='india_scope_stage_range'),
            models.CheckConstraint(condition=models.Q(effective_from__isnull=True) |
                models.Q(effective_to__isnull=True) | models.Q(effective_from__lte=models.F('effective_to')),
                name='india_scope_effective_range')]


class IndiaScopeReview(models.Model):
    scope = models.OneToOneField(IndiaSourceScope, on_delete=models.PROTECT, related_name='review')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    decision = models.CharField(max_length=12, choices=[('reviewed', 'Reviewed'), ('rejected', 'Rejected')])
    note = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)


class IndiaBoardReference(models.Model):
    """A scoped government reference to a board option, not a universal affiliation."""
    jurisdiction = models.ForeignKey(IndiaJurisdiction, on_delete=models.PROTECT, related_name='board_references')
    authority = models.ForeignKey(IndiaAuthority, on_delete=models.PROTECT, related_name='board_references')
    source_url = models.URLField(max_length=500)
    source_year = models.CharField(max_length=24, blank=True)
    checked_on = models.DateField()
    scope_note = models.CharField(max_length=500)
    review_status = models.CharField(max_length=16, default='pending')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['jurisdiction', 'authority', 'source_url'],
                                               name='unique_india_board_reference')]
