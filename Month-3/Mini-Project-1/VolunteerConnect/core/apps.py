from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        # Register the profile-creation signal after the app registry is ready.
        from . import signals  # noqa: F401
