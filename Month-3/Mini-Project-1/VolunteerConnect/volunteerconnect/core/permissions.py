"""Server-side authorization helpers.

Views and services both call these helpers. A hidden button is never treated as a
permission check.

Permissions are now organization-scoped via Membership. Platform admins (superusers)
have access to all organizations.
"""

from .exceptions import AuthenticationRequiredError, PermissionDeniedError, UnapprovedVolunteerError
from .models import Membership, Organization, Profile


def get_profile(user):
    if not user or not getattr(user, "is_authenticated", False):
        raise AuthenticationRequiredError()
    try:
        return user.profile
    except Profile.DoesNotExist as exc:
        raise PermissionDeniedError("Your user profile is missing.") from exc


def get_user_membership_in_org(user, organization):
    """Get active membership for user in organization."""
    if not user or not user.is_authenticated:
        return None
    if isinstance(organization, Organization):
        org_id = organization.pk
    else:
        org_id = organization
    return Membership.objects.filter(
        user=user,
        organization_id=org_id,
        status=Membership.Status.ACTIVE,
    ).first()


def is_platform_admin(user):
    """Platform admin (superuser) has access to everything."""
    return bool(user and getattr(user, "is_authenticated", False) and user.is_superuser)


def is_org_member(user, organization):
    """Check if user has any active membership in organization."""
    return get_user_membership_in_org(user, organization) is not None


def get_user_role_in_org(user, organization):
    """Get user's role in organization, or None."""
    membership = get_user_membership_in_org(user, organization)
    return membership.role if membership else None


def is_org_owner(user, organization):
    membership = get_user_membership_in_org(user, organization)
    return membership and membership.role == Membership.Role.OWNER


def is_org_admin(user, organization):
    membership = get_user_membership_in_org(user, organization)
    return membership and membership.role in {Membership.Role.OWNER, Membership.Role.ADMIN}


def is_org_owner_or_admin(user, organization=None):
    """Check if user can manage an organisation (platform admin, owner, admin, or organizer)."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if is_platform_admin(user):
        return True
    allowed_roles = {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.ORGANIZER,
    }
    if organization is not None:
        membership = get_user_membership_in_org(user, organization)
        return bool(membership and membership.role in allowed_roles)
    return user.memberships.filter(
        status=Membership.Status.ACTIVE,
        role__in=allowed_roles,
    ).exists()


def is_org_organizer(user, organization):
    membership = get_user_membership_in_org(user, organization)
    return membership and membership.role in {Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.ORGANIZER}


def is_org_zone_lead(user, organization):
    membership = get_user_membership_in_org(user, organization)
    return membership and membership.role in {Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.ORGANIZER, Membership.Role.ZONE_LEAD}


def is_org_coordinator(user, organization):
    """Can manage shifts/attendance in organization."""
    membership = get_user_membership_in_org(user, organization)
    return membership and membership.is_coordinator


def can_manage_organization(user, organization):
    """Can manage organization settings, memberships."""
    if is_platform_admin(user):
        return True
    return is_org_admin(user, organization)


def can_manage_events(user, organization):
    """Can create/edit events in organization."""
    if is_platform_admin(user):
        return True
    return is_org_organizer(user, organization)


def can_manage_zones(user, organization):
    """Can create/edit zones in organization."""
    if is_platform_admin(user):
        return True
    return is_org_zone_lead(user, organization)


def can_manage_shift(user, shift):
    """Can approve/reject signups, manage attendance for this shift."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if is_platform_admin(user):
        return True
    organization = shift.organization
    membership = get_user_membership_in_org(user, organization)
    if not membership:
        return False
    if membership.role in {Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.ORGANIZER}:
        return True
    if membership.role == Membership.Role.ZONE_LEAD:
        # Zone leads can only manage shifts in their own zone (checked via profile.zone or zone.lead)
        profile = get_profile(user)
        if (profile.zone_id is not None and shift.zone_id == profile.zone_id) or shift.zone.lead_id == user.id:
            return True
        return False
    return False


def require_shift_manager(user, shift):
    if not can_manage_shift(user, shift):
        raise PermissionDeniedError(
            "Only an organizer, administrator or the zone lead for this zone can do that."
        )
    return get_profile(user)


def require_org_organizer_or_admin(user, organization):
    if is_platform_admin(user):
        return get_profile(user)
    membership = get_user_membership_in_org(user, organization)
    if not membership or membership.role not in {Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.ORGANIZER}:
        raise PermissionDeniedError("Only an organizer or administrator can do that.")
    return get_profile(user)


def require_org_admin(user, organization):
    if is_platform_admin(user):
        return get_profile(user)
    membership = get_user_membership_in_org(user, organization)
    if not membership or membership.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
        raise PermissionDeniedError("Only an organization admin can do that.")
    return get_profile(user)


def require_org_member(user, organization):
    """Require user to be an active member of the organization."""
    if is_platform_admin(user):
        return get_profile(user)
    membership = get_user_membership_in_org(user, organization)
    if not membership:
        raise PermissionDeniedError("You are not a member of this organization.")
    return get_profile(user)


def require_volunteer(user, organization=None):
    """Require user to be a volunteer (platform-level check)."""
    profile = get_profile(user)
    # For signup, user needs to be a volunteer in at least one org or have platform volunteer profile
    # The actual org membership check happens in signup_for_shift service
    if not profile.approved:
        raise UnapprovedVolunteerError()
    return profile


def require_signup_actor(user, signup):
    """Allow the volunteer themselves, or a coordinator responsible for the shift."""
    if user.id == signup.volunteer_id:
        return get_profile(user)
    return require_shift_manager(user, signup.shift)


def require_attendance_manager(user, shift):
    return require_shift_manager(user, shift)


def can_manage_all_zones(user):
    """Check if user can manage zones across their organization(s) (platform admin, owner, admin, or organizer)."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if is_platform_admin(user):
        return True
    if user.memberships.filter(
        status=Membership.Status.ACTIVE,
        role__in={Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.ORGANIZER},
    ).exists():
        return True
    profile = get_profile(user)
    return profile.role in {
        Profile.Role.ORGANIZER,
        Profile.Role.ADMIN,
        Profile.Role.OWNER,
    }


def is_coordinator(user):
    """Check if user has coordinator role (owner, admin, organizer, or zone lead)."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if is_platform_admin(user):
        return True
    coordinator_roles = {
        Membership.Role.OWNER,
        Membership.Role.ADMIN,
        Membership.Role.ORGANIZER,
        Membership.Role.ZONE_LEAD,
    }
    if user.memberships.filter(
        status=Membership.Status.ACTIVE,
        role__in=coordinator_roles,
    ).exists():
        return True
    try:
        profile = get_profile(user)
    except PermissionDeniedError:
        return False
    return profile.role in {
        Profile.Role.ORGANIZER,
        Profile.Role.ADMIN,
        Profile.Role.OWNER,
        Profile.Role.ZONE_LEAD,
    }


def get_coordinator_organizations(user):
    """Get organisations where user has an active coordinator role."""
    if not user or not getattr(user, "is_authenticated", False):
        return Organization.objects.none()
    if is_platform_admin(user):
        return Organization.objects.all()
    return Organization.objects.filter(
        memberships__user=user,
        memberships__status=Membership.Status.ACTIVE,
        memberships__role__in={
            Membership.Role.OWNER,
            Membership.Role.ADMIN,
            Membership.Role.ORGANIZER,
            Membership.Role.ZONE_LEAD,
        },
    ).distinct()


def get_organizer_organizations(user):
    """Get organisations where user has an active owner, admin, or organizer role."""
    if not user or not getattr(user, "is_authenticated", False):
        return Organization.objects.none()
    if is_platform_admin(user):
        return Organization.objects.all()
    return Organization.objects.filter(
        memberships__user=user,
        memberships__status=Membership.Status.ACTIVE,
        memberships__role__in={
            Membership.Role.OWNER,
            Membership.Role.ADMIN,
            Membership.Role.ORGANIZER,
        },
    ).distinct()


def get_user_organizations(user):
    """Get all organizations where user has active membership."""
    if not user or not user.is_authenticated:
        return Organization.objects.none()
    if is_platform_admin(user):
        return Organization.objects.all()
    return Organization.objects.filter(
        memberships__user=user,
        memberships__status=Membership.Status.ACTIVE,
    ).distinct()


def filter_queryset_by_user_orgs(user, queryset, org_field="organization"):
    """Filter a queryset to only include objects from user's organizations."""
    if is_platform_admin(user):
        return queryset
    user_orgs = get_user_organizations(user)
    return queryset.filter(**{f"{org_field}__in": user_orgs})