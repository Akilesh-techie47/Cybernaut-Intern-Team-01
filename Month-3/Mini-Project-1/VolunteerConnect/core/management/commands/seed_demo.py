import os
import secrets
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Event, Membership, Organization, Profile, Shift, Signup, Zone

User = get_user_model()


class Command(BaseCommand):
    help = "Create synthetic demo organisations, zones, users, memberships, events, shifts and signups."

    def handle(self, *args, **options):
        # Allow seeding only when explicitly enabled via environment variable.
        # This prevents accidental demo data creation on production databases.
        run_demo_seed = os.environ.get("RUN_DEMO_SEED", "").lower() in {"1", "true", "yes"}
        if not run_demo_seed:
            self.stdout.write("Demo seeding disabled. Set RUN_DEMO_SEED=true to enable.")
            return

        password = os.environ.get("DEMO_PASSWORD", "").strip()
        generated = False
        if not password:
            # Only generate a password if one is actually needed (e.g., no existing users).
            # In production, always set DEMO_PASSWORD in the environment instead.
            password = secrets.token_urlsafe(12)
            generated = True

        orgs = self._create_organizations()
        zones = self._create_zones(orgs)
        users = self._create_users(orgs, zones, password)
        events = self._create_events(orgs, zones)
        shifts = self._create_shifts(events, zones)
        self._create_signups(users, shifts)

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write("")
        self.stdout.write("Synthetic demo organisations:")
        self.stdout.write("  legacy        / Legacy Demo Organisation (Active)")
        self.stdout.write("  community-aid / Community Aid Network (Active)")
        self.stdout.write("")
        self.stdout.write("Synthetic demo accounts:")
        self.stdout.write("  admin       / platform administrator")
        self.stdout.write("  owner1      / organisation owner (Legacy Demo Organisation)")
        self.stdout.write("  organizer1  / organizer (Legacy Demo Organisation)")
        self.stdout.write("  lead_north  / zone lead, North (Legacy Demo Organisation)")
        self.stdout.write("  lead_south  / zone lead, South (Legacy Demo Organisation)")
        for number in range(1, 7):
            suffix = " (unapproved)" if number == 6 else ""
            self.stdout.write(f"  vol{number}        / volunteer{suffix} (Legacy Demo Organisation)")
        self.stdout.write("  organizer2  / organizer (Community Aid Network)")
        self.stdout.write("  vol_aid     / volunteer (Community Aid Network)")
        self.stdout.write("")
        if generated:
            self.stdout.write(
                self.style.WARNING(
                    "Generated demo password (shown once; set DEMO_PASSWORD to make it reproducible):"
                )
            )
        else:
            self.stdout.write("Demo password (from DEMO_PASSWORD):")
        self.stdout.write(f"  {password}")
        self.stdout.write("")
        self.stdout.write(
            f"Created/updated {len(orgs)} organisations, {len(zones)} zones, "
            f"{len(users)} users, {len(events)} events, {len(shifts)} shifts."
        )

    def _create_organizations(self):
        specs = [
            (
                "legacy",
                "Legacy Demo Organisation",
                "Community hub coordinating neighbourhood cleanups and food bank shifts.",
            ),
            (
                "community-aid",
                "Community Aid Network",
                "Independent partner organisation running Westside outreach programs.",
            ),
        ]
        orgs = {}
        for slug, name, description in specs:
            org, _ = Organization.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "description": description,
                    "status": Organization.Status.ACTIVE,
                },
            )
            orgs[slug] = org
        return orgs

    def _create_zones(self, orgs):
        specs = [
            ("North", orgs["legacy"], "Northside community hub and cleanup sites."),
            ("South", orgs["legacy"], "Southside food bank and delivery routes."),
            ("Central", orgs["legacy"], "Central information desk and supply runs."),
            ("Westside", orgs["community-aid"], "Westside outreach and shelter support."),
        ]
        zones = {}
        for name, org, description in specs:
            zone, _ = Zone.objects.update_or_create(
                name=name,
                defaults={
                    "organization": org,
                    "description": description,
                    "is_active": True,
                },
            )
            zones[name] = zone
        return zones

    def _create_users(self, orgs, zones, password):
        specs = [
            ("admin", "Ada", "Admin", Profile.Role.ADMIN, None, True, True, True, None, None),
            ("owner1", "Olivia", "Owner", Profile.Role.OWNER, None, True, False, False, orgs["legacy"], Membership.Role.OWNER),
            ("organizer1", "Omar", "Organizer", Profile.Role.ORGANIZER, None, True, False, False, orgs["legacy"], Membership.Role.ORGANIZER),
            ("lead_north", "Nina", "North", Profile.Role.ZONE_LEAD, zones["North"], True, False, False, orgs["legacy"], Membership.Role.ZONE_LEAD),
            ("lead_south", "Sam", "South", Profile.Role.ZONE_LEAD, zones["South"], True, False, False, orgs["legacy"], Membership.Role.ZONE_LEAD),
            ("vol1", "Vera", "One", Profile.Role.VOLUNTEER, None, True, False, False, orgs["legacy"], Membership.Role.VOLUNTEER),
            ("vol2", "Vik", "Two", Profile.Role.VOLUNTEER, None, True, False, False, orgs["legacy"], Membership.Role.VOLUNTEER),
            ("vol3", "Vani", "Three", Profile.Role.VOLUNTEER, None, True, False, False, orgs["legacy"], Membership.Role.VOLUNTEER),
            ("vol4", "Vihaan", "Four", Profile.Role.VOLUNTEER, None, True, False, False, orgs["legacy"], Membership.Role.VOLUNTEER),
            ("vol5", "Veda", "Five", Profile.Role.VOLUNTEER, None, True, False, False, orgs["legacy"], Membership.Role.VOLUNTEER),
            ("vol6", "Vivek", "Six", Profile.Role.VOLUNTEER, None, False, False, False, orgs["legacy"], Membership.Role.VOLUNTEER),
            ("organizer2", "Maya", "Aid", Profile.Role.ORGANIZER, None, True, False, False, orgs["community-aid"], Membership.Role.ORGANIZER),
            ("vol_aid", "Aria", "Aid", Profile.Role.VOLUNTEER, None, True, False, False, orgs["community-aid"], Membership.Role.VOLUNTEER),
        ]
        users = {}
        for username, first, last, role, zone, approved, is_staff, is_superuser, org, m_role in specs:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "email": f"{username}@example.test",
                },
            )
            user.first_name = first
            user.last_name = last
            user.email = f"{username}@example.test"
            user.is_staff = is_staff
            user.is_superuser = is_superuser
            # Only set password if user was just created; preserve existing passwords.
            if created:
                user.set_password(password)
            user.save()

            profile, _ = Profile.objects.get_or_create(user=user)
            profile.role = role
            profile.zone = zone
            profile.approved = approved
            profile.phone = ""
            profile.save()

            if org is not None and m_role is not None:
                Membership.objects.update_or_create(
                    user=user,
                    organization=org,
                    defaults={"role": m_role, "status": Membership.Status.ACTIVE},
                )
            users[username] = user

        zones["North"].lead = users["lead_north"]
        zones["North"].save(update_fields=["lead", "updated_at"])
        zones["South"].lead = users["lead_south"]
        zones["South"].save(update_fields=["lead", "updated_at"])
        return users

    def _create_events(self, orgs, zones):
        base = timezone.localtime(timezone.now()).date() + timedelta(days=1)
        cleanup_start = self._at(base, 8, 0)
        cleanup_end = self._at(base, 15, 0)
        drive_start = self._at(base + timedelta(days=1), 9, 0)
        drive_end = self._at(base + timedelta(days=1), 15, 0)
        aid_start = self._at(base + timedelta(days=2), 10, 0)
        aid_end = self._at(base + timedelta(days=2), 14, 0)

        cleanup, _ = Event.objects.update_or_create(
            zone=zones["North"],
            title="Community Cleanup",
            defaults={
                "organization": orgs["legacy"],
                "description": "Northside cleanup and sorting day.",
                "starts_at": cleanup_start,
                "ends_at": cleanup_end,
                "status": Event.Status.PUBLISHED,
                "is_public": True,
            },
        )
        drive, _ = Event.objects.update_or_create(
            zone=zones["South"],
            title="Food Drive",
            defaults={
                "organization": orgs["legacy"],
                "description": "Southside food collection, packing and delivery.",
                "starts_at": drive_start,
                "ends_at": drive_end,
                "status": Event.Status.PUBLISHED,
                "is_public": True,
            },
        )
        outreach, _ = Event.objects.update_or_create(
            zone=zones["Westside"],
            title="Westside Supply Outreach",
            defaults={
                "organization": orgs["community-aid"],
                "description": "Private partner outreach coordination for Community Aid Network.",
                "starts_at": aid_start,
                "ends_at": aid_end,
                "status": Event.Status.PUBLISHED,
                "is_public": False,
            },
        )
        return {"cleanup": cleanup, "drive": drive, "outreach": outreach}

    def _create_shifts(self, events, zones):
        base = timezone.localtime(timezone.now()).date() + timedelta(days=1)
        specs = [
            # event, zone, title, day_offset, start hour, end hour, capacity
            ("cleanup", "North", "Cleanup setup", 0, 8, 10, 5),
            ("cleanup", "North", "Cleanup sorting", 0, 9, 11, 3),
            ("cleanup", "North", "Cleanup lunch", 0, 11, 13, 4),
            ("cleanup", "North", "Cleanup wrap", 0, 13, 15, 2),
            ("drive", "South", "Food drive intake", 1, 9, 11, 6),
            ("drive", "South", "Food drive packing", 1, 10, 12, 3),
            ("drive", "South", "Food drive delivery", 1, 12, 14, 1),
            ("cleanup", "North", "Supply checkpoint", 0, 10, 12, 2),
            ("drive", "South", "Info desk AM", 1, 9, 12, 2),
            ("drive", "South", "Info desk PM", 1, 12, 15, 2),
            ("outreach", "Westside", "Westside kit prep", 2, 10, 13, 4),
        ]
        shifts = {}
        for event_key, zone_name, title, day_offset, start_hour, end_hour, capacity in specs:
            event = events[event_key]
            shift, _ = Shift.objects.update_or_create(
                event=event,
                title=title,
                defaults={
                    "zone": zones[zone_name],
                    "starts_at": self._at(base + timedelta(days=day_offset), start_hour, 0),
                    "ends_at": self._at(base + timedelta(days=day_offset), end_hour, 0),
                    "capacity": capacity,
                    "status": Shift.Status.PUBLISHED,
                },
            )
            shifts[title] = shift
        return shifts

    def _create_signups(self, users, shifts):
        now = timezone.now()
        organizer = users["organizer1"]
        specs = [
            ("vol1", "Cleanup setup", Signup.Status.APPROVED),
            ("vol2", "Cleanup setup", Signup.Status.APPROVED),
            ("vol3", "Cleanup setup", Signup.Status.PENDING),
            ("vol4", "Food drive delivery", Signup.Status.APPROVED),
            ("vol5", "Food drive intake", Signup.Status.PENDING),
        ]
        for username, shift_title, status in specs:
            shift = shifts[shift_title]
            signup, _ = Signup.objects.update_or_create(
                volunteer=users[username],
                shift=shift,
                defaults={
                    "status": status,
                    "request_token": f"seed-{username}-{shift.id}",
                    "approved_at": now if status == Signup.Status.APPROVED else None,
                    "decided_by": organizer if status == Signup.Status.APPROVED else None,
                },
            )
            signup.save()

    @staticmethod
    def _at(day, hour, minute):
        naive = datetime.combine(day, time(hour=hour, minute=minute))
        return timezone.make_aware(naive, timezone.get_current_timezone())
