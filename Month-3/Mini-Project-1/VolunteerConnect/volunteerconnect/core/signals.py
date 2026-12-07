from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile_for_new_user(sender, instance, created, raw=False, **kwargs):
    """Every user gets a profile so role checks never have to guess.

    Seed data and admin screens update the role and zone afterwards. The default is a
    volunteer, which is the least-privileged role.
    """
    if raw:
        return
    from .models import Profile

    Profile.objects.get_or_create(user=instance)
