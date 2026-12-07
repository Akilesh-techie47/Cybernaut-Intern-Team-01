from django.db import migrations, models


def assign_legacy_org(apps, schema_editor):
    Zone = apps.get_model('core', 'Zone')
    Event = apps.get_model('core', 'Event')
    Organization = apps.get_model('core', 'Organization')
    legacy_org, _ = Organization.objects.get_or_create(slug='legacy', defaults={'name': 'Legacy Demo Organisation'})
    Zone.objects.filter(organization__isnull=True).update(organization=legacy_org)
    Event.objects.filter(organization__isnull=True).update(organization=legacy_org)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0005_remove_zone_uniq_zone_name_per_organization_and_more'),
    ]

    operations = [
        migrations.RunPython(assign_legacy_org, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='zone',
            name='organization',
            field=models.ForeignKey(
                to='core.Organization',
                on_delete=models.CASCADE,
            ),
        ),
        migrations.AlterField(
            model_name='event',
            name='organization',
            field=models.ForeignKey(
                to='core.Organization',
                on_delete=models.CASCADE,
            ),
        ),
    ]