"""Atomic domain services.

Every state-changing operation lives here. Views must call these functions instead of
mutating signups, shifts or attendance directly.

Concurrency note: SQLite ignores SELECT ... FOR UPDATE. The services therefore perform a
write-first update of Shift.lock_version before counting seats. Combined with
transaction.atomic(), a partial unique constraint and re-validation after the lock, this
serialises competing approvals.
"""

import logging
import time
import uuid
from functools import wraps

from django.conf import settings
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import F
from django.utils import timezone

from .exceptions import (
    AtomicBlockError,
    CapacityError,
    DomainError,
    DomainValidationError,
    DuplicateSignupError,
    IdempotencyConflictError,
    InvalidStateError,
    NotFoundError,
    OverlapError,
    ShiftNotOpenError,
)
from .models import Announcement, Attendance, AuditLog, Membership, Organization, Shift, Signup
from .permissions import (
    can_manage_events,
    can_manage_organization,
    get_organizer_organizations,
    get_profile,
    get_user_membership_in_org,
    get_user_organizations,
    is_platform_admin,
    require_attendance_manager,
    require_org_admin,
    require_org_member,
    require_org_organizer_or_admin,
    require_shift_manager,
    require_volunteer,
)

logger = logging.getLogger("core.services")

MAX_LOCK_RETRIES = 5
LOCK_RETRY_BASE_SECONDS = 0.05


def _ensure_no_outer_atomic():
    """Services own their transactions; an outer atomic would swallow rejections."""
    if connection.in_atomic_block and not getattr(settings, "TESTING", False):
        raise AtomicBlockError(
            "Service calls must not be wrapped in an outer transaction.atomic()."
        )


def _retry_on_locked(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        _ensure_no_outer_atomic()
        for attempt in range(MAX_LOCK_RETRIES):
            try:
                return func(*args, **kwargs)
            except OperationalError as exc:
                message = str(exc).lower()
                if "locked" not in message or attempt == MAX_LOCK_RETRIES - 1:
                    raise
                delay = LOCK_RETRY_BASE_SECONDS * (attempt + 1)
                logger.warning(
                    "SQLite write lock busy in %s; retrying in %.2fs (%d/%d)",
                    func.__name__,
                    delay,
                    attempt + 1,
                    MAX_LOCK_RETRIES,
                )
                time.sleep(delay)
        raise RuntimeError("unreachable")

    return wrapper


def _iso(value):
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _signup_state(signup):
    return {
        "status": signup.status,
        "volunteer_id": signup.volunteer_id,
        "shift_id": signup.shift_id,
        "approved_at": _iso(signup.approved_at),
        "needs_reassignment_at": _iso(signup.needs_reassignment_at),
        "reason": signup.reason,
        "capacity_change_ref": signup.capacity_change_ref,
        "organization_id": signup.organization_id if hasattr(signup, 'organization_id') else (signup.shift.organization_id if signup.shift_id else None),
    }


def _shift_state(shift, approved_count=None):
    state = {
        "capacity": shift.capacity,
        "status": shift.status,
        "zone_id": shift.zone_id,
        "organization_id": shift.organization_id,
    }
    if approved_count is not None:
        state["approved_count"] = approved_count
    return state


def _attendance_state(attendance):
    if attendance is None:
        return None
    return {
        "signup_id": attendance.signup_id,
        "checked_in_at": _iso(attendance.checked_in_at),
        "checked_out_at": _iso(attendance.checked_out_at),
        "recorded_by_id": attendance.recorded_by_id,
    }


def _announcement_state(announcement):
    return {
        "title": announcement.title,
        "zone_id": announcement.zone_id,
        "event_id": announcement.event_id,
        "is_public": announcement.is_public,
        "organization_id": announcement.organization_id,
    }


def _write_audit(
    *,
    actor,
    action,
    target_type,
    target_id,
    old_state=None,
    new_state=None,
    result=AuditLog.Result.ACCEPTED,
    reason="",
    request_id="",
    organization=None,
):
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else "",
        old_state=old_state,
        new_state=new_state,
        result=result,
        reason=reason or "",
        request_id=request_id or "",
        organization=organization,
    )


def _write_rejection(
    *,
    actor,
    action,
    target_type,
    target_id,
    old_state=None,
    reason,
    request_id="",
    organization=None,
):
    """Write a rejection row in autocommit after the state transaction rolled back."""
    try:
        _write_audit(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            old_state=old_state,
            new_state=None,
            result=AuditLog.Result.REJECTED,
            reason=reason,
            request_id=request_id,
            organization=organization,
        )
    except Exception:  # Audit failure must not hide the original domain error.
        logger.exception(
            "Failed to write rejection audit for %s %s:%s",
            action,
            target_type,
            target_id,
        )


def _write_replay_audit(*, actor, signup, request_token):
    try:
        _write_audit(
            actor=actor,
            action="signup.idempotent_replay",
            target_type="Signup",
            target_id=signup.id,
            old_state=_signup_state(signup),
            new_state=_signup_state(signup),
            reason="idempotent_replay",
            request_id=request_token,
            organization=signup.organization,
        )
    except Exception:
        logger.exception("Failed to write idempotent replay audit for signup %s", signup.id)


def _lock_shift(shift_id):
    """Write-first lock. Must run before any capacity/approved count."""
    updated = Shift.objects.filter(pk=shift_id).update(lock_version=F("lock_version") + 1)
    if not updated:
        raise NotFoundError("Shift not found.")
    return Shift.objects.get(pk=shift_id)


def _approved_count(shift_id):
    return Signup.objects.filter(
        shift_id=shift_id,
        status=Signup.Status.APPROVED,
    ).count()


def _has_overlap(volunteer_id, shift, *, exclude_signup_id=None, statuses):
    queryset = Signup.objects.filter(
        volunteer_id=volunteer_id,
        status__in=statuses,
        shift__starts_at__lt=shift.ends_at,
        shift__ends_at__gt=shift.starts_at,
    )
    if exclude_signup_id is not None:
        queryset = queryset.exclude(pk=exclude_signup_id)
    return queryset.exists()


@_retry_on_locked
def signup_for_shift(user, shift_id, request_token):
    """Create a pending request. Pending does not reserve a seat."""
    action = "signup.create"
    target_type = "Shift"
    target_id = str(shift_id)
    request_token = (request_token or "").strip()
    old_state = None
    shift_org = None

    # Authenticate before validation so anonymous callers do not get validation hints.
    get_profile(user)

    try:
        if not request_token:
            raise DomainValidationError("A request token is required.")

        existing = (
            Signup.objects.filter(volunteer=user, request_token=request_token)
            .select_related("shift", "shift__event__organization")
            .first()
        )
        if existing is not None:
            if str(existing.shift_id) != str(shift_id):
                raise IdempotencyConflictError()
            _write_replay_audit(actor=user, signup=existing, request_token=request_token)
            return existing

        with transaction.atomic():
            require_volunteer(user)
            shift = _lock_shift(shift_id)
            shift_org = shift.organization

            if shift.status != Shift.Status.PUBLISHED:
                raise ShiftNotOpenError("That shift is not published.")
            if shift.starts_at <= timezone.now():
                raise ShiftNotOpenError("That shift has already started.")

            if Signup.objects.filter(
                volunteer=user,
                shift=shift,
                status__in=Signup.ACTIVE_STATUSES,
            ).exists():
                raise DuplicateSignupError()

            if _has_overlap(
                user.id,
                shift,
                statuses=Signup.OVERLAP_STATUSES,
            ):
                raise OverlapError()

            # Organisation consistency: volunteers can only sign up for shifts in their own
            # organisation. Raising PermissionDeniedError causes the view to return 403.
            from core.permissions import PermissionDeniedError
            user_orgs = get_user_organizations(user)
            if not user_orgs.filter(pk=shift.event.organization.pk).exists():
                raise PermissionDeniedError(
                    "Volunteers can only sign up for shifts in their own organisation."
                )

            signup = Signup.objects.create(
                volunteer=user,
                shift=shift,
                status=Signup.Status.PENDING,
                request_token=request_token,
            )
            _write_audit(
                actor=user,
                action=action,
                target_type="Signup",
                target_id=signup.id,
                old_state=None,
                new_state=_signup_state(signup),
                request_id=request_token,
                organization=shift_org,
            )
            return signup

    except DomainError as exc:
        _write_rejection(
            actor=user,
            action=action,
            target_type=target_type,
            target_id=target_id,
            old_state=old_state,
            reason=str(exc),
            request_id=request_token,
            organization=shift_org,
        )
        raise
    except IntegrityError as exc:
        # A concurrent request can win the unique constraint after our pre-check.
        if request_token:
            existing = (
                Signup.objects.filter(volunteer=user, request_token=request_token)
                .select_related("shift")
                .first()
            )
            if existing is not None:
                if str(existing.shift_id) == str(shift_id):
                    _write_replay_audit(
                        actor=user,
                        signup=existing,
                        request_token=request_token,
                    )
                    return existing
                _write_rejection(
                    actor=user,
                    action=action,
                    target_type=target_type,
                    target_id=target_id,
                    reason="idempotency_conflict",
                    request_id=request_token,
                )
                raise IdempotencyConflictError() from exc
        _write_rejection(
            actor=user,
            action=action,
            target_type=target_type,
            target_id=target_id,
            reason="duplicate_signup",
            request_id=request_token,
        )
        raise DuplicateSignupError() from exc


@_retry_on_locked
def approve_signup(actor, signup_id):
    action = "signup.approve"
    target_type = "Signup"
    target_id = str(signup_id)
    old_state = None
    shift_org = None

    try:
        with transaction.atomic():
            signup = (
                Signup.objects.select_related("shift", "volunteer")
                .filter(pk=signup_id)
                .first()
            )
            if signup is None:
                raise NotFoundError("Signup not found.")

            shift = _lock_shift(signup.shift_id)
            shift_org = shift.organization
            signup.refresh_from_db()
            old_state = _signup_state(signup)
            require_shift_manager(actor, shift)

            if signup.status != Signup.Status.PENDING:
                raise InvalidStateError("Only pending signups can be approved.")
            if shift.status != Shift.Status.PUBLISHED:
                raise InvalidStateError("That shift is not published.")
            if _approved_count(shift.id) >= shift.capacity:
                raise CapacityError()
            if _has_overlap(
                signup.volunteer_id,
                shift,
                exclude_signup_id=signup.id,
                statuses=(Signup.Status.APPROVED,),
            ):
                raise OverlapError(
                    "That volunteer already has an approved overlapping shift."
                )

            signup.status = Signup.Status.APPROVED
            signup.approved_at = timezone.now()
            signup.decided_by = actor
            signup.reason = ""
            signup.save(
                update_fields=[
                    "status",
                    "approved_at",
                    "decided_by",
                    "reason",
                    "updated_at",
                ]
            )
            _write_audit(
                actor=actor,
                action=action,
                target_type=target_type,
                target_id=signup.id,
                old_state=old_state,
                new_state=_signup_state(signup),
                organization=shift_org,
            )
            return signup

    except DomainError as exc:
        _write_rejection(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            old_state=old_state,
            reason=str(exc),
            organization=shift_org,
        )
        raise


@_retry_on_locked
def reject_signup(actor, signup_id, reason=""):
    action = "signup.reject"
    target_type = "Signup"
    target_id = str(signup_id)
    old_state = None
    shift_org = None

    try:
        with transaction.atomic():
            signup = Signup.objects.select_related("shift").filter(pk=signup_id).first()
            if signup is None:
                raise NotFoundError("Signup not found.")

            shift = _lock_shift(signup.shift_id)
            shift_org = shift.organization
            signup.refresh_from_db()
            old_state = _signup_state(signup)
            require_shift_manager(actor, shift)

            if signup.status != Signup.Status.PENDING:
                raise InvalidStateError("Only pending signups can be rejected.")

            signup.status = Signup.Status.REJECTED
            signup.decided_by = actor
            signup.reason = (reason or "Rejected by coordinator").strip()
            signup.save(
                update_fields=["status", "decided_by", "reason", "updated_at"]
            )
            _write_audit(
                actor=actor,
                action=action,
                target_type=target_type,
                target_id=signup.id,
                old_state=old_state,
                new_state=_signup_state(signup),
                reason=signup.reason,
                organization=shift_org,
            )
            return signup

    except DomainError as exc:
        _write_rejection(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            old_state=old_state,
            reason=str(exc),
            organization=shift_org,
        )
        raise


@_retry_on_locked
def withdraw_signup(actor, signup_id, reason=""):
    action = "signup.withdraw"
    target_type = "Signup"
    target_id = str(signup_id)
    old_state = None
    shift_org = None

    try:
        with transaction.atomic():
            signup = Signup.objects.select_related("shift").filter(pk=signup_id).first()
            if signup is None:
                raise NotFoundError("Signup not found.")

            shift = _lock_shift(signup.shift_id)
            shift_org = shift.organization
            signup.refresh_from_db()
            old_state = _signup_state(signup)

            if getattr(actor, "id", None) != signup.volunteer_id:
                require_shift_manager(actor, shift)

            if signup.status not in {
                Signup.Status.PENDING,
                Signup.Status.APPROVED,
                Signup.Status.NEEDS_REASSIGNMENT,
            }:
                raise InvalidStateError("That signup can no longer be withdrawn.")

            signup.status = Signup.Status.WITHDRAWN
            signup.decided_by = actor
            signup.reason = (reason or "Withdrawn").strip()
            signup.save(
                update_fields=["status", "decided_by", "reason", "updated_at"]
            )
            _write_audit(
                actor=actor,
                action=action,
                target_type=target_type,
                target_id=signup.id,
                old_state=old_state,
                new_state=_signup_state(signup),
                reason=signup.reason,
                organization=shift_org,
            )
            return signup

    except DomainError as exc:
        _write_rejection(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            old_state=old_state,
            reason=str(exc),
            organization=shift_org,
        )
        raise


@_retry_on_locked
def change_capacity(actor, shift_id, new_capacity):
    action = "shift.capacity_change"
    target_type = "Shift"
    target_id = str(shift_id)
    old_state = None
    shift_org = None

    try:
        with transaction.atomic():
            shift = _lock_shift(shift_id)
            shift_org = shift.organization
            require_org_organizer_or_admin(actor, shift_org)
            try:
                new_capacity = int(new_capacity)
            except (TypeError, ValueError) as exc:
                raise DomainValidationError("Capacity must be a whole number.") from exc
            if new_capacity < 0:
                raise DomainValidationError("Capacity cannot be negative.")
            approved_queryset = Signup.objects.filter(
                shift=shift,
                status=Signup.Status.APPROVED,
            ).select_related("volunteer")
            approved_count = approved_queryset.count()
            old_state = _shift_state(shift, approved_count)
            old_capacity = shift.capacity
            capacity_change_ref = uuid.uuid4().hex
            demoted = []

            if approved_count > new_capacity:
                excess = approved_count - new_capacity
                demoted = list(
                    approved_queryset.order_by("-approved_at", "-id")[:excess]
                )
                now = timezone.now()
                for signup in demoted:
                    signup_old_state = _signup_state(signup)
                    signup.status = Signup.Status.NEEDS_REASSIGNMENT
                    signup.needs_reassignment_at = now
                    signup.reason = "capacity_reduced"
                    signup.capacity_change_ref = capacity_change_ref
                    signup.save(
                        update_fields=[
                            "status",
                            "needs_reassignment_at",
                            "reason",
                            "capacity_change_ref",
                            "updated_at",
                        ]
                    )
                    _write_audit(
                        actor=actor,
                        action="signup.needs_reassignment",
                        target_type="Signup",
                        target_id=signup.id,
                        old_state=signup_old_state,
                        new_state=_signup_state(signup),
                        reason="capacity_reduced",
                        request_id=capacity_change_ref,
                        organization=shift_org,
                    )

            shift.capacity = new_capacity
            shift.save(update_fields=["capacity", "updated_at"])

            new_approved_count = _approved_count(shift.id)
            new_state = _shift_state(shift, new_approved_count)
            new_state["demoted_signup_ids"] = [signup.id for signup in demoted]
            new_state["capacity_change_ref"] = capacity_change_ref
            _write_audit(
                actor=actor,
                action=action,
                target_type=target_type,
                target_id=shift.id,
                old_state=old_state,
                new_state=new_state,
                request_id=capacity_change_ref,
                organization=shift_org,
            )

            if demoted:
                body = (
                    f"Capacity for {shift.title} changed from {old_capacity} to "
                    f"{new_capacity}. {len(demoted)} approved signup(s) moved to "
                    "needs reassignment. Affected volunteers should contact the coordinator."
                )
            else:
                body = (
                    f"Capacity for {shift.title} changed from {old_capacity} to "
                    f"{new_capacity}. No signups needed reassignment."
                )
            Announcement.objects.create(
                organization=shift_org,
                author=actor,
                zone=shift.zone,
                event=shift.event,
                title=f"Capacity change: {shift.title}",
                body=body,
                is_public=True,
            )
            return shift

    except DomainError as exc:
        _write_rejection(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            old_state=old_state,
            reason=str(exc),
            organization=shift_org,
        )
        raise


@_retry_on_locked
def promote_signup(actor, signup_id):
    action = "signup.promote"
    target_type = "Signup"
    target_id = str(signup_id)
    old_state = None
    shift_org = None

    try:
        with transaction.atomic():
            signup = (
                Signup.objects.select_related("shift", "volunteer")
                .filter(pk=signup_id)
                .first()
            )
            if signup is None:
                raise NotFoundError("Signup not found.")

            shift = _lock_shift(signup.shift_id)
            shift_org = shift.organization
            signup.refresh_from_db()
            old_state = _signup_state(signup)
            require_shift_manager(actor, shift)

            if signup.status != Signup.Status.NEEDS_REASSIGNMENT:
                raise InvalidStateError(
                    "Only signups that need reassignment can be promoted."
                )
            if shift.status != Shift.Status.PUBLISHED:
                raise InvalidStateError("That shift is not published.")
            if _approved_count(shift.id) >= shift.capacity:
                raise CapacityError()
            if _has_overlap(
                signup.volunteer_id,
                shift,
                exclude_signup_id=signup.id,
                statuses=(Signup.Status.APPROVED,),
            ):
                raise OverlapError(
                    "That volunteer already has an approved overlapping shift."
                )

            signup.status = Signup.Status.APPROVED
            signup.approved_at = timezone.now()
            signup.decided_by = actor
            signup.reason = ""
            signup.save(
                update_fields=[
                    "status",
                    "approved_at",
                    "decided_by",
                    "reason",
                    "updated_at",
                ]
            )
            _write_audit(
                actor=actor,
                action=action,
                target_type=target_type,
                target_id=signup.id,
                old_state=old_state,
                new_state=_signup_state(signup),
                organization=shift_org,
            )
            return signup

    except DomainError as exc:
        _write_rejection(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            old_state=old_state,
            reason=str(exc),
            organization=shift_org,
        )
        raise


@_retry_on_locked
def mark_attendance(actor, signup_id, checked_in_at=None, checked_out_at=None):
    action = "attendance.mark"
    target_type = "Signup"
    target_id = str(signup_id)
    old_state = None
    shift_org = None

    try:
        with transaction.atomic():
            signup = Signup.objects.select_related("shift").filter(pk=signup_id).first()
            if signup is None:
                raise NotFoundError("Signup not found.")

            shift = _lock_shift(signup.shift_id)
            shift_org = shift.organization
            signup.refresh_from_db()
            require_attendance_manager(actor, shift)

            if signup.status != Signup.Status.APPROVED:
                raise InvalidStateError("Attendance can only be marked for approved signups.")

            checked_in_at = checked_in_at or timezone.now()
            if checked_out_at is not None and checked_out_at < checked_in_at:
                raise DomainValidationError("Check-out cannot be before check-in.")

            attendance = Attendance.objects.filter(signup=signup).first()
            old_state = _attendance_state(attendance)
            if attendance is None:
                attendance = Attendance.objects.create(
                    signup=signup,
                    checked_in_at=checked_in_at,
                    checked_out_at=checked_out_at,
                    recorded_by=actor,
                )
            else:
                attendance.checked_in_at = checked_in_at
                attendance.checked_out_at = checked_out_at
                attendance.recorded_by = actor
                attendance.save(
                    update_fields=[
                        "checked_in_at",
                        "checked_out_at",
                        "recorded_by",
                        "updated_at",
                    ]
                )

            _write_audit(
                actor=actor,
                action=action,
                target_type=target_type,
                target_id=signup.id,
                old_state=old_state,
                new_state=_attendance_state(attendance),
                organization=shift_org,
            )
            return attendance

    except DomainError as exc:
        _write_rejection(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            old_state=old_state,
            reason=str(exc),
            organization=shift_org,
        )
        raise


@_retry_on_locked
def post_announcement(actor, title, body, zone=None, event=None, is_public=True, organization=None):
    action = "announcement.create"
    target_type = "Announcement"
    target_id = ""
    resolved_org = organization

    try:
        with transaction.atomic():
            if event is not None:
                resolved_org = event.organization
            elif zone is not None:
                resolved_org = zone.organization
            elif resolved_org is None:
                resolved_org = get_organizer_organizations(actor).first()

            if resolved_org is not None:
                require_org_organizer_or_admin(actor, resolved_org)
            elif is_platform_admin(actor):
                get_profile(actor)
            else:
                raise DomainValidationError("Announcement must be associated with an organisation, event or zone.")

            title = (title or "").strip()
            body = (body or "").strip()
            if not title or not body:
                raise DomainValidationError("Announcement title and body are required.")
            if event is not None and zone is not None and event.zone_id != zone.id:
                raise DomainValidationError("The announcement zone must match its event.")
            if event is not None and zone is None:
                zone = event.zone

            announcement = Announcement.objects.create(
                organization=resolved_org,
                author=actor,
                zone=zone,
                event=event,
                title=title,
                body=body,
                is_public=bool(is_public),
            )
            _write_audit(
                actor=actor,
                action=action,
                target_type=target_type,
                target_id=announcement.id,
                old_state=None,
                new_state=_announcement_state(announcement),
                organization=resolved_org,
            )
            return announcement

    except DomainError as exc:
        _write_rejection(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            reason=str(exc),
            organization=resolved_org,
        )
        raise
