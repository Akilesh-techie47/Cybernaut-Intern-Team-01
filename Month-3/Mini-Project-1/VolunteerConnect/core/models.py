from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Organization(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        PENDING = "pending", "Pending Review"

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("core:org_detail", args=[self.slug])


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        ORGANIZER = "organizer", "Organizer"
        ZONE_LEAD = "zone_lead", "Zone Lead"
        VOLUNTEER = "volunteer", "Volunteer"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PENDING = "pending", "Pending"
        SUSPENDED = "suspended", "Suspended"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VOLUNTEER)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "organization"],
                name="uniq_user_organization",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "role", "status"]),
            models.Index(fields=["user", "status"]),
        ]

    def __str__(self):
        return f"{self.user.username} @ {self.organization.name} ({self.get_role_display()})"

    @property
    def is_coordinator(self):
        return self.role in {
            self.Role.OWNER,
            self.Role.ADMIN,
            self.Role.ORGANIZER,
            self.Role.ZONE_LEAD,
        }

    @property
    def can_manage_organization(self):
        return self.role in {self.Role.OWNER, self.Role.ADMIN}

    @property
    def can_manage_events(self):
        return self.role in {self.Role.OWNER, self.Role.ADMIN, self.Role.ORGANIZER}

    @property
    def can_manage_zones(self):
        return self.role in {self.Role.OWNER, self.Role.ADMIN, self.Role.ORGANIZER, self.Role.ZONE_LEAD}


class Zone(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="zones",
    )
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    lead = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="led_zones",
        help_text="Zone lead (must have zone_lead role in this organization).",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["organization", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="uniq_zone_name_per_organization",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "is_active"]),
        ]

    def __str__(self):
        return f"{self.organization.name} / {self.name}"

    def clean(self):
        super().clean()
        if self.lead_id:
            # Verify lead has zone_lead role in this organization
            from .permissions import get_user_membership_in_org
            membership = get_user_membership_in_org(self.lead, self.organization)
            if not membership or membership.role != Membership.Role.ZONE_LEAD:
                raise ValidationError({"lead": "Zone lead must have zone_lead role in this organization."})

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("core:zone_list", args=[self.organization.slug])


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        CANCELLED = "cancelled", "Cancelled"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="events",
    )
    zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name="events")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    # Public events are discoverable by anyone; private events only by members
    is_public = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at", "title"]
        indexes = [
            models.Index(fields=["organization", "status", "starts_at"]),
            models.Index(fields=["zone", "starts_at"]),
            models.Index(fields=["is_public", "starts_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="event_end_after_start",
            ),
        ]

    def clean(self):
        super().clean()
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "Event end must be after its start."})
        if self.zone_id and self.organization_id and self.zone.organization_id != self.organization_id:
            raise ValidationError({"zone": "Event's zone must belong to the same organization."})

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("core:org_event_edit", args=[self.organization.slug, self.pk])


class Shift(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"

    event = models.ForeignKey(Event, on_delete=models.PROTECT, related_name="shifts")
    zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name="shifts")
    title = models.CharField(max_length=200)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(0)],
        help_text="Only approved signups count against capacity.",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    # Write-first lock counter. It is incremented before counting seats so SQLite
    # serialises writers; select_for_update() is a no-op on SQLite.
    lock_version = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at", "title"]
        indexes = [
            models.Index(fields=["event", "status", "starts_at"]),
            models.Index(fields=["zone", "starts_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="shift_end_after_start",
            ),
            models.CheckConstraint(
                condition=models.Q(capacity__gte=0),
                name="shift_capacity_non_negative",
            ),
        ]

    def clean(self):
        super().clean()
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "Shift end must be after its start."})
        if self.event_id and self.zone_id and self.event.zone_id != self.zone_id:
            raise ValidationError({"zone": "A shift's zone must match its event's zone."})

    def __str__(self):
        return f"{self.title} ({self.starts_at:%Y-%m-%d %H:%M})"

    @property
    def organization(self):
        return self.event.organization

    @property
    def organization_id(self):
        return self.event.organization_id if self.event_id else None

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("core:shift_detail", args=[self.pk])


class Profile(models.Model):
    """Platform-level profile. Organization-specific roles are in Membership."""
    class Role(models.TextChoices):
        VOLUNTEER = "volunteer", "Volunteer"
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        ORGANIZER = "organizer", "Organizer"
        ZONE_LEAD = "zone_lead", "Zone Lead"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    zone = models.ForeignKey(
        Zone,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="volunteers",
        help_text="Zone assigned to this volunteer (for zone leads).",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.VOLUNTEER,
    )
    approved = models.BooleanField(
        default=True,
        help_text="Unapproved volunteers cannot sign up for shifts.",
    )
    phone = models.CharField(
        max_length=30,
        blank=True,
        help_text="Optional synthetic demo value only.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__username"]

    def __str__(self):
        return f"{self.user.username}"

    @property
    def is_platform_admin(self):
        return self.user.is_superuser

    @property
    def is_coordinator(self):
        from .permissions import is_coordinator
        return is_coordinator(self.user)

    @property
    def can_manage_all_zones(self):
        from .permissions import can_manage_all_zones
        return can_manage_all_zones(self.user)

    def get_membership(self, organization):
        """Get active membership in an organization."""
        return self.user.memberships.filter(
            organization=organization,
            status=Membership.Status.ACTIVE,
        ).first()

    def get_active_memberships(self):
        return self.user.memberships.filter(status=Membership.Status.ACTIVE).select_related("organization")

    def get_organizations(self):
        """Get all organizations where user has active membership."""
        return Organization.objects.filter(
            memberships__user=self.user,
            memberships__status=Membership.Status.ACTIVE,
        ).distinct()

    def clean(self):
        super().clean()
        if self.role == Profile.Role.ZONE_LEAD and self.zone is None:
            raise ValidationError({"zone": "Zone leads must be assigned to a zone."})


class Signup(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"
        NEEDS_REASSIGNMENT = "needs_reassignment", "Needs reassignment"

    ACTIVE_STATUSES = (Status.PENDING, Status.APPROVED, Status.NEEDS_REASSIGNMENT)
    SEAT_STATUSES = (Status.APPROVED,)
    OVERLAP_STATUSES = (Status.PENDING, Status.APPROVED)

    volunteer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="signups",
    )
    shift = models.ForeignKey(Shift, on_delete=models.CASCADE, related_name="signups")
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.PENDING,
    )
    request_token = models.CharField(max_length=64, blank=True, default="")
    reason = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    needs_reassignment_at = models.DateTimeField(null=True, blank=True)
    capacity_change_ref = models.CharField(max_length=64, blank=True, default="")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="decided_signups",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["shift", "status"]),
            models.Index(fields=["volunteer", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["volunteer", "shift"],
                condition=models.Q(
                    status__in=["pending", "approved", "needs_reassignment"]
                ),
                name="uniq_active_signup_per_volunteer_shift",
            ),
            models.UniqueConstraint(
                fields=["volunteer", "request_token"],
                condition=~models.Q(request_token=""),
                name="uniq_request_token_per_volunteer",
            ),
        ]

    def __str__(self):
        return f"{self.volunteer.username} -> {self.shift.title} ({self.status})"

    @property
    def organization(self):
        return self.shift.organization


class Attendance(models.Model):
    signup = models.OneToOneField(
        Signup,
        on_delete=models.CASCADE,
        related_name="attendance",
    )
    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_out_at = models.DateTimeField(null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="recorded_attendances",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(checked_out_at__isnull=True)
                    | models.Q(
                        checked_in_at__isnull=False,
                        checked_out_at__gte=models.F("checked_in_at"),
                    )
                ),
                name="attendance_checkout_after_checkin",
            ),
        ]

    def __str__(self):
        return f"Attendance for {self.signup}"


class Announcement(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="announcements",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="announcements",
    )
    zone = models.ForeignKey(
        Zone,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="announcements",
    )
    event = models.ForeignKey(
        Event,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="announcements",
    )
    title = models.CharField(max_length=200)
    body = models.TextField()
    is_public = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["organization", "is_public", "created_at"]),
            models.Index(fields=["zone", "created_at"]),
        ]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.zone_id and self.organization_id and self.zone.organization_id != self.organization_id:
            raise ValidationError({"zone": "Announcement's zone must belong to the same organization."})
        if self.event_id and self.organization_id and self.event.organization_id != self.organization_id:
            raise ValidationError({"event": "Announcement's event must belong to the same organization."})
        if self.event_id and self.zone_id and self.event.zone_id != self.zone_id:
            raise ValidationError({"zone": "Announcement's zone must match its event's zone."})


class AuditLog(models.Model):
    class Result(models.TextChoices):
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100)
    target_type = models.CharField(max_length=50)
    target_id = models.CharField(max_length=64)
    old_state = models.JSONField(null=True, blank=True)
    new_state = models.JSONField(null=True, blank=True)
    result = models.CharField(
        max_length=20,
        choices=Result.choices,
        default=Result.ACCEPTED,
    )
    reason = models.TextField(blank=True)
    request_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["organization", "target_type", "target_id"]),
            models.Index(fields=["organization", "result", "created_at"]),
            models.Index(fields=["actor", "created_at"]),
        ]

    def __str__(self):
        org = f"[{self.organization.name}] " if self.organization else ""
        return f"{self.created_at:%Y-%m-%d %H:%M:%S} {org}{self.action} {self.target_type}:{self.target_id} ({self.result})"
