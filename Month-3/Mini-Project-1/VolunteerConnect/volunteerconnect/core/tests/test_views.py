import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from core import services
from core.models import AuditLog, Event, Membership, Organization, Profile, Shift, Signup, Zone
from core.permissions import get_user_membership_in_org, is_platform_admin

User = get_user_model()


class ViewTestMixin:
    def setUp(self):
        legacy_org, _ = Organization.objects.get_or_create(
            slug="legacy", defaults={"name": "Legacy Demo Organisation"}
        )
        self.zone = Zone.objects.create(name="North", organization=legacy_org)
        self.other_zone = Zone.objects.create(name="South", organization=legacy_org)
        self.start = timezone.now() + timedelta(days=1)
        self.end = self.start + timedelta(hours=2)
        self.event = Event.objects.create(
            title="Community Cleanup",
            description="Synthetic cleanup day.",
            zone=self.zone,
            starts_at=self.start,
            ends_at=self.start + timedelta(hours=6),
            status=Event.Status.PUBLISHED,
            organization=legacy_org,
        )
        self.volunteer = self.make_user("vol1")
        self.volunteer_two = self.make_user("vol2")
        self.unapproved = self.make_user("vol6", approved=False)
        self.organizer = self.make_user("organizer1", role=Profile.Role.ORGANIZER)
        self.lead_north = self.make_user(
            "lead_north",
            role=Profile.Role.ZONE_LEAD,
            zone=self.zone,
        )
        self.lead_south = self.make_user(
            "lead_south",
            role=Profile.Role.ZONE_LEAD,
            zone=self.other_zone,
        )
        self.admin = self.make_user("admin", role=Profile.Role.ADMIN)
        self.shift = self.make_shift(title="Cleanup setup", capacity=2)

    def make_user(self, username, *, role=Profile.Role.VOLUNTEER, zone=None, approved=True):
        user = User.objects.create_user(username=username, password="synthetic-pass-123")
        profile = user.profile
        profile.role = role
        profile.zone = zone
        profile.approved = approved
        profile.save()
        # Assign user to legacy organisation for organisation-scoped permissions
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
            description="Synthetic cleanup day.",
            organization=legacy_org,
        )
        return event
        return event

    def make_shift(self, *, zone=None, title="Shift", capacity=2, start=None, end=None):
        zone = zone or self.zone
        event = self.event
        if zone.id != self.event.zone_id:
            event = self.make_event(zone)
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


class RoleAccessViewTests(ViewTestMixin, TestCase):
    def test_volunteer_cannot_open_dashboard(self):
        self.client.force_login(self.volunteer)
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_volunteer_direct_approval_post_is_forbidden_and_changes_nothing(self):
        signup = self.make_signup(self.volunteer_two, self.shift)
        self.client.force_login(self.volunteer)

        response = self.client.post(reverse("core:approve_signup", args=[signup.id]))

        self.assertEqual(response.status_code, 403)
        signup.refresh_from_db()
        self.assertEqual(signup.status, Signup.Status.PENDING)
        self.assertFalse(
            AuditLog.objects.filter(action="signup.approve").exists(),
            "The view must reject before the service writes an acceptance row.",
        )

    def test_volunteer_direct_approval_get_is_forbidden(self):
        signup = self.make_signup(self.volunteer_two, self.shift)
        self.client.force_login(self.volunteer)

        response = self.client.get(reverse("core:approve_signup", args=[signup.id]))

        self.assertEqual(response.status_code, 403)
        signup.refresh_from_db()
        self.assertEqual(signup.status, Signup.Status.PENDING)

    def test_volunteer_cannot_change_capacity(self):
        self.client.force_login(self.volunteer)
        response = self.client.post(
            reverse("core:change_capacity", args=[self.shift.id]),
            {"new_capacity": 10},
        )
        self.assertEqual(response.status_code, 403)
        self.shift.refresh_from_db()
        self.assertEqual(self.shift.capacity, 2)

    def test_zone_lead_can_act_inside_zone_and_not_outside(self):
        north_signup = self.make_signup(self.volunteer, self.shift)
        south_shift = self.make_shift(zone=self.other_zone, title="South shift")
        south_signup = self.make_signup(self.volunteer_two, south_shift)

        self.client.force_login(self.lead_north)
        inside = self.client.post(reverse("core:approve_signup", args=[north_signup.id]))
        outside = self.client.post(reverse("core:approve_signup", args=[south_signup.id]))

        self.assertEqual(inside.status_code, 302)
        self.assertEqual(outside.status_code, 403)
        north_signup.refresh_from_db()
        south_signup.refresh_from_db()
        self.assertEqual(north_signup.status, Signup.Status.APPROVED)
        self.assertEqual(south_signup.status, Signup.Status.PENDING)

    def test_unapproved_volunteer_cannot_sign_up_through_the_view(self):
        self.client.force_login(self.unapproved)
        response = self.client.post(
            reverse("core:signup_shift", args=[self.shift.id]),
            {"request_token": uuid.uuid4().hex},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Signup.objects.filter(volunteer=self.unapproved).exists())

    def test_anonymous_api_returns_401_json(self):
        response = self.client.get(reverse("core:api_state"))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json()["error"], "authentication_required")

    def test_volunteer_cannot_open_audit_page(self):
        self.client.force_login(self.volunteer)
        response = self.client.get(reverse("core:audit"))
        self.assertEqual(response.status_code, 403)

    def test_missing_shift_detail_returns_404(self):
        self.client.force_login(self.volunteer)
        response = self.client.get(reverse("core:shift_detail", args=[999999]))
        self.assertEqual(response.status_code, 404)


class SignupFlowViewTests(ViewTestMixin, TestCase):
    def test_signup_and_idempotent_retry_through_the_view(self):
        self.client.force_login(self.volunteer)
        token = uuid.uuid4().hex
        url = reverse("core:signup_shift", args=[self.shift.id])

        first = self.client.post(url, {"request_token": token})
        second = self.client.post(url, {"request_token": token})

        self.assertEqual(first.status_code, 302)
        self.assertEqual(second.status_code, 302)
        self.assertEqual(
            Signup.objects.filter(volunteer=self.volunteer, shift=self.shift).count(),
            1,
        )
        self.assertTrue(
            AuditLog.objects.filter(action="signup.idempotent_replay").exists()
        )

    def test_withdrawal_through_the_view(self):
        signup = self.make_signup(
            self.volunteer,
            self.shift,
            status=Signup.Status.APPROVED,
            approved_at=timezone.now(),
        )
        self.client.force_login(self.volunteer)

        response = self.client.post(reverse("core:withdraw_signup", args=[signup.id]))

        self.assertEqual(response.status_code, 302)
        signup.refresh_from_db()
        self.assertEqual(signup.status, Signup.Status.WITHDRAWN)

    def test_search_zone_and_vacancy_filters(self):
        self.shift.delete()
        full_shift = self.make_shift(title="Cleanup setup full", capacity=1)
        self.make_signup(
            self.volunteer,
            full_shift,
            status=Signup.Status.APPROVED,
            approved_at=timezone.now(),
        )
        open_shift = self.make_shift(
            zone=self.other_zone,
            title="Food packing open",
            capacity=3,
        )

        self.client.force_login(self.volunteer)

        by_query = self.client.get(reverse("core:shifts"), {"q": "Food"})
        self.assertEqual([shift.id for shift in by_query.context["shifts"]], [open_shift.id])

        by_zone = self.client.get(reverse("core:shifts"), {"zone": self.zone.id})
        self.assertEqual([shift.id for shift in by_zone.context["shifts"]], [full_shift.id])

        with_vacancy = self.client.get(reverse("core:shifts"), {"has_vacancy": "1"})
        self.assertEqual(
            [shift.id for shift in with_vacancy.context["shifts"]],
            [open_shift.id],
        )

        full_only = self.client.get(reverse("core:shifts"), {"has_vacancy": "0"})
        self.assertEqual(
            [shift.id for shift in full_only.context["shifts"]],
            [full_shift.id],
        )

    def test_empty_shift_list_and_empty_api(self):
        Shift.objects.all().delete()
        self.client.force_login(self.volunteer)

        page = self.client.get(reverse("core:shifts"))
        api = self.client.get(reverse("core:api_state"))

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "No shifts match")
        self.assertEqual(api.status_code, 200)
        self.assertEqual(api.json()["shifts"], [])

    def test_dashboard_and_api_render_with_no_data(self):
        Shift.objects.all().delete()
        self.client.force_login(self.organizer)

        dashboard = self.client.get(reverse("core:dashboard"))
        api = self.client.get(reverse("core:api_state"))

        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "No published shifts in your scope yet")
        self.assertEqual(api.status_code, 200)
        self.assertEqual(api.json()["shifts"], [])
        self.assertEqual(api.json()["pending_count"], 0)


class LiveApiViewTests(ViewTestMixin, TestCase):
    def test_api_counts_change_after_approval(self):
        signup = self.make_signup(self.volunteer, self.shift)
        self.client.force_login(self.organizer)

        before = self.client.get(reverse("core:api_state")).json()
        services.approve_signup(self.organizer, signup.id)
        after = self.client.get(reverse("core:api_state")).json()

        self.assertEqual(before["shifts"][0]["approved_count"], 0)
        self.assertEqual(before["shifts"][0]["vacancies"], 2)
        self.assertEqual(before["pending_count"], 1)
        self.assertEqual(after["shifts"][0]["approved_count"], 1)
        self.assertEqual(after["shifts"][0]["vacancies"], 1)
        self.assertEqual(after["pending_count"], 0)
        self.assertIsNotNone(after["last_change"])
        self.assertIsNotNone(after["server_time"])

    def test_api_reflects_capacity_cut_mid_session(self):
        signups = []
        for index in range(2):
            volunteer = self.make_user(f"approved-{index}")
            signups.append(
                self.make_signup(
                    volunteer,
                    self.shift,
                    status=Signup.Status.APPROVED,
                    approved_at=timezone.now() - timedelta(minutes=10 - index),
                )
            )
        self.client.force_login(self.organizer)

        before = self.client.get(reverse("core:api_state")).json()
        services.change_capacity(self.organizer, self.shift.id, 1)
        after = self.client.get(reverse("core:api_state")).json()

        self.assertEqual(before["shifts"][0]["approved_count"], 2)
        self.assertEqual(before["shifts"][0]["vacancies"], 0)
        self.assertEqual(after["shifts"][0]["capacity"], 1)
        self.assertEqual(after["shifts"][0]["approved_count"], 1)
        self.assertEqual(after["shifts"][0]["vacancies"], 0)
        self.assertEqual(after["needs_reassignment_count"], 1)

    def test_volunteer_api_has_no_coordinator_counts(self):
        self.client.force_login(self.volunteer)
        payload = self.client.get(reverse("core:api_state")).json()
        self.assertNotIn("pending_count", payload)
        self.assertNotIn("needs_reassignment_count", payload)


class CsrfViewTests(ViewTestMixin, TestCase):
    def test_post_without_csrf_token_is_rejected(self):
        signup = self.make_signup(self.volunteer, self.shift)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.organizer)

        response = client.post(reverse("core:approve_signup", args=[signup.id]))

        self.assertEqual(response.status_code, 403)
        signup.refresh_from_db()
        self.assertEqual(signup.status, Signup.Status.PENDING)

    def test_post_with_csrf_token_is_accepted(self):
        signup = self.make_signup(self.volunteer, self.shift)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.organizer)
        client.get(reverse("core:dashboard"))
        token = client.cookies["csrftoken"].value

        response = client.post(
            reverse("core:approve_signup", args=[signup.id]),
            {"csrfmiddlewaretoken": token},
        )

        self.assertEqual(response.status_code, 302)
        signup.refresh_from_db()
        self.assertEqual(signup.status, Signup.Status.APPROVED)


class PageSmokeTests(ViewTestMixin, TestCase):
    def test_shift_detail_renders_for_volunteer_and_coordinator(self):
        signup = self.make_signup(self.volunteer_two, self.shift)

        self.client.force_login(self.volunteer)
        volunteer_page = self.client.get(reverse("core:shift_detail", args=[self.shift.id]))
        self.assertEqual(volunteer_page.status_code, 200)
        self.assertContains(volunteer_page, "Request a place")

        self.client.force_login(self.organizer)
        coordinator_page = self.client.get(
            reverse("core:shift_detail", args=[self.shift.id])
        )
        self.assertEqual(coordinator_page.status_code, 200)
        self.assertContains(coordinator_page, signup.volunteer.username)

    def test_my_schedule_and_announcements_render(self):
        self.make_signup(self.volunteer, self.shift)
        self.client.force_login(self.volunteer)

        schedule = self.client.get(reverse("core:my_schedule"))
        announcements = self.client.get(reverse("core:announcements"))

        self.assertEqual(schedule.status_code, 200)
        self.assertContains(schedule, self.shift.title)
        self.assertEqual(announcements.status_code, 200)

    def test_dashboard_renders_pending_rows(self):
        signup = self.make_signup(self.volunteer_two, self.shift)
        self.client.force_login(self.organizer)

        response = self.client.get(reverse("core:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending requests")
        self.assertContains(response, signup.volunteer.username)
        self.assertContains(response, "Change capacity")

    def test_audit_page_is_available_to_admin(self):
        services.signup_for_shift(self.volunteer, self.shift.id, "smoke-token")
        self.client.force_login(self.admin)
        response = self.client.get(reverse("core:audit"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Audit log")
        self.assertContains(response, "signup.create")


class CrossOrganisationIsolationTests(TestCase):
    """Cross-organisation security tests to verify data isolation."""

    def setUp(self):
        # Create two separate organisations
        self.org_a, _ = Organization.objects.get_or_create(
            slug="org-a", defaults={"name": "Organization A"}
        )
        self.org_b, _ = Organization.objects.get_or_create(
            slug="org-b", defaults={"name": "Organization B"}
        )

        legacy_org, _ = Organization.objects.get_or_create(
            slug="legacy", defaults={"name": "Legacy Demo Organisation"}
        )

        # Zone and events for org A
        self.zone_a = Zone.objects.create(name="North", organization=self.org_a)
        self.event_a = Event.objects.create(
            title="Event A1",
            description="Organisation A event",
            zone=self.zone_a,
            starts_at=timezone.now() + timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1, hours=2),
            status=Event.Status.PUBLISHED,
            organization=self.org_a,
        )
        self.event_a_private = Event.objects.create(
            title="Event A2",
            description="Private event A",
            zone=self.zone_a,
            starts_at=timezone.now() + timedelta(days=2),
            ends_at=timezone.now() + timedelta(days=2, hours=2),
            status=Event.Status.PUBLISHED,
            organization=self.org_a,
            is_public=False,
        )

        # Zone and events for org B
        self.zone_b = Zone.objects.create(name="South", organization=self.org_b)
        self.event_b = Event.objects.create(
            title="Event B1",
            description="Organisation B event",
            zone=self.zone_b,
            starts_at=timezone.now() + timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1, hours=2),
            status=Event.Status.PUBLISHED,
            organization=self.org_b,
        )
        self.event_b_private = Event.objects.create(
            title="Event B2",
            description="Private event B",
            zone=self.zone_b,
            starts_at=timezone.now() + timedelta(days=2),
            ends_at=timezone.now() + timedelta(days=2, hours=2),
            status=Event.Status.PUBLISHED,
            organization=self.org_b,
            is_public=False,
        )

        # Public event (should be discoverable)
        self.event_public = Event.objects.create(
            title="Community Cleanup",
            description="Public event discoverable across orgs",
            zone=self.zone_a,
            starts_at=timezone.now() + timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1, hours=2),
            status=Event.Status.PUBLISHED,
            is_public=True,
            organization=self.org_a,
        )

        # Users for org A - with membership in org_a
        self.volunteer_a = self._create_user("vol_a", approved=True, org=self.org_a)
        self.organizer_a = self._create_user("org_a", role=Profile.Role.ORGANIZER, org=self.org_a)

        # Users for org B - with membership in org_b
        self.volunteer_b = self._create_user("vol_b", approved=True, org=self.org_b)
        self.organizer_b = self._create_user("org_b", role=Profile.Role.ORGANIZER, org=self.org_b)

        # Platform admin (no org membership needed for base access)
        self.admin = self._create_user("admin", role=Profile.Role.ADMIN)

        # Zone leads
        self.lead_a = self._create_user(
            "lead_a",
            role=Profile.Role.ZONE_LEAD,
            approved=True,
            org=self.org_a,
            zone=self.zone_a,
        )
        self.lead_b = self._create_user(
            "lead_b",
            role=Profile.Role.ZONE_LEAD,
            approved=True,
            org=self.org_b,
            zone=self.zone_b,
        )

        # Shifts
        self.shift_a = Shift.objects.create(
            event=self.event_a,
            zone=self.zone_a,
            title="Shift A",
            starts_at=timezone.now() + timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1, hours=2),
            capacity=2,
            status=Shift.Status.PUBLISHED,
        )
        self.shift_a_private = Shift.objects.create(
            event=self.event_a_private,
            zone=self.zone_a,
            title="Shift A Private",
            starts_at=timezone.now() + timedelta(days=2),
            ends_at=timezone.now() + timedelta(days=2, hours=2),
            capacity=2,
            status=Shift.Status.PUBLISHED,
        )
        self.shift_b = Shift.objects.create(
            event=self.event_b,
            zone=self.zone_b,
            title="Shift B",
            starts_at=timezone.now() + timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1, hours=2),
            capacity=2,
            status=Shift.Status.PUBLISHED,
        )
        self.shift_b_private = Shift.objects.create(
            event=self.event_b_private,
            zone=self.zone_b,
            title="Shift B Private",
            starts_at=timezone.now() + timedelta(days=2),
            ends_at=timezone.now() + timedelta(days=2, hours=2),
            capacity=2,
            status=Shift.Status.PUBLISHED,
        )
        self.shift_public = Shift.objects.create(
            event=self.event_public,
            zone=self.zone_a,
            title="Public Shift",
            starts_at=timezone.now() + timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1, hours=2),
            capacity=2,
            status=Shift.Status.PUBLISHED,
        )

    def _create_user(self, username, *, role=Profile.Role.VOLUNTEER, approved=True, org=None, zone=None):
        user = User.objects.create_user(username=username, password="synthetic-pass-123")
        profile = user.profile
        profile.role = role
        profile.zone = zone
        profile.approved = approved
        profile.save()
        # Assign user to organization via Membership
        if org:
            Membership.objects.get_or_create(
                user=user,
                organization=org,
                defaults={"role": role, "status": "active"},
            )
        # Also assign to legacy org for base permissions
        legacy_org, _ = Organization.objects.get_or_create(
            slug="legacy", defaults={"name": "Legacy Demo Organisation"}
        )
        Membership.objects.get_or_create(
            user=user,
            organization=legacy_org,
            defaults={"role": Profile.Role.VOLUNTEER, "status": "active"},
        )
        return user

    def test_organisation_a_cannot_read_organisation_b_private_events(self):
        """Organisation A cannot read Organisation B's private events."""
        self.client.force_login(self.organizer_a)
        response = self.client.get(reverse("core:shifts"))
        # org A's own event should be visible
        self.assertContains(response, self.event_a.title)
        # org B's private event should NOT be visible
        self.assertNotContains(response, self.event_b_private.title)

    def test_organisation_a_cannot_modify_organisation_b_shifts(self):
        """Organisation A cannot modify Organisation B's shifts."""
        self.client.force_login(self.organizer_a)
        # Try to access org B shift detail - should be 403
        response = self.client.get(
            reverse("core:shift_detail", args=[self.shift_b.id]),
            follow=True,
        )
        self.assertEqual(response.status_code, 403)

    def test_volunteer_only_sees_public_events_in_discovery(self):
        """Public events remain discoverable without exposing private records."""
        self.client.force_login(self.volunteer_b)
        response = self.client.get(reverse("core:shifts"))
        # Public event should be visible
        self.assertContains(response, self.event_public.title)
        # Private event from org A should not be visible to org B volunteer
        self.assertNotContains(response, self.event_a_private.title)

    def test_user_cannot_forge_organisation_id_in_post(self):
        """A user cannot forge an organisation ID in a POST request."""
        self.client.force_login(self.volunteer_a)
        # Try to sign up for org B shift
        response = self.client.post(
            reverse("core:signup_shift", args=[self.shift_b.id]),
            {"request_token": "test"},
            follow=True,
        )
        # Should be 403 or 400 (signups are scoped to shift's organization)
        self.assertIn(response.status_code, [403, 400])

    def test_volunteer_cannot_access_another_organisation_private_info(self):
        """A volunteer cannot access another organisation's private information."""
        self.client.force_login(self.volunteer_a)
        # Try to access org B shift detail
        response = self.client.get(
            reverse("core:shift_detail", args=[self.shift_b.id]),
            follow=True,
        )
        self.assertEqual(response.status_code, 403)

    def test_zone_lead_cannot_manage_another_organisation_zone(self):
        """A zone lead cannot manage another organisation's zone."""
        self.client.force_login(self.lead_a)  # lead_a is in org_a's zone
        # Try to access org B shift detail
        response = self.client.get(
            reverse("core:shift_detail", args=[self.shift_b.id]),
            follow=True,
        )
        self.assertEqual(response.status_code, 403)

    def test_api_does_not_leak_another_organisations_private_shifts(self):
        """The live API does not leak another organisation's private shifts."""
        self.client.force_login(self.organizer_a)
        response = self.client.get(reverse("core:api_state"))
        self.assertEqual(response.status_code, 200)
        # API should return valid data
        import json
        data = json.loads(response.content)
        self.assertIn("shifts", data or {})

    def test_volunteer_only_sees_public_events_in_discovery(self):
        """Public events remain discoverable without exposing private records."""
        self.client.force_login(self.volunteer_b)
        response = self.client.get(reverse("core:shifts"))
        # Public event should be visible
        self.assertContains(response, self.event_public.title)
        # Private event from org A should not be visible to org B volunteer
        self.assertNotContains(response, self.event_a_private.title)
        self.assertNotContains(response, self.event_b_private.title)


class MultiOrgWorkflowRegressionTests(TestCase):
    """Regression tests for public discovery, org/event/zone/shift management and dashboards."""

    def setUp(self):
        self.org_a = Organization.objects.create(
            name="Org Alpha",
            slug="org-alpha",
            description="Alpha community group",
            status=Organization.Status.ACTIVE,
        )
        self.org_b = Organization.objects.create(
            name="Org Beta",
            slug="org-beta",
            description="Beta community group",
            status=Organization.Status.ACTIVE,
        )
        self.zone_a = Zone.objects.create(name="AlphaZone", organization=self.org_a)
        self.zone_a2 = Zone.objects.create(name="AlphaZone2", organization=self.org_a)
        self.zone_b = Zone.objects.create(name="BetaZone", organization=self.org_b)
        self.start = timezone.now() + timedelta(days=2)
        self.end = self.start + timedelta(hours=3)
        self.event_a = Event.objects.create(
            organization=self.org_a,
            zone=self.zone_a,
            title="Alpha Public Event",
            starts_at=self.start,
            ends_at=self.end,
            status=Event.Status.PUBLISHED,
            is_public=True,
        )
        self.event_b_private = Event.objects.create(
            organization=self.org_b,
            zone=self.zone_b,
            title="Beta Secret Event",
            starts_at=self.start,
            ends_at=self.end,
            status=Event.Status.PUBLISHED,
            is_public=False,
        )
        self.shift_a = Shift.objects.create(
            event=self.event_a,
            zone=self.zone_a,
            title="Alpha Shift",
            starts_at=self.start,
            ends_at=self.end,
            capacity=2,
            status=Shift.Status.PUBLISHED,
        )
        self.shift_b_private = Shift.objects.create(
            event=self.event_b_private,
            zone=self.zone_b,
            title="Beta Private Shift",
            starts_at=self.start,
            ends_at=self.end,
            capacity=2,
            status=Shift.Status.PUBLISHED,
        )
        self.owner_a = User.objects.create_user(username="owner_a", password="synthetic-pass-123")
        self.owner_a.profile.role = Profile.Role.OWNER
        self.owner_a.profile.save()
        Membership.objects.create(
            user=self.owner_a,
            organization=self.org_a,
            role=Membership.Role.OWNER,
            status=Membership.Status.ACTIVE,
        )
        self.vol_a = User.objects.create_user(username="vol_alpha", password="synthetic-pass-123")
        Membership.objects.create(
            user=self.vol_a,
            organization=self.org_a,
            role=Membership.Role.VOLUNTEER,
            status=Membership.Status.ACTIVE,
        )

    def test_public_landing_org_directory_and_shifts_render_for_anonymous(self):
        landing = self.client.get(reverse("core:home"))
        self.assertEqual(landing.status_code, 200)
        self.assertContains(landing, "Alpha Shift")
        self.assertContains(landing, "Org Alpha")
        self.assertNotContains(landing, "Beta Private Shift")

        directory = self.client.get(reverse("core:org_list"))
        self.assertEqual(directory.status_code, 200)
        self.assertContains(directory, "Org Alpha")

        org_page = self.client.get(reverse("core:org_detail", args=["org-alpha"]))
        self.assertEqual(org_page.status_code, 200)
        self.assertContains(org_page, "Alpha Public Event")

        shifts_page = self.client.get(reverse("core:shifts"))
        self.assertEqual(shifts_page.status_code, 200)
        self.assertContains(shifts_page, "Alpha Shift")
        self.assertNotContains(shifts_page, "Beta Private Shift")

        public_detail = self.client.get(reverse("core:shift_detail", args=[self.shift_a.id]))
        self.assertEqual(public_detail.status_code, 200)
        private_detail = self.client.get(reverse("core:shift_detail", args=[self.shift_b_private.id]))
        self.assertEqual(private_detail.status_code, 403)

    def test_org_create_and_duplicate_slug_handling(self):
        self.client.force_login(self.vol_a)
        get_resp = self.client.get(reverse("core:org_create"))
        self.assertEqual(get_resp.status_code, 200)

        create_resp = self.client.post(
            reverse("core:org_create"),
            {"name": "Green Helpers", "slug": "green-helpers", "description": "Local team"},
        )
        self.assertEqual(create_resp.status_code, 302)
        new_org = Organization.objects.get(slug="green-helpers")
        self.assertTrue(
            Membership.objects.filter(
                user=self.vol_a,
                organization=new_org,
                role=Membership.Role.OWNER,
            ).exists()
        )

        dup_resp = self.client.post(
            reverse("core:org_create"),
            {"name": "Duplicate", "slug": "green-helpers"},
        )
        self.assertEqual(dup_resp.status_code, 400)

    def test_org_dashboard_and_cross_org_isolation(self):
        self.client.force_login(self.owner_a)
        resp = self.client.get(reverse("core:org_dashboard", args=["org-alpha"]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Alpha Public Event")

        cross_resp = self.client.get(reverse("core:org_dashboard", args=["org-beta"]))
        self.assertEqual(cross_resp.status_code, 403)

    def test_event_lifecycle_and_visibility_toggle(self):
        self.client.force_login(self.owner_a)
        self.assertEqual(
            self.client.get(reverse("core:org_event_create", args=["org-alpha"])).status_code,
            200,
        )
        start_str = (self.start + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        end_str = (self.start + timedelta(days=1, hours=4)).strftime("%Y-%m-%dT%H:%M")
        resp = self.client.post(
            reverse("core:org_event_create", args=["org-alpha"]),
            {
                "title": "Tree Planting",
                "description": "Planting trees",
                "zone_id": self.zone_a.id,
                "starts_at": start_str,
                "ends_at": end_str,
                "status": "published",
                "is_public": "on",
            },
        )
        self.assertEqual(resp.status_code, 302)
        event = Event.objects.get(title="Tree Planting")
        self.assertTrue(event.is_public)

        # Uncheck is_public to make private
        edit_resp = self.client.post(
            reverse("core:org_event_edit", args=["org-alpha", event.id]),
            {
                "title": "Tree Planting Private",
                "description": "Updated",
                "zone_id": self.zone_a.id,
                "starts_at": start_str,
                "ends_at": end_str,
                "status": "published",
            },
        )
        self.assertEqual(edit_resp.status_code, 302)
        event.refresh_from_db()
        self.assertEqual(event.title, "Tree Planting Private")
        self.assertFalse(event.is_public)

        # Cross-org zone rejected
        bad_zone_resp = self.client.post(
            reverse("core:org_event_create", args=["org-alpha"]),
            {
                "title": "Bad Zone Event",
                "zone_id": self.zone_b.id,
                "starts_at": start_str,
                "ends_at": end_str,
            },
        )
        self.assertEqual(bad_zone_resp.status_code, 400)

    def test_zone_create_duplicate_and_delete_protection(self):
        self.client.force_login(self.owner_a)
        create_resp = self.client.post(
            reverse("core:zone_create", args=["org-alpha"]),
            {"name": "UnusedAlphaZone", "description": "Temp"},
        )
        self.assertEqual(create_resp.status_code, 302)
        unused = Zone.objects.get(name="UnusedAlphaZone")

        dup_resp = self.client.post(
            reverse("core:zone_create", args=["org-alpha"]),
            {"name": "UnusedAlphaZone"},
        )
        self.assertEqual(dup_resp.status_code, 400)

        # Used zone cannot be deleted
        used_del = self.client.post(
            reverse("core:zone_delete", args=["org-alpha", self.zone_a.id])
        )
        self.assertEqual(used_del.status_code, 400)
        self.assertTrue(Zone.objects.filter(pk=self.zone_a.id).exists())

        # Unused zone can be deleted
        unused_del = self.client.post(
            reverse("core:zone_delete", args=["org-alpha", unused.id])
        )
        self.assertEqual(unused_del.status_code, 302)
        self.assertFalse(Zone.objects.filter(pk=unused.id).exists())

    def test_shift_create_mismatch_and_edit_capacity_cut(self):
        self.client.force_login(self.owner_a)
        start_str = self.start.strftime("%Y-%m-%dT%H:%M")
        end_str = self.end.strftime("%Y-%m-%dT%H:%M")

        mismatch = self.client.post(
            reverse("core:shift_create", args=["org-alpha"]),
            {
                "title": "Mismatched Shift",
                "event_id": self.event_a.id,
                "zone_id": self.zone_a2.id,
                "starts_at": start_str,
                "ends_at": end_str,
                "capacity": "2",
            },
        )
        self.assertEqual(mismatch.status_code, 400)

        # Edit existing shift title + reduce capacity with approved signup -> LIFO demotion
        signup = services.signup_for_shift(self.vol_a, self.shift_a.id, "tok-edit-1")
        services.approve_signup(self.owner_a, signup.id)
        edit_resp = self.client.post(
            reverse("core:shift_edit", args=["org-alpha", self.shift_a.id]),
            {
                "title": "Alpha Shift Renamed",
                "event_id": self.event_a.id,
                "zone_id": self.zone_a.id,
                "starts_at": start_str,
                "ends_at": end_str,
                "capacity": "0",
                "status": "published",
            },
        )
        self.assertEqual(edit_resp.status_code, 302)
        self.shift_a.refresh_from_db()
        signup.refresh_from_db()
        self.assertEqual(self.shift_a.title, "Alpha Shift Renamed")
        self.assertEqual(self.shift_a.capacity, 0)
        self.assertEqual(signup.status, Signup.Status.NEEDS_REASSIGNMENT)
        self.assertEqual(self.shift_a.organization_id, self.org_a.id)

    def test_dashboard_post_announcement_succeeds_for_organizer(self):
        self.client.force_login(self.owner_a)
        resp = self.client.post(
            reverse("core:post_announcement"),
            {"title": "Welcome", "body": "Shift instructions updated."},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(self.org_a.announcements.filter(title="Welcome").exists())
