import uuid
from datetime import datetime
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_slug
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Max, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from . import services
from .exceptions import (
    AuthenticationRequiredError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
)
from .forms import AnnouncementForm, CapacityForm
from .models import (
    Announcement,
    Attendance,
    AuditLog,
    Event,
    Membership,
    Organization,
    Profile,
    Shift,
    Signup,
    Zone,
)
from .permissions import (
    can_manage_all_zones,
    can_manage_shift,
    get_coordinator_organizations,
    get_organizer_organizations,
    get_profile,
    get_user_membership_in_org,
    get_user_organizations,
    is_coordinator,
    is_org_owner,
    is_org_owner_or_admin,
    is_platform_admin,
    require_org_organizer_or_admin,
)


def coordinator_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        try:
            allowed = is_coordinator(request.user)
        except DomainError:
            allowed = False
        if not allowed:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper


def organizer_or_admin_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        try:
            allowed = can_manage_all_zones(request.user)
        except DomainError:
            allowed = False
        if not allowed:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper


def _published_shifts():
    return (
        Shift.objects.filter(
            status=Shift.Status.PUBLISHED,
            starts_at__gte=timezone.now(),
        )
        .select_related("zone", "event")
        .annotate(
            approved_count=Count(
                "signups",
                filter=Q(signups__status=Signup.Status.APPROVED),
                distinct=True,
            ),
            pending_count=Count(
                "signups",
                filter=Q(signups__status=Signup.Status.PENDING),
                distinct=True,
            ),
        )
        .order_by("starts_at", "title")
    )


def _audit_queryset(profile):
    queryset = AuditLog.objects.select_related("actor", "organization")
    if is_platform_admin(profile.user):
        return queryset
    coord_orgs = get_coordinator_organizations(profile.user)
    if profile.role == Profile.Role.ZONE_LEAD and profile.zone_id and not get_organizer_organizations(profile.user).exists():
        shift_ids = [
            str(value)
            for value in Shift.objects.filter(zone_id=profile.zone_id).values_list(
                "id", flat=True
            )
        ]
        signup_ids = [
            str(value)
            for value in Signup.objects.filter(
                shift__zone_id=profile.zone_id
            ).values_list("id", flat=True)
        ]
        queryset = queryset.filter(
            Q(target_type="Shift", target_id__in=shift_ids)
            | Q(target_type="Signup", target_id__in=signup_ids)
        )
    elif coord_orgs.exists():
        queryset = queryset.filter(organization__in=coord_orgs)
    else:
        queryset = queryset.none()
    return queryset


def _parse_datetime_local(value):
    dt = datetime.fromisoformat(value)
    if timezone.is_naive(dt):
        return timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _require_org_manager(user, organisation):
    try:
        return require_org_organizer_or_admin(user, organisation)
    except DomainError as exc:
        raise PermissionDenied(str(exc)) from exc


def _handle_domain_error(request, exc):
    if isinstance(exc, PermissionDeniedError):
        raise PermissionDenied(str(exc))
    if isinstance(exc, NotFoundError):
        raise Http404(str(exc))
    messages.error(request, str(exc))


def _safe_redirect(request, default_name):
    """Redirect to a validated POST `next` path, or a named default."""
    target = (request.POST.get("next") or "").strip()
    if target and url_has_allowed_host_and_scheme(
        target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(target)
    return redirect(default_name)


def _announcements_for(profile):
    queryset = Announcement.objects.filter(is_public=True).select_related("zone", "event", "organization")
    if is_platform_admin(profile.user):
        return queryset
    user_orgs = get_user_organizations(profile.user)
    if user_orgs.exists():
        queryset = queryset.filter(Q(organization__isnull=True) | Q(organization__in=user_orgs))
    if profile.role == Profile.Role.ZONE_LEAD and profile.zone_id:
        queryset = queryset.filter(
            Q(zone__isnull=True) | Q(zone_id=profile.zone_id)
        )
    return queryset


def home(request):
    """Landing page: public visitors see introduction; authenticated users go to their dashboard."""
    if request.user.is_authenticated:
        if is_coordinator(request.user):
            return redirect("core:dashboard")
        return redirect("core:my_schedule")

    shifts = list(
        _published_shifts()
        .filter(
            event__is_public=True,
            event__status=Event.Status.PUBLISHED,
            event__organization__status=Organization.Status.ACTIVE,
        )[:6]
    )
    for shift in shifts:
        shift.vacancies = max(shift.capacity - shift.approved_count, 0)

    organisations = list(
        Organization.objects.filter(status=Organization.Status.ACTIVE).order_by("name")[:6]
    )
    return render(
        request,
        "core/landing.html",
        {"shifts": shifts, "organisations": organisations},
    )


@require_GET
def shift_list(request):
    queryset = _published_shifts()
    profile = None

    if request.user.is_authenticated:
        profile = get_profile(request.user)
        org_orgs = get_organizer_organizations(request.user)

        if is_platform_admin(request.user):
            pass
        elif profile.role == Profile.Role.ZONE_LEAD and profile.zone_id and not org_orgs.exists():
            queryset = queryset.filter(zone_id=profile.zone_id)
        elif profile.role in {
            Profile.Role.ORGANIZER,
            Profile.Role.ADMIN,
            Profile.Role.OWNER,
        } or org_orgs.exists():
            if org_orgs.exists():
                queryset = queryset.filter(
                    Q(event__organization__in=org_orgs)
                    | Q(
                        event__is_public=True,
                        event__status=Event.Status.PUBLISHED,
                        event__organization__status=Organization.Status.ACTIVE,
                    )
                )
            else:
                queryset = queryset.filter(
                    event__is_public=True,
                    event__status=Event.Status.PUBLISHED,
                )
        else:
            queryset = queryset.filter(
                event__is_public=True,
                event__status=Event.Status.PUBLISHED,
            )
    else:
        queryset = queryset.filter(
            event__is_public=True,
            event__status=Event.Status.PUBLISHED,
            event__organization__status=Organization.Status.ACTIVE,
        )

    query = request.GET.get("q", "").strip()
    zone_id = request.GET.get("zone", "").strip()
    has_vacancy = request.GET.get("has_vacancy", "").strip()

    if query:
        queryset = queryset.filter(
            Q(title__icontains=query)
            | Q(event__title__icontains=query)
            | Q(zone__name__icontains=query)
        )
    if zone_id.isdigit():
        queryset = queryset.filter(zone_id=int(zone_id))
    if has_vacancy in {"1", "true", "yes"}:
        queryset = queryset.filter(approved_count__lt=F("capacity"))
    elif has_vacancy in {"0", "false", "no"}:
        queryset = queryset.filter(approved_count__gte=F("capacity"))

    shifts = list(queryset)
    shift_ids = [shift.id for shift in shifts]
    my_signups = {}
    if request.user.is_authenticated:
        my_signups = {
            signup.shift_id: signup
            for signup in Signup.objects.filter(
                volunteer=request.user,
                shift_id__in=shift_ids,
                status__in=Signup.ACTIVE_STATUSES,
            )
        }

    for shift in shifts:
        shift.vacancies = max(shift.capacity - shift.approved_count, 0)
        shift.my_signup = my_signups.get(shift.id)
        shift.signup_token = uuid.uuid4().hex

    return render(
        request,
        "core/shift_list.html",
        {
            "profile": profile,
            "shifts": shifts,
            "zones": Zone.objects.filter(is_active=True).order_by("name"),
            "filters": {"q": query, "zone": zone_id, "has_vacancy": has_vacancy},
        },
    )


@require_GET
def shift_detail(request, shift_id):
    shift = _published_shifts().filter(pk=shift_id).first()
    if shift is None:
        raise Http404("Shift not found.")

    profile = None
    can_view = False
    if request.user.is_authenticated:
        profile = get_profile(request.user)
        user_orgs = get_user_organizations(request.user)
        org_orgs = get_organizer_organizations(request.user)

        if is_platform_admin(request.user):
            can_view = True
        elif profile.role == Profile.Role.ZONE_LEAD and profile.zone_id and not org_orgs.exists():
            can_view = shift.zone_id == profile.zone_id
        elif org_orgs.exists() and shift.event.organization in org_orgs:
            can_view = True
        elif profile.role == Profile.Role.VOLUNTEER:
            # Volunteers can only view shift detail in organisations they belong to.
            if user_orgs.filter(pk=shift.event.organization_id).exists():
                can_view = True
        elif user_orgs.filter(pk=shift.event.organization_id).exists():
            can_view = True
    else:
        can_view = bool(
            shift.event.is_public
            and shift.event.status == Event.Status.PUBLISHED
            and shift.event.organization.status == Organization.Status.ACTIVE
        )

    if not can_view:
        raise PermissionDenied

    shift.vacancies = max(shift.capacity - shift.approved_count, 0)
    shift.signup_token = uuid.uuid4().hex

    can_manage = can_manage_shift(request.user, shift)
    signups = []
    my_signup = None
    if request.user.is_authenticated:
        if can_manage:
            signups = list(
                Signup.objects.filter(shift=shift)
                .select_related("volunteer", "decided_by")
                .order_by("status", "created_at")
            )
            attendance_by_signup = {
                attendance.signup_id: attendance
                for attendance in Attendance.objects.filter(signup__shift=shift)
            }
            for signup in signups:
                signup.attendance_record = attendance_by_signup.get(signup.id)
        my_signup = Signup.objects.filter(
            shift=shift,
            volunteer=request.user,
            status__in=Signup.ACTIVE_STATUSES,
        ).first()

    membership = (
        get_user_membership_in_org(request.user, shift.organization)
        if request.user.is_authenticated
        else None
    )
    is_volunteer = bool(
        request.user.is_authenticated
        and not can_manage
        and (
            (membership and membership.role == Membership.Role.VOLUNTEER)
            or (profile and profile.role == Profile.Role.VOLUNTEER)
        )
    )

    return render(
        request,
        "core/shift_detail.html",
        {
            "profile": profile,
            "shift": shift,
            "can_manage": can_manage,
            "signups": signups if can_manage else None,
            "my_signup": my_signup,
            "is_volunteer": is_volunteer,
        },
    )


@login_required
@require_GET
def my_schedule(request):
    profile = get_profile(request.user)
    signups = (
        Signup.objects.filter(volunteer=request.user)
        .select_related("shift", "shift__zone", "shift__event", "decided_by")
        .order_by("shift__starts_at", "-created_at")
    )
    return render(
        request,
        "core/my_schedule.html",
        {"profile": profile, "signups": signups},
    )


@login_required
@require_POST
def signup_shift(request, shift_id):
    request_token = request.POST.get("request_token", "").strip()
    try:
        services.signup_for_shift(request.user, shift_id, request_token)
        messages.success(request, "Signup request sent. A coordinator will review it.")
    except DomainError as exc:
        _handle_domain_error(request, exc)
    return _safe_redirect(request, "core:shifts")


@login_required
@require_POST
def withdraw_signup(request, signup_id):
    try:
        services.withdraw_signup(request.user, signup_id)
        messages.success(request, "Signup withdrawn.")
    except DomainError as exc:
        _handle_domain_error(request, exc)
    return _safe_redirect(request, "core:shifts")


@coordinator_required
@require_GET
def dashboard(request):
    profile = get_profile(request.user)
    queryset = _published_shifts()
    coord_orgs = get_coordinator_organizations(request.user)
    org_orgs = get_organizer_organizations(request.user)

    if not is_platform_admin(request.user):
        if profile.role == Profile.Role.ZONE_LEAD and profile.zone_id and not org_orgs.exists():
            queryset = queryset.filter(zone_id=profile.zone_id)
        else:
            queryset = queryset.filter(event__organization__in=coord_orgs)

    shifts = list(queryset)
    for shift in shifts:
        shift.vacancies = max(shift.capacity - shift.approved_count, 0)
    shift_ids = [shift.id for shift in shifts]

    pending = Signup.objects.filter(
        status=Signup.Status.PENDING,
        shift_id__in=shift_ids,
    ).select_related("volunteer", "shift", "shift__zone").order_by("created_at")
    needs_reassignment = Signup.objects.filter(
        status=Signup.Status.NEEDS_REASSIGNMENT,
        shift_id__in=shift_ids,
    ).select_related("volunteer", "shift", "shift__zone").order_by("created_at")

    announcements = _announcements_for(profile)

    return render(
        request,
        "core/dashboard.html",
        {
            "profile": profile,
            "shifts": shifts,
            "pending": pending,
            "needs_reassignment": needs_reassignment,
            "announcements": announcements[:5],
            "audit_rows": _audit_queryset(profile)[:20],
            "announcement_form": AnnouncementForm(),
            "can_manage_all": can_manage_all_zones(request.user),
            "managed_orgs": org_orgs.order_by("name"),
        },
    )


@coordinator_required
@require_POST
def approve_signup(request, signup_id):
    try:
        services.approve_signup(request.user, signup_id)
        messages.success(request, "Signup approved.")
    except DomainError as exc:
        _handle_domain_error(request, exc)
    return _safe_redirect(request, "core:dashboard")


@coordinator_required
@require_POST
def reject_signup(request, signup_id):
    try:
        services.reject_signup(request.user, signup_id, request.POST.get("reason", ""))
        messages.success(request, "Signup rejected.")
    except DomainError as exc:
        _handle_domain_error(request, exc)
    return _safe_redirect(request, "core:dashboard")


@coordinator_required
@require_POST
def promote_signup(request, signup_id):
    try:
        services.promote_signup(request.user, signup_id)
        messages.success(request, "Signup restored to approved.")
    except DomainError as exc:
        _handle_domain_error(request, exc)
    return _safe_redirect(request, "core:dashboard")


@coordinator_required
@require_POST
def mark_attendance(request, signup_id):
    action = (request.POST.get("action") or "check_in").strip()
    try:
        attendance = Attendance.objects.filter(signup_id=signup_id).first()
        if action == "check_out":
            if attendance is None or attendance.checked_in_at is None:
                messages.error(request, "Check in before checking out.")
            else:
                services.mark_attendance(
                    request.user,
                    signup_id,
                    checked_in_at=attendance.checked_in_at,
                    checked_out_at=timezone.now(),
                )
                messages.success(request, "Check-out recorded.")
        else:
            services.mark_attendance(request.user, signup_id)
            messages.success(request, "Check-in recorded.")
    except DomainError as exc:
        _handle_domain_error(request, exc)
    return _safe_redirect(request, "core:dashboard")


@organizer_or_admin_required
@require_POST
def change_capacity(request, shift_id):
    form = CapacityForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Capacity must be a whole number of zero or more.")
        return _safe_redirect(request, "core:dashboard")
    try:
        services.change_capacity(
            request.user,
            shift_id,
            form.cleaned_data["new_capacity"],
        )
        messages.success(request, "Capacity updated.")
    except DomainError as exc:
        _handle_domain_error(request, exc)
    return _safe_redirect(request, "core:dashboard")


@organizer_or_admin_required
@require_POST
def post_announcement(request):
    form = AnnouncementForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Announcement title and body are required.")
        return _safe_redirect(request, "core:dashboard")
    try:
        services.post_announcement(
            request.user,
            form.cleaned_data["title"],
            form.cleaned_data["body"],
        )
        messages.success(request, "Announcement posted.")
    except DomainError as exc:
        _handle_domain_error(request, exc)
    return _safe_redirect(request, "core:dashboard")


@login_required
@require_GET
def announcement_list(request):
    profile = get_profile(request.user)
    return render(
        request,
        "core/announcements.html",
        {
            "profile": profile,
            "announcements": _announcements_for(profile)[:50],
            "announcement_form": AnnouncementForm(),
            "can_post": can_manage_all_zones(request.user),
        },
    )


@organizer_or_admin_required
@require_GET
def audit_log(request):
    profile = get_profile(request.user)
    return render(
        request,
        "core/audit.html",
        {"profile": profile, "audit_rows": _audit_queryset(profile)[:100]},
    )


@require_GET
def api_state(request):
    if not request.user.is_authenticated:
        return JsonResponse(
            {"error": "authentication_required", "message": "Please log in."},
            status=401,
        )
    try:
        profile = get_profile(request.user)
    except AuthenticationRequiredError:
        return JsonResponse(
            {"error": "authentication_required", "message": "Please log in."},
            status=401,
        )
    except PermissionDeniedError as exc:
        return JsonResponse(
            {"error": "permission_denied", "message": str(exc)},
            status=403,
        )

    queryset = _published_shifts()
    coord_orgs = get_coordinator_organizations(request.user)
    org_orgs = get_organizer_organizations(request.user)

    if is_platform_admin(request.user):
        pass
    elif profile.role == Profile.Role.ZONE_LEAD and profile.zone_id and not org_orgs.exists():
        queryset = queryset.filter(zone_id=profile.zone_id)
    elif org_orgs.exists():
        queryset = queryset.filter(
            Q(event__organization__in=org_orgs)
            | Q(event__is_public=True, event__status=Event.Status.PUBLISHED)
        )
    else:
        queryset = queryset.filter(event__is_public=True, event__status=Event.Status.PUBLISHED)

    shifts = [
        {
            "id": shift.id,
            "title": shift.title,
            "event": shift.event.title,
            "zone": shift.zone.name,
            "starts_at": shift.starts_at.isoformat(),
            "ends_at": shift.ends_at.isoformat(),
            "capacity": shift.capacity,
            "approved_count": shift.approved_count,
            "pending_count": shift.pending_count,
            "vacancies": max(shift.capacity - shift.approved_count, 0),
        }
        for shift in queryset
    ]

    announcements = _announcements_for(profile)
    announcements = [
        {
            "id": announcement.id,
            "title": announcement.title,
            "body": announcement.body,
            "zone": announcement.zone.name if announcement.zone else None,
            "created_at": announcement.created_at.isoformat(),
        }
        for announcement in announcements[:10]
    ]

    last_change = AuditLog.objects.aggregate(last=Max("created_at"))["last"]
    my_signups = [
        {
            "id": s.id,
            "shift_id": s.shift_id,
            "status": s.status,
            "status_display": s.get_status_display(),
        }
        for s in Signup.objects.filter(volunteer=request.user).order_by("-created_at")[:50]
    ]
    data = {
        "server_time": timezone.now().isoformat(),
        "last_change": last_change.isoformat() if last_change else None,
        "shifts": shifts,
        "announcements": announcements,
        "my_signups": my_signups,
    }

    if is_coordinator(request.user):
        pending = Signup.objects.filter(status=Signup.Status.PENDING)
        needs = Signup.objects.filter(status=Signup.Status.NEEDS_REASSIGNMENT)
        if not is_platform_admin(request.user):
            if profile.role == Profile.Role.ZONE_LEAD and profile.zone_id and not org_orgs.exists():
                pending = pending.filter(shift__zone_id=profile.zone_id)
                needs = needs.filter(shift__zone_id=profile.zone_id)
            else:
                pending = pending.filter(shift__event__organization__in=coord_orgs)
                needs = needs.filter(shift__event__organization__in=coord_orgs)
        data["pending_count"] = pending.count()
        data["needs_reassignment_count"] = needs.count()

    return JsonResponse(data)


def org_list(request):
    """Public organisation listing page."""
    query = request.GET.get("q", "").strip()
    organisations = Organization.objects.filter(status=Organization.Status.ACTIVE).order_by("name")
    if query:
        organisations = organisations.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )
    return render(
        request,
        "core/org_list.html",
        {"organisations": organisations, "query": query},
    )


def org_detail(request, slug):
    """Public organisation detail page with its published events."""
    organisation = get_object_or_404(Organization, slug=slug, status=Organization.Status.ACTIVE)
    events = Event.objects.filter(
        organization=organisation,
        is_public=True,
        status=Event.Status.PUBLISHED,
    ).order_by("starts_at")
    shifts = list(
        _published_shifts()
        .filter(event__in=events)
        .order_by("starts_at", "title")
    )
    for shift in shifts:
        shift.vacancies = max(shift.capacity - shift.approved_count, 0)
    can_manage_org = (
        is_org_owner_or_admin(request.user, organisation)
        if request.user.is_authenticated
        else False
    )
    return render(
        request,
        "core/org_detail.html",
        {
            "organisation": organisation,
            "events": events,
            "shifts": shifts,
            "can_manage_org": can_manage_org,
        },
    )


@login_required
def org_create(request):
    """Allow authenticated users to create an organisation."""
    if request.method == "GET":
        return render(request, "core/org_create.html", {"form_data": {}})

    if request.method != "POST":
        return JsonResponse({"error": "POST method required"}, status=405)

    name = request.POST.get("name", "").strip()
    slug = request.POST.get("slug", "").strip().lower()
    description = request.POST.get("description", "").strip()
    form_data = {"name": name, "slug": slug, "description": description}

    if not name or not slug:
        messages.error(request, "Organisation name and slug are required.")
        return render(request, "core/org_create.html", {"form_data": form_data}, status=400)

    try:
        validate_slug(slug)
    except ValidationError:
        messages.error(request, "Slug can only contain letters, numbers, hyphens and underscores.")
        return render(request, "core/org_create.html", {"form_data": form_data}, status=400)

    if Organization.objects.filter(slug=slug).exists():
        messages.error(request, "An organisation with this slug already exists.")
        return render(request, "core/org_create.html", {"form_data": form_data}, status=400)

    with transaction.atomic():
        org = Organization.objects.create(
            name=name,
            slug=slug,
            description=description,
            status=Organization.Status.ACTIVE,
        )
        Membership.objects.create(
            user=request.user,
            organization=org,
            role=Membership.Role.OWNER,
            status=Membership.Status.ACTIVE,
        )
        AuditLog.objects.create(
            organization=org,
            actor=request.user,
            action="organization.create",
            target_type="Organization",
            target_id=str(org.pk),
            old_state=None,
            new_state={"name": org.name, "slug": org.slug, "status": org.status},
            result=AuditLog.Result.ACCEPTED,
        )

    messages.success(request, f"Organisation '{org.name}' created. You are now its owner.")
    return redirect("core:org_dashboard", org_slug=org.slug)


@login_required
def org_event_create(request, org_slug):
    """Allow organisers/owners to create an event in their organisation."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    _require_org_manager(request.user, organisation)

    zones = organisation.zones.filter(is_active=True).order_by("name")
    if request.method == "GET":
        return render(
            request,
            "core/event_create.html",
            {"organisation": organisation, "zones": zones, "form_data": {"is_public": True, "status": Event.Status.PUBLISHED}},
        )

    if request.method != "POST":
        return JsonResponse({"error": "POST method required"}, status=405)

    title = request.POST.get("title", "").strip()
    description = request.POST.get("description", "").strip()
    zone_id = request.POST.get("zone_id", "").strip()
    status_val = request.POST.get("status", Event.Status.PUBLISHED).strip()
    is_public = request.POST.get("is_public") in {"on", "true", "1", "yes"}
    starts_at_str = request.POST.get("starts_at", "").strip()
    ends_at_str = request.POST.get("ends_at", "").strip()

    form_data = {
        "title": title,
        "description": description,
        "zone_id": zone_id,
        "status": status_val,
        "is_public": is_public,
        "starts_at": starts_at_str,
        "ends_at": ends_at_str,
    }

    if not title:
        messages.error(request, "Event title is required.")
        return render(request, "core/event_create.html", {"organisation": organisation, "zones": zones, "form_data": form_data}, status=400)

    if status_val not in {Event.Status.DRAFT, Event.Status.PUBLISHED, Event.Status.CANCELLED}:
        status_val = Event.Status.PUBLISHED

    if not zone_id or not zone_id.isdigit():
        messages.error(request, "Please select a valid zone for this organisation.")
        return render(request, "core/event_create.html", {"organisation": organisation, "zones": zones, "form_data": form_data}, status=400)

    zone = Zone.objects.filter(pk=int(zone_id), organization=organisation).first()
    if zone is None:
        messages.error(request, "Selected zone does not belong to this organisation.")
        return render(request, "core/event_create.html", {"organisation": organisation, "zones": zones, "form_data": form_data}, status=400)

    if not starts_at_str or not ends_at_str:
        messages.error(request, "Start and end date/time are required.")
        return render(request, "core/event_create.html", {"organisation": organisation, "zones": zones, "form_data": form_data}, status=400)

    try:
        starts_at = _parse_datetime_local(starts_at_str)
        ends_at = _parse_datetime_local(ends_at_str)
    except (ValueError, TypeError):
        messages.error(request, "Invalid date/time format.")
        return render(request, "core/event_create.html", {"organisation": organisation, "zones": zones, "form_data": form_data}, status=400)

    if ends_at <= starts_at:
        messages.error(request, "Event end time must be after start time.")
        return render(request, "core/event_create.html", {"organisation": organisation, "zones": zones, "form_data": form_data}, status=400)

    event = Event.objects.create(
        title=title,
        description=description,
        zone=zone,
        starts_at=starts_at,
        ends_at=ends_at,
        status=status_val,
        organization=organisation,
        is_public=is_public,
    )
    AuditLog.objects.create(
        organization=organisation,
        actor=request.user,
        action="event.create",
        target_type="Event",
        target_id=str(event.pk),
        new_state={"title": event.title, "status": event.status, "is_public": event.is_public},
        result=AuditLog.Result.ACCEPTED,
    )
    messages.success(request, f"Event '{event.title}' created.")
    return redirect("core:org_dashboard", org_slug=organisation.slug)


@login_required
@require_GET
def org_dashboard(request, org_slug):
    """Organisation dashboard for owners and organisers."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    profile = _require_org_manager(request.user, organisation)

    zones = organisation.zones.all().order_by("name")
    events = organisation.events.select_related("zone").all().order_by("-starts_at")
    shifts = list(
        Shift.objects.filter(event__organization=organisation)
        .select_related("zone", "event")
        .annotate(
            approved_count=Count(
                "signups",
                filter=Q(signups__status=Signup.Status.APPROVED),
                distinct=True,
            ),
            pending_count=Count(
                "signups",
                filter=Q(signups__status=Signup.Status.PENDING),
                distinct=True,
            ),
        )
        .order_by("-starts_at")
    )
    for shift in shifts:
        shift.vacancies = max(shift.capacity - shift.approved_count, 0)

    pending_signups = Signup.objects.filter(
        shift__event__organization=organisation,
        status=Signup.Status.PENDING,
    ).select_related("volunteer", "shift", "shift__event").order_by("-created_at")
    announcements = organisation.announcements.filter(is_public=True).order_by("-created_at")[:10]
    audit_rows = organisation.audit_logs.select_related("actor").order_by("-created_at")[:10]

    return render(
        request,
        "core/org_dashboard.html",
        {
            "profile": profile,
            "organisation": organisation,
            "zones": zones,
            "events": events,
            "shifts": shifts,
            "pending_signups": pending_signups,
            "announcements": announcements,
            "audit_rows": audit_rows,
            "is_owner": is_org_owner(request.user, organisation),
        },
    )


@login_required
@require_GET
def zone_list(request, org_slug):
    """Zone listing for an organisation."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    _require_org_manager(request.user, organisation)

    zones = (
        organisation.zones.all()
        .annotate(
            event_count=Count("events", distinct=True),
            shift_count=Count("shifts", distinct=True),
        )
        .order_by("name")
    )
    return render(request, "core/zone_list.html", {"organisation": organisation, "zones": zones})


@login_required
def zone_create(request, org_slug):
    """Create a zone in the organisation."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    _require_org_manager(request.user, organisation)

    if request.method == "GET":
        return render(request, "core/zone_create.html", {"organisation": organisation, "form_data": {}})

    if request.method != "POST":
        return JsonResponse({"error": "POST method required"}, status=405)

    name = request.POST.get("name", "").strip()
    description = request.POST.get("description", "").strip()
    form_data = {"name": name, "description": description}

    if not name:
        messages.error(request, "Zone name is required.")
        return render(request, "core/zone_create.html", {"organisation": organisation, "form_data": form_data}, status=400)

    if Zone.objects.filter(name__iexact=name).exists():
        messages.error(request, "A zone with this name already exists.")
        return render(request, "core/zone_create.html", {"organisation": organisation, "form_data": form_data}, status=400)

    try:
        zone = Zone.objects.create(
            organization=organisation,
            name=name,
            description=description,
        )
    except IntegrityError:
        messages.error(request, "A zone with this name already exists.")
        return render(request, "core/zone_create.html", {"organisation": organisation, "form_data": form_data}, status=400)

    messages.success(request, f"Zone '{zone.name}' created.")
    return redirect("core:zone_list", org_slug=organisation.slug)


@login_required
def zone_delete(request, org_slug, zone_pk):
    """Delete a zone from the organisation."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    _require_org_manager(request.user, organisation)

    zone = get_object_or_404(Zone, pk=zone_pk, organization=organisation)
    event_count = Event.objects.filter(zone=zone).count()
    shift_count = Shift.objects.filter(zone=zone).count()

    if request.method == "GET":
        return render(
            request,
            "core/zone_delete_confirm.html",
            {
                "organisation": organisation,
                "zone": zone,
                "event_count": event_count,
                "shift_count": shift_count,
            },
        )

    if request.method != "POST":
        return JsonResponse({"error": "POST method required"}, status=405)

    if event_count > 0 or shift_count > 0:
        messages.error(
            request,
            f"Cannot delete zone '{zone.name}' because it has {event_count} event(s) and {shift_count} shift(s).",
        )
        return render(
            request,
            "core/zone_delete_confirm.html",
            {
                "organisation": organisation,
                "zone": zone,
                "event_count": event_count,
                "shift_count": shift_count,
            },
            status=400,
        )

    zone_name = zone.name
    zone.delete()
    messages.success(request, f"Zone '{zone_name}' deleted.")
    return redirect("core:zone_list", org_slug=organisation.slug)


@login_required
@require_GET
def shift_list_org(request, org_slug):
    """Shift listing for an organisation."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    _require_org_manager(request.user, organisation)

    shifts = (
        Shift.objects.filter(event__organization=organisation)
        .select_related("zone", "event")
        .annotate(
            approved_count=Count(
                "signups",
                filter=Q(signups__status=Signup.Status.APPROVED),
                distinct=True,
            ),
            pending_count=Count(
                "signups",
                filter=Q(signups__status=Signup.Status.PENDING),
                distinct=True,
            ),
        )
        .order_by("-starts_at")
    )

    zone_id = request.GET.get("zone", "").strip()
    if zone_id.isdigit():
        shifts = shifts.filter(zone_id=int(zone_id))

    status = request.GET.get("status", "").strip()
    if status:
        shifts = shifts.filter(status=status)

    shift_list_items = list(shifts)
    for shift in shift_list_items:
        shift.vacancies = max(shift.capacity - shift.approved_count, 0)

    zones = organisation.zones.all().order_by("name")

    return render(
        request,
        "core/shift_list_org.html",
        {
            "organisation": organisation,
            "shifts": shift_list_items,
            "zones": zones,
            "selected_zone": zone_id if zone_id.isdigit() else "",
            "selected_status": status,
        },
    )


@login_required
def shift_create(request, org_slug):
    """Create a shift in the organisation."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    _require_org_manager(request.user, organisation)

    events = organisation.events.select_related("zone").order_by("starts_at", "title")
    zones = organisation.zones.filter(is_active=True).order_by("name")

    if request.method == "GET":
        return render(
            request,
            "core/shift_create.html",
            {"organisation": organisation, "events": events, "zones": zones, "form_data": {"capacity": "1"}},
        )

    if request.method != "POST":
        return JsonResponse({"error": "POST method required"}, status=405)

    title = request.POST.get("title", "").strip()
    zone_id = request.POST.get("zone_id", "").strip()
    event_id = request.POST.get("event_id", "").strip()
    starts_at_str = request.POST.get("starts_at", "").strip()
    ends_at_str = request.POST.get("ends_at", "").strip()
    capacity_str = request.POST.get("capacity", "").strip()

    form_data = {
        "title": title,
        "zone_id": zone_id,
        "event_id": event_id,
        "starts_at": starts_at_str,
        "ends_at": ends_at_str,
        "capacity": capacity_str,
    }

    if not title:
        messages.error(request, "Shift title is required.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    if not event_id or not event_id.isdigit():
        messages.error(request, "Please select a valid event.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    if not zone_id or not zone_id.isdigit():
        messages.error(request, "Please select a valid zone.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    event = Event.objects.filter(pk=int(event_id), organization=organisation).first()
    if event is None:
        messages.error(request, "Selected event does not belong to this organisation.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    zone = Zone.objects.filter(pk=int(zone_id), organization=organisation).first()
    if zone is None:
        messages.error(request, "Selected zone does not belong to this organisation.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    if event.zone_id != zone.id:
        messages.error(
            request,
            f"Zone mismatch: '{event.title}' belongs to zone '{event.zone.name}', so the shift zone must match.",
        )
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    if not starts_at_str or not ends_at_str:
        messages.error(request, "Start and end date/time are required.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    try:
        starts_at = _parse_datetime_local(starts_at_str)
        ends_at = _parse_datetime_local(ends_at_str)
    except (ValueError, TypeError):
        messages.error(request, "Invalid date/time format.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    if ends_at <= starts_at:
        messages.error(request, "Shift end time must be after start time.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    try:
        capacity_int = int(capacity_str)
    except ValueError:
        messages.error(request, "Capacity must be a whole number.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    if capacity_int < 0:
        messages.error(request, "Capacity cannot be negative.")
        return render(request, "core/shift_create.html", {"organisation": organisation, "events": events, "zones": zones, "form_data": form_data}, status=400)

    shift = Shift.objects.create(
        event=event,
        zone=zone,
        title=title,
        starts_at=starts_at,
        ends_at=ends_at,
        capacity=capacity_int,
        status=Shift.Status.PUBLISHED,
    )
    AuditLog.objects.create(
        organization=organisation,
        actor=request.user,
        action="shift.create",
        target_type="Shift",
        target_id=str(shift.pk),
        new_state={"title": shift.title, "capacity": shift.capacity, "zone_id": zone.pk},
        result=AuditLog.Result.ACCEPTED,
    )
    messages.success(request, f"Shift '{shift.title}' created.")
    return redirect("core:shift_list_org", org_slug=organisation.slug)


@login_required
def shift_edit(request, org_slug, shift_pk):
    """Edit a shift in the organisation."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    _require_org_manager(request.user, organisation)

    shift = get_object_or_404(Shift, pk=shift_pk, event__organization=organisation)
    events = organisation.events.select_related("zone").order_by("starts_at", "title")
    zones = organisation.zones.filter(is_active=True).order_by("name")

    if request.method == "GET":
        return render(
            request,
            "core/shift_edit.html",
            {"organisation": organisation, "shift": shift, "events": events, "zones": zones},
        )

    if request.method != "POST":
        return JsonResponse({"error": "POST method required"}, status=405)

    title = request.POST.get("title", "").strip()
    zone_id = request.POST.get("zone_id", "").strip()
    event_id = request.POST.get("event_id", "").strip()
    starts_at_str = request.POST.get("starts_at", "").strip()
    ends_at_str = request.POST.get("ends_at", "").strip()
    capacity_str = request.POST.get("capacity", "").strip()
    status_val = request.POST.get("status", shift.status).strip()

    if not title:
        messages.error(request, "Shift title is required.")
        return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)

    new_zone = shift.zone
    if zone_id:
        if not zone_id.isdigit():
            messages.error(request, "Invalid zone selected.")
            return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)
        new_zone = Zone.objects.filter(pk=int(zone_id), organization=organisation).first()
        if new_zone is None:
            messages.error(request, "Selected zone does not belong to this organisation.")
            return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)

    new_event = shift.event
    if event_id:
        if not event_id.isdigit():
            messages.error(request, "Invalid event selected.")
            return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)
        new_event = Event.objects.filter(pk=int(event_id), organization=organisation).first()
        if new_event is None:
            messages.error(request, "Selected event does not belong to this organisation.")
            return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)

    if new_event.zone_id != new_zone.id:
        messages.error(
            request,
            f"Zone mismatch: '{new_event.title}' belongs to zone '{new_event.zone.name}', so the shift zone must match.",
        )
        return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)

    try:
        starts_at = _parse_datetime_local(starts_at_str) if starts_at_str else shift.starts_at
        ends_at = _parse_datetime_local(ends_at_str) if ends_at_str else shift.ends_at
    except (ValueError, TypeError):
        messages.error(request, "Invalid date/time format.")
        return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)

    if ends_at <= starts_at:
        messages.error(request, "Shift end time must be after start time.")
        return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)

    new_capacity = shift.capacity
    if capacity_str != "":
        try:
            new_capacity = int(capacity_str)
        except ValueError:
            messages.error(request, "Capacity must be a whole number.")
            return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)
        if new_capacity < 0:
            messages.error(request, "Capacity cannot be negative.")
            return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)

    if status_val not in {Shift.Status.DRAFT, Shift.Status.PUBLISHED, Shift.Status.CANCELLED, Shift.Status.COMPLETED}:
        status_val = shift.status

    capacity_changed = new_capacity != shift.capacity
    shift.title = title
    shift.event = new_event
    shift.zone = new_zone
    shift.starts_at = starts_at
    shift.ends_at = ends_at
    shift.status = status_val
    shift.save(update_fields=["title", "event", "zone", "starts_at", "ends_at", "status", "updated_at"])

    if capacity_changed:
        try:
            services.change_capacity(request.user, shift.pk, new_capacity)
        except DomainError as exc:
            _handle_domain_error(request, exc)
            return render(request, "core/shift_edit.html", {"organisation": organisation, "shift": shift, "events": events, "zones": zones}, status=400)

    messages.success(request, f"Shift '{shift.title}' updated.")
    return redirect("core:shift_list_org", org_slug=organisation.slug)


@login_required
def org_event_edit(request, org_slug, event_pk):
    """Edit an event in the organisation."""
    organisation = get_object_or_404(Organization, slug=org_slug)
    _require_org_manager(request.user, organisation)

    event = get_object_or_404(Event, pk=event_pk, organization=organisation)
    zones = organisation.zones.filter(is_active=True).order_by("name")

    if request.method == "GET":
        return render(
            request,
            "core/event_edit.html",
            {"organisation": organisation, "event": event, "zones": zones},
        )

    if request.method != "POST":
        return JsonResponse({"error": "POST method required"}, status=405)

    title = request.POST.get("title", "").strip()
    description = request.POST.get("description", "").strip()
    zone_id = request.POST.get("zone_id", "").strip()
    status_val = request.POST.get("status", event.status).strip()
    is_public = request.POST.get("is_public") in {"on", "true", "1", "yes"}
    starts_at_str = request.POST.get("starts_at", "").strip()
    ends_at_str = request.POST.get("ends_at", "").strip()

    if not title:
        messages.error(request, "Event title is required.")
        return render(request, "core/event_edit.html", {"organisation": organisation, "event": event, "zones": zones}, status=400)

    zone = event.zone
    if zone_id:
        if not zone_id.isdigit():
            messages.error(request, "Invalid zone selected.")
            return render(request, "core/event_edit.html", {"organisation": organisation, "event": event, "zones": zones}, status=400)
        zone = Zone.objects.filter(pk=int(zone_id), organization=organisation).first()
        if zone is None:
            messages.error(request, "Selected zone does not belong to this organisation.")
            return render(request, "core/event_edit.html", {"organisation": organisation, "event": event, "zones": zones}, status=400)

    try:
        starts_at = _parse_datetime_local(starts_at_str) if starts_at_str else event.starts_at
        ends_at = _parse_datetime_local(ends_at_str) if ends_at_str else event.ends_at
    except (ValueError, TypeError):
        messages.error(request, "Invalid date/time format.")
        return render(request, "core/event_edit.html", {"organisation": organisation, "event": event, "zones": zones}, status=400)

    if ends_at <= starts_at:
        messages.error(request, "Event end time must be after start time.")
        return render(request, "core/event_edit.html", {"organisation": organisation, "event": event, "zones": zones}, status=400)

    if status_val not in {Event.Status.DRAFT, Event.Status.PUBLISHED, Event.Status.CANCELLED}:
        status_val = event.status

    old_state = {"title": event.title, "status": event.status, "is_public": event.is_public}
    event.title = title
    event.description = description
    event.zone = zone
    event.starts_at = starts_at
    event.ends_at = ends_at
    event.status = status_val
    event.is_public = is_public
    event.save()

    AuditLog.objects.create(
        organization=organisation,
        actor=request.user,
        action="event.update",
        target_type="Event",
        target_id=str(event.pk),
        old_state=old_state,
        new_state={"title": event.title, "status": event.status, "is_public": event.is_public},
        result=AuditLog.Result.ACCEPTED,
    )
    messages.success(request, f"Event '{event.title}' updated.")
    return redirect("core:org_dashboard", org_slug=organisation.slug)


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_500(request):
    return render(request, "500.html", status=500)
