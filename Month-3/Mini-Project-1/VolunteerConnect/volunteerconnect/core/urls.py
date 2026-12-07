from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("shifts/", views.shift_list, name="shifts"),
    path("shifts/<int:shift_id>/", views.shift_detail, name="shift_detail"),
    path("shifts/<int:shift_id>/signup/", views.signup_shift, name="signup_shift"),
    path(
        "signups/<int:signup_id>/withdraw/",
        views.withdraw_signup,
        name="withdraw_signup",
    ),
    path("my-schedule/", views.my_schedule, name="my_schedule"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path(
        "dashboard/signups/<int:signup_id>/approve/",
        views.approve_signup,
        name="approve_signup",
    ),
    path(
        "dashboard/signups/<int:signup_id>/reject/",
        views.reject_signup,
        name="reject_signup",
    ),
    path(
        "dashboard/signups/<int:signup_id>/promote/",
        views.promote_signup,
        name="promote_signup",
    ),
    path(
        "dashboard/attendance/<int:signup_id>/",
        views.mark_attendance,
        name="mark_attendance",
    ),
    path(
        "dashboard/shifts/<int:shift_id>/capacity/",
        views.change_capacity,
        name="change_capacity",
    ),
    path(
        "dashboard/announcements/new/",
        views.post_announcement,
        name="post_announcement",
    ),
    path("announcements/", views.announcement_list, name="announcements"),
    path("audit/", views.audit_log, name="audit"),
    path("api/state/", views.api_state, name="api_state"),
    path("health/", views.health, name="health"),
    path("organisations/", views.org_list, name="org_list"),
    path("organisations/create/", views.org_create, name="org_create"),
    path("organisations/<slug:slug>/", views.org_detail, name="org_detail"),
    path("organisations/<slug:org_slug>/dashboard/", views.org_dashboard, name="org_dashboard"),
    path("organisations/<slug:org_slug>/events/create/", views.org_event_create, name="org_event_create"),
    path("organisations/<slug:org_slug>/events/<int:event_pk>/edit/", views.org_event_edit, name="org_event_edit"),
    path("organisations/<slug:org_slug>/zones/", views.zone_list, name="zone_list"),
    path("organisations/<slug:org_slug>/zones/create/", views.zone_create, name="zone_create"),
    path("organisations/<slug:org_slug>/zones/<int:zone_pk>/delete/", views.zone_delete, name="zone_delete"),
    path("organisations/<slug:org_slug>/shifts/", views.shift_list_org, name="shift_list_org"),
    path("organisations/<slug:org_slug>/shifts/create/", views.shift_create, name="shift_create"),
    path("organisations/<slug:org_slug>/shifts/<int:shift_pk>/edit/", views.shift_edit, name="shift_edit"),
]