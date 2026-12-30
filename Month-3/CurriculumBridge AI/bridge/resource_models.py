from django.conf import settings
from django.db import models

class ResourceSubject(models.Model):
    code = models.SlugField(max_length=40, primary_key=True)
    label = models.CharField(max_length=80)


class LearningResource(models.Model):
    class Kind(models.TextChoices):
        SYLLABUS = 'syllabus'
        TEXTBOOK = 'textbook'
        STUDY = 'study'
        PAPER = 'paper'
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    programme = models.CharField(max_length=100, blank=True)
    board = models.CharField(max_length=100)
    jurisdiction = models.CharField(max_length=100)
    grade = models.CharField(max_length=40)
    subject = models.CharField(max_length=80)
    subjects = models.ManyToManyField(ResourceSubject, related_name="resources", blank=True)
    subject_id = models.CharField(max_length=40, db_index=True, default="")
    edition = models.CharField(max_length=80)
    language = models.CharField(max_length=12)
    summary = models.TextField(max_length=1000)
    source_url = models.URLField(max_length=500, blank=True)
    rights_basis = models.CharField(max_length=16, choices=[('original','Original'),('permission','Permission'),('link','Link only')])
    rights_reference = models.CharField(max_length=500)
    medium = models.CharField(max_length=80, default='en')
    term = models.CharField(max_length=40, blank=True)
    publisher = models.CharField(max_length=150, blank=True)
    checked_on = models.DateField(null=True, blank=True)
    source_access = models.CharField(max_length=16, default='original', choices=[('directory','Publisher directory'),('original','Original content'),('licensed','Licensed content'),('reference','Private directory reference'),('drive','Private Drive metadata')])
    visibility = models.CharField(max_length=12, default='private', choices=[('private','Coordinator only'),('public','Reviewed library')])
    storage_key = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=16, default='pending', choices=[('pending','Pending'),('approved','Approved'),('rejected','Rejected')])
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='submitted_resources')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='reviewed_resources')
    review_note = models.CharField(max_length=500, blank=True)
    class Meta:
        indexes = [models.Index(fields=['status','visibility','subject_id'], name='resource_visibility_subject')]
        constraints = [models.UniqueConstraint(fields=['title','board','grade','subject','edition','language'], condition=~models.Q(source_access='drive'), name='unique_resource_scope')]


class ResourceSourceEvidence(models.Model):
    resource = models.OneToOneField(LearningResource, on_delete=models.PROTECT, related_name='source_evidence')
    source_id = models.SlugField(max_length=100, unique=True)
    private_url = models.URLField(max_length=700)
    source_note = models.TextField(max_length=1500)
    supplied_check_date = models.DateField()
    provenance = models.CharField(max_length=160, default='Owner-supplied research; independent review pending')
    permission_note = models.CharField(max_length=500, blank=True)


class ResourceReviewEvent(models.Model):
    resource = models.ForeignKey(LearningResource, on_delete=models.PROTECT, related_name='review_events')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    before = models.JSONField()
    after = models.JSONField()
    note = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)


class DriveFileMetadata(models.Model):
    resource = models.OneToOneField(LearningResource, on_delete=models.PROTECT, related_name='drive_metadata')
    file_id = models.CharField(max_length=128, unique=True)
    folder_id = models.CharField(max_length=128)
    mime_type = models.CharField(max_length=120)
    modified_at = models.DateTimeField()
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    md5 = models.CharField(max_length=32, blank=True)
    private_path = models.CharField(max_length=1000)
    suggestions = models.JSONField(default=dict)
    classified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    classified_at = models.DateTimeField(null=True)
    viewer_permission_ref = models.CharField(max_length=500, blank=True)
    in_scope = models.BooleanField(default=True)
    viewer_allowed = models.BooleanField(default=False)

    @property
    def viewer_url(self):
        import re
        if self.in_scope and self.viewer_allowed and re.fullmatch(r'[A-Za-z0-9_-]{10,128}', self.file_id):
            return 'https://drive.google.com/file/d/' + self.file_id + '/view'
        return ''
