from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from core.models import Attendance, Event, Membership, Organization, Profile, Shift, Signup, Zone

User = get_user_model()


class ModelConstraintTests(TestCase):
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
            ends_at=self.end,
            status=Event.Status.PUBLISHED,
            organization=legacy_org,
        )

    def make_shift(self, **overrides):
        values = {
            "event": self.event,
            "zone": self.zone,
            "title": "Setup",
            "starts_at": self.start,
            "ends_at": self.end,
            "capacity": 2,
            "status": Shift.Status.PUBLISHED,
        }
        values.update(overrides)
        return Shift.objects.create(**values)

    def make_user(self, username):
        return User.objects.create_user(username=username, password="synthetic-pass-123")

    def test_profile_is_created_for_new_user(self):
        user = self.make_user("volunteer-a")
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertEqual(user.profile.role, Profile.Role.VOLUNTEER)

    def test_zone_name_is_unique(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Zone.objects.create(name="North")

    def test_event_end_must_be_after_start(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Event.objects.create(
                    title="Bad event",
                    zone=self.zone,
                    starts_at=self.end,
                    ends_at=self.start,
                )

    def test_shift_end_must_be_after_start(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_shift(starts_at=self.end, ends_at=self.start)

    def test_shift_capacity_cannot_be_negative(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_shift(capacity=-1)

    def test_active_signup_is_unique_per_volunteer_and_shift(self):
        shift = self.make_shift()
        volunteer = self.make_user("volunteer-b")
        first = Signup.objects.create(volunteer=volunteer, shift=shift)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Signup.objects.create(volunteer=volunteer, shift=shift)

        first.status = Signup.Status.WITHDRAWN
        first.save(update_fields=["status"])
        replacement = Signup.objects.create(volunteer=volunteer, shift=shift)
        self.assertEqual(replacement.status, Signup.Status.PENDING)

    def test_request_token_is_unique_per_volunteer(self):
        first_shift = self.make_shift(title="First")
        second_shift = self.make_shift(title="Second", starts_at=self.end, ends_at=self.end + timedelta(hours=2))
        volunteer = self.make_user("volunteer-c")
        Signup.objects.create(volunteer=volunteer, shift=first_shift, request_token="token-1")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Signup.objects.create(
                    volunteer=volunteer,
                    shift=second_shift,
                    request_token="token-1",
                )

        other_volunteer = self.make_user("volunteer-d")
        Signup.objects.create(
            volunteer=other_volunteer,
            shift=second_shift,
            request_token="token-1",
        )

    def test_attendance_checkout_cannot_precede_checkin(self):
        shift = self.make_shift()
        volunteer = self.make_user("volunteer-e")
        signup = Signup.objects.create(volunteer=volunteer, shift=shift)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Attendance.objects.create(
                    signup=signup,
                    checked_in_at=self.start,
                    checked_out_at=self.start - timedelta(hours=1),
                )

    def test_zone_lead_requires_a_zone(self):
        volunteer = self.make_user("lead-without-zone")
        profile = volunteer.profile
        profile.role = Profile.Role.ZONE_LEAD
        profile.zone = None
        with self.assertRaises(ValidationError):
            profile.full_clean()

    def test_shift_zone_must_match_event_zone(self):
        shift = Shift(
            event=self.event,
            zone=self.other_zone,
            title="Mismatch",
            starts_at=self.start,
            ends_at=self.end,
            capacity=2,
            status=Shift.Status.PUBLISHED,
        )
        with self.assertRaises(ValidationError):
            shift.full_clean()
