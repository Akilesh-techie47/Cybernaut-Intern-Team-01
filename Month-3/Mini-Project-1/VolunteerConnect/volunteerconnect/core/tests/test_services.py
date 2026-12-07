import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import close_old_connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from core import services
from core.exceptions import (
    AtomicBlockError,
    CapacityError,
    DomainError,
    DuplicateSignupError,
    OverlapError,
    PermissionDeniedError,
    UnapprovedVolunteerError,
)
from core.models import Announcement, AuditLog, Event, Membership, Organization, Profile, Shift, Signup, Zone
from core.permissions import get_user_membership_in_org, is_platform_admin

User = get_user_model()


class ServiceTestMixin:
    def setUp(self):
        legacy_org, _ = Organization.objects.get_or_create(
            slug="legacy", defaults={"name": "Legacy Demo Organisation"}
        )
        self.zone = Zone.objects.create(name="North", organization=legacy_org)
        self.other_zone = Zone.objects.create(name="South", organization=legacy_org)
        self.start = timezone.now() + timedelta(days=1)
        self.end = self.start + timedelta(hours=2)
        self.event = Event.objects.create(
            title="Cleanup",
            zone=self.zone,
            starts_at=self.start,
            ends_at=self.start + timedelta(hours=6),
            status=Event.Status.PUBLISHED,
            organization=legacy_org,
        )
        self.organizer = self.make_user(
            "organizer",
            role=Profile.Role.ORGANIZER,
        )
        self.volunteer = self.make_user("vol1")

    def make_user(self, username, *, role=Profile.Role.VOLUNTEER, zone=None, approved=True):
        user = User.objects.create_user(username=username, password="synthetic-pass-123")
        profile = user.profile
        profile.role = role
        profile.zone = zone
        profile.approved = approved
        profile.save()
        # Assign user to legacy organization for organisation-scoped permissions
        from core.models import Organization
        legacy_org, _ = Organization.objects.get_or_create(
            slug="legacy", defaults={"name": "Legacy Demo Organisation"}
        )
        Membership.objects.get_or_create(
            user=user,
            organization=legacy_org,
            defaults={"role": role, "status": Membership.Status.ACTIVE},
        )
        return user

    def make_event(self, zone):
        legacy_org, _ = Organization.objects.get_or_create(
            slug="legacy", defaults={"name": "Legacy Demo Organisation"}
        )
        event = Event.objects.create(
            title=f"{zone.name} event",
            zone=zone,
            starts_at=self.start,
            ends_at=self.start + timedelta(hours=6),
            status=Event.Status.PUBLISHED,
            organization=legacy_org,
        )
        return event

    def make_shift(self, *, zone=None, event=None, title="Shift", start=None, end=None, capacity=2):
        zone = zone or self.zone
        if event is None:
            event = self.event if zone.id == self.event.zone_id else self.make_event(zone)
        shift = Shift.objects.create(
            event=event,
            zone=zone,
            title=title,
            starts_at=start or self.start,
            ends_at=end or self.end,
            capacity=capacity,
            status=Shift.Status.PUBLISHED,
        )
        # Assign to legacy organization via event
        legacy_org, _ = Organization.objects.get_or_create(
            slug="legacy", defaults={"name": "Legacy Demo Organisation"}
        )
        if shift.event_id:
            shift.event.organization = legacy_org
            shift.event.save()
        return shift

    def make_signup(self, volunteer, shift, *, status=Signup.Status.PENDING, approved_at=None):
        return Signup.objects.create(
            volunteer=volunteer,
            shift=shift,
            status=status,
            approved_at=approved_at,
            request_token="",
        )


class LastSeatRaceTests(ServiceTestMixin, TransactionTestCase):
    def test_two_thread_approval_race_allows_exactly_one(self):
        shift = self.make_shift(capacity=1)
        first_volunteer = self.make_user("race-one")
        second_volunteer = self.make_user("race-two")
        first_signup = self.make_signup(first_volunteer, shift)
        second_signup = self.make_signup(second_volunteer, shift)
        barrier = threading.Barrier(2)

        def attempt(signup_id):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:
                    services.approve_signup(self.organizer, signup_id)
                    return "ok"
                except DomainError as exc:
                    return type(exc).__name__
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(attempt, first_signup.id),
                executor.submit(attempt, second_signup.id),
            ]
            results = [future.result(timeout=30) for future in futures]

        self.assertEqual(results.count("ok"), 1, results)
        self.assertEqual(results.count("CapacityError"), 1, results)
        self.assertEqual(
            Signup.objects.filter(shift=shift, status=Signup.Status.APPROVED).count(),
            1,
        )
        self.assertEqual(
            AuditLog.objects.filter(
                action="signup.approve",
                result=AuditLog.Result.ACCEPTED,
            ).count(),
            1,
        )
        self.assertEqual(
            AuditLog.objects.filter(
                action="signup.approve",
                result=AuditLog.Result.REJECTED,
            ).count(),
            1,
        )


class ServiceTests(ServiceTestMixin, TestCase):
    def test_sequential_last_seat_race(self):
        shift = self.make_shift(capacity=1)
        first = self.make_signup(self.make_user("seq-one"), shift)
        second = self.make_signup(self.make_user("seq-two"), shift)

        services.approve_signup(self.organizer, first.id)
        with self.assertRaises(CapacityError):
            services.approve_signup(self.organizer, second.id)

        self.assertEqual(
            Signup.objects.filter(shift=shift, status=Signup.Status.APPROVED).count(),
            1,
        )
        self.assertEqual(
            AuditLog.objects.filter(
                action="signup.approve",
                result=AuditLog.Result.REJECTED,
            ).count(),
            1,
        )

    def test_overlap_rejected_on_signup_and_approval(self):
        first_shift = self.make_shift(title="Morning", capacity=3)
        overlapping_shift = self.make_shift(
            title="Overlap",
            start=self.start + timedelta(hours=1),
            end=self.start + timedelta(hours=3),
            capacity=3,
        )
        volunteer = self.make_user("overlap-volunteer")
        first_signup = services.signup_for_shift(volunteer, first_shift.id, "overlap-token-1")
        services.approve_signup(self.organizer, first_signup.id)

        with self.assertRaises(OverlapError):
            services.signup_for_shift(volunteer, overlapping_shift.id, "overlap-token-2")
        self.assertFalse(
            Signup.objects.filter(volunteer=volunteer, shift=overlapping_shift).exists()
        )

        # Approval must re-check overlap even if a pending row was created earlier.
        second_volunteer = self.make_user("overlap-volunteer-2")
        self.make_signup(
            second_volunteer,
            first_shift,
            status=Signup.Status.APPROVED,
            approved_at=timezone.now(),
        )
        pending = self.make_signup(second_volunteer, overlapping_shift)
        with self.assertRaises(OverlapError):
            services.approve_signup(self.organizer, pending.id)
        pending.refresh_from_db()
        self.assertEqual(pending.status, Signup.Status.PENDING)

    def test_duplicate_signup_rejected(self):
        shift = self.make_shift()
        services.signup_for_shift(self.volunteer, shift.id, "duplicate-token-1")
        with self.assertRaises(DuplicateSignupError):
            services.signup_for_shift(self.volunteer, shift.id, "duplicate-token-2")
        self.assertEqual(
            Signup.objects.filter(volunteer=self.volunteer, shift=shift).count(),
            1,
        )

    def test_same_token_retry_returns_the_same_row(self):
        shift = self.make_shift()
        first = services.signup_for_shift(self.volunteer, shift.id, "same-token")
        second = services.signup_for_shift(self.volunteer, shift.id, "same-token")
        self.assertEqual(first.id, second.id)
        self.assertEqual(
            Signup.objects.filter(volunteer=self.volunteer, shift=shift).count(),
            1,
        )
        self.assertEqual(
            AuditLog.objects.filter(action="signup.idempotent_replay").count(),
            1,
        )

    def test_unapproved_volunteer_rejected(self):
        volunteer = self.make_user("unapproved", approved=False)
        shift = self.make_shift()
        with self.assertRaises(UnapprovedVolunteerError):
            services.signup_for_shift(volunteer, shift.id, "unapproved-token")
        self.assertFalse(Signup.objects.filter(volunteer=volunteer).exists())
        self.assertTrue(
            AuditLog.objects.filter(
                action="signup.create",
                result=AuditLog.Result.REJECTED,
            ).exists()
        )

    def test_withdrawal_frees_the_seat(self):
        shift = self.make_shift(capacity=1)
        first_volunteer = self.make_user("withdraw-one")
        second_volunteer = self.make_user("withdraw-two")
        first_signup = services.signup_for_shift(first_volunteer, shift.id, "withdraw-1")
        services.approve_signup(self.organizer, first_signup.id)
        second_signup = services.signup_for_shift(second_volunteer, shift.id, "withdraw-2")

        with self.assertRaises(CapacityError):
            services.approve_signup(self.organizer, second_signup.id)

        services.withdraw_signup(first_volunteer, first_signup.id)
        promoted = services.approve_signup(self.organizer, second_signup.id)
        self.assertEqual(promoted.status, Signup.Status.APPROVED)
        self.assertEqual(
            Signup.objects.filter(shift=shift, status=Signup.Status.APPROVED).count(),
            1,
        )

    def test_volunteer_cannot_approve(self):
        shift = self.make_shift()
        signup = services.signup_for_shift(self.volunteer, shift.id, "cannot-approve")
        with self.assertRaises(PermissionDeniedError):
            services.approve_signup(self.volunteer, signup.id)
        signup.refresh_from_db()
        self.assertEqual(signup.status, Signup.Status.PENDING)
        self.assertTrue(
            AuditLog.objects.filter(
                action="signup.approve",
                result=AuditLog.Result.REJECTED,
            ).exists()
        )

    def test_zone_lead_scope_is_enforced(self):
        lead = self.make_user(
            "lead-north",
            role=Profile.Role.ZONE_LEAD,
            zone=self.zone,
        )
        north_shift = self.make_shift(zone=self.zone, title="North shift")
        south_shift = self.make_shift(zone=self.other_zone, title="South shift")
        north_signup = self.make_signup(self.make_user("north-vol"), north_shift)
        south_signup = self.make_signup(self.make_user("south-vol"), south_shift)

        services.approve_signup(lead, north_signup.id)
        with self.assertRaises(PermissionDeniedError):
            services.approve_signup(lead, south_signup.id)

        north_signup.refresh_from_db()
        south_signup.refresh_from_db()
        self.assertEqual(north_signup.status, Signup.Status.APPROVED)
        self.assertEqual(south_signup.status, Signup.Status.PENDING)

    def test_capacity_cut_demotes_lifo_and_keeps_history(self):
        shift = self.make_shift(capacity=3)
        volunteers = [self.make_user(f"cut-{index}") for index in range(3)]
        base = timezone.now() - timedelta(hours=3)
        signups = [
            self.make_signup(
                volunteer,
                shift,
                status=Signup.Status.APPROVED,
                approved_at=base + timedelta(minutes=index),
            )
            for index, volunteer in enumerate(volunteers)
        ]

        services.change_capacity(self.organizer, shift.id, 1)

        shift.refresh_from_db()
        self.assertEqual(shift.capacity, 1)
        approved = list(
            Signup.objects.filter(shift=shift, status=Signup.Status.APPROVED)
        )
        needs_reassignment = list(
            Signup.objects.filter(
                shift=shift,
                status=Signup.Status.NEEDS_REASSIGNMENT,
            )
        )
        self.assertEqual([signup.id for signup in approved], [signups[0].id])
        self.assertEqual(
            {signup.id for signup in needs_reassignment},
            {signups[1].id, signups[2].id},
        )
        self.assertEqual(Signup.objects.filter(shift=shift).count(), 3)
        self.assertEqual(
            AuditLog.objects.filter(
                action="shift.capacity_change",
                result=AuditLog.Result.ACCEPTED,
            ).count(),
            1,
        )
        self.assertEqual(
            AuditLog.objects.filter(
                action="signup.needs_reassignment",
                result=AuditLog.Result.ACCEPTED,
            ).count(),
            2,
        )
        announcement = Announcement.objects.get()
        for volunteer in volunteers:
            self.assertNotIn(volunteer.username, announcement.body)
        self.assertIn("needs reassignment", announcement.body)

    def test_promote_after_raising_capacity_and_no_room_rejection(self):
        shift = self.make_shift(capacity=3)
        volunteers = [self.make_user(f"promote-{index}") for index in range(3)]
        base = timezone.now() - timedelta(hours=3)
        for index, volunteer in enumerate(volunteers):
            self.make_signup(
                volunteer,
                shift,
                status=Signup.Status.APPROVED,
                approved_at=base + timedelta(minutes=index),
            )

        services.change_capacity(self.organizer, shift.id, 1)
        needs = list(
            Signup.objects.filter(
                shift=shift,
                status=Signup.Status.NEEDS_REASSIGNMENT,
            ).order_by("id")
        )

        with self.assertRaises(CapacityError):
            services.promote_signup(self.organizer, needs[0].id)

        services.change_capacity(self.organizer, shift.id, 2)
        promoted = services.promote_signup(self.organizer, needs[0].id)
        self.assertEqual(promoted.status, Signup.Status.APPROVED)
        self.assertEqual(
            Signup.objects.filter(shift=shift, status=Signup.Status.APPROVED).count(),
            2,
        )

        with self.assertRaises(CapacityError):
            services.promote_signup(self.organizer, needs[1].id)

        self.assertTrue(
            AuditLog.objects.filter(
                action="signup.promote",
                result=AuditLog.Result.ACCEPTED,
            ).exists()
        )

    def test_rejected_action_leaves_an_audit_row(self):
        shift = self.make_shift()
        services.signup_for_shift(self.volunteer, shift.id, "audit-token-1")
        with self.assertRaises(DuplicateSignupError):
            services.signup_for_shift(self.volunteer, shift.id, "audit-token-2")

        audit = AuditLog.objects.filter(
            action="signup.create",
            result=AuditLog.Result.REJECTED,
        ).latest("id")
        self.assertEqual(audit.actor_id, self.volunteer.id)
        self.assertEqual(audit.target_type, "Shift")
        self.assertEqual(audit.target_id, str(shift.id))
        self.assertTrue(audit.reason)
        self.assertIsNone(audit.new_state)

    @override_settings(TESTING=False)
    def test_service_guard_rejects_an_outer_atomic_block(self):
        shift = self.make_shift()
        with self.assertRaises(AtomicBlockError):
            with transaction.atomic():
                services.signup_for_shift(self.volunteer, shift.id, "guard-token")
